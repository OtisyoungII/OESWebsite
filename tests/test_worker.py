import io
import hmac
import json
import queue
import ssl
import threading
import time
import unittest
from email.message import Message
from urllib.error import HTTPError
from unittest.mock import patch

from flask import Flask
from chat import init_chat
from chat.providers import create_provider
from chat.service import ChatService
from chat.worker_protocol import (canonical, decode, messages_valid, settings, signature,
                                  signed_headers)
from chat.worker_relay import WorkerRelay, RelayError
from worker.client import (OLLAMA_COLD_START_SECONDS, OLLAMA_READ_SECONDS,
                           OutboundWorker, WorkerFailure)
import worker.__main__ as worker_main

# Deliberately public fixture material; never suitable for deployment.
CONFIG = {'OES_CHAT_PROVIDER': 'outbound_worker', 'OES_WORKER_ENABLED': 'true',
          'OES_WORKER_ID': 'test-worker', 'OES_WORKER_KEY_ID': 'test-key',
          'OES_WORKER_SHARED_KEY': 'ab' * 32, 'OES_AI_CHAT_ENABLED': 'true',
          'OES_EYEBALL_ENABLED': 'true', 'OES_PROACTIVE_ENABLED': 'false',
          'OES_AI_MAX_CONCURRENCY': '1'}
MESSAGES = [{'role': 'system', 'content': 'Bounded test policy'}, {'role': 'user', 'content': 'hello'}]


class SignedResponse(io.BytesIO):
    def __init__(self, data, signature_value):
        super().__init__(data)
        self.headers = Message()
        self.headers['X-OES-Signature'] = signature_value


class StrictWorkerServer:
    """Authenticated in-memory fixture for either strict legacy or telemetry wire schemas."""
    def __init__(self, config, telemetry):
        self.config, self.telemetry = config, telemetry
        self.requests, self.nonces = [], set()
        self.epoch, self.lease = 'legacy-epoch', 'legacy-lease'

    def open(self, request, timeout=None):
        path = request.full_url.split('relay.example', 1)[1]
        action = path.rsplit('/', 1)[-1]
        raw = request.data
        headers = {key.lower(): value for key, value in request.header_items()}
        identity, key_id, key = settings(self.config)
        stamp, nonce = headers['x-oes-time'], headers['x-oes-nonce']
        expected = signature(key, 'request', path, identity, key_id, stamp, nonce, raw)
        if (headers.get('x-oes-worker') != identity or headers.get('x-oes-key') != key_id
                or not hmac.compare_digest(headers.get('x-oes-signature', ''), expected)
                or nonce in self.nonces):
            raise HTTPError(request.full_url, 401, 'rejected', Message(), io.BytesIO())
        self.nonces.add(nonce)
        body = decode(raw)
        self.requests.append((action, body))
        owner = {'epoch': self.epoch, 'boot': body.get('boot'), 'lease': self.lease}
        if action == 'connect':
            expected_fields = ({'boot', 'ollama', 'telemetry_version'} if self.telemetry
                               else {'boot', 'ollama'})
            if set(body) != expected_fields:
                raise HTTPError(request.full_url, 409, 'schema', Message(), io.BytesIO())
            result = {'epoch': self.epoch, 'lease': self.lease}
            if self.telemetry:
                result['telemetry'] = []
        elif action == 'poll':
            expected_fields = set(owner) | ({'telemetry_ack'} if self.telemetry else set())
            if set(body) != expected_fields or any(body[key] != owner[key] for key in owner):
                raise HTTPError(request.full_url, 409, 'schema', Message(), io.BytesIO())
            result = {'job': 'legacy-job', 'messages': MESSAGES, 'seconds': 90}
            if self.telemetry:
                result.update(request_id='a' * 32, attempt=1)
        elif action == 'heartbeat':
            expected_fields = set(owner) | {'job', 'ollama'}
            if self.telemetry:
                expected_fields.add('telemetry_ack')
            if set(body) != expected_fields or any(body[key] != owner[key] for key in owner):
                raise HTTPError(request.full_url, 409, 'schema', Message(), io.BytesIO())
            result = {'active': False, 'health': {}}
            if self.telemetry:
                result['telemetry'] = []
        else:
            raise AssertionError(action)
        response_raw = canonical(result)
        response_signature = signature(key, 'response', path, identity, key_id,
                                       stamp, nonce, response_raw)
        return SignedResponse(response_raw, response_signature)


class RecordingTelemetry:
    def __init__(self): self.events, self.runtime = [], {}
    def record(self, event_type, **fields): self.events.append((event_type, fields))
    def set_runtime(self, key, value): self.runtime[key] = value
    def insert_events(self, events): return [event['event_id'] for event in events]


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(CONFIG)
        init_chat(self.app)
        self.relay = self.app.extensions['worker_relay']
        self.client = self.app.test_client()
        self.counter = 0
        self.streams = []

    def tearDown(self):
        for provider, thread in self.streams:
            provider.cancel()
            thread.join(2)
            self.assertFalse(thread.is_alive())

    def post(self, action, body, raw=None, headers=None):
        path = '/api/worker/v1/' + action
        raw = canonical(body) if raw is None else raw
        self.counter += 1
        headers = headers or signed_headers(CONFIG, path, raw, 'nonce-' + str(self.counter))
        return self.client.post(path, data=raw, headers=headers)

    def connect(self, boot='boot-one'):
        response = self.post('connect', {'boot': boot, 'ollama': 'ready'})
        self.assertEqual(response.status_code, 200)
        return {**response.json, 'boot': boot}

    def start(self):
        provider = create_provider(self.app.config)
        output = queue.Queue()
        def consume():
            try:
                for event in provider.stream(MESSAGES):
                    output.put(event)
            except Exception as error:
                output.put(error)
        thread = threading.Thread(target=consume)
        thread.start()
        self.streams.append((provider, thread))
        for _ in range(100):
            if self.relay.job or not thread.is_alive():
                break
            time.sleep(.005)
        return provider, output, thread

    def claim(self, owner):
        response = self.post('poll', owner)
        self.assertEqual(response.status_code, 200)
        return response.json['job']

    def result(self, owner, job, **changes):
        return self.post('result', {**owner, 'job': job, 'seq': 0, 'text': 'Hello.',
                                    'done': True, 'error': False, **changes})

    def test_missing_and_invalid_authentication_allocates_nothing(self):
        r = self.client.post('/api/worker/v1/connect', json={'boot': 'x', 'ollama': 'ready'})
        self.assertEqual(r.status_code, 401)
        raw = canonical({'boot': 'x', 'ollama': 'ready'})
        for field in ('X-OES-Signature', 'X-OES-Key', 'X-OES-Worker'):
            headers = signed_headers(CONFIG, '/api/worker/v1/connect', raw, 'nonce')
            headers[field] = 'wrong'
            self.assertEqual(self.post('connect', {}, raw, headers).status_code, 401)
        self.assertIsNone(self.relay.session)
        self.assertFalse(self.relay.nonces)

    def test_replay_and_expired_timestamp(self):
        body = {'boot': 'b', 'ollama': 'ready'}
        raw = canonical(body)
        headers = signed_headers(CONFIG, '/api/worker/v1/connect', raw, 'same')
        self.assertEqual(self.post('connect', body, raw, headers).status_code, 200)
        self.assertEqual(self.post('connect', body, raw, headers).status_code, 401)
        for offset in (-31, 31):
            headers = signed_headers(CONFIG, '/api/worker/v1/connect', raw, 'expired', time.time()+offset)
            self.assertEqual(self.post('connect', body, raw, headers).status_code, 401)

    def test_wrong_path_and_tampering(self):
        raw = canonical({'boot': 'b', 'ollama': 'ready'})
        headers = signed_headers(CONFIG, '/api/worker/v1/connect', raw, 'one')
        self.assertEqual(self.post('poll', {}, raw, headers).status_code, 401)
        self.assertEqual(self.post('connect', {}, raw+b' ', headers).status_code, 401)

    def test_oversized_unknown_and_malformed(self):
        self.assertEqual(self.post('connect', {}, raw=b'x'*262145).status_code, 413)
        for raw in (b'no-json', b'{"boot":"a","boot":"b"}', b'[]', b'{"x":NaN}', b'{ "x":1}',
                    b'{"x":'+b'['*2000+b'0'+b']'*2000+b'}', b'\xff'):
            self.assertEqual(self.post('connect', {}, raw=raw).status_code, 409)
        self.assertEqual(self.post('connect', {'boot': 'b', 'ollama': 'ready', 'url': 'x'}).status_code, 409)
        self.assertEqual(self.post('shell', {}).status_code, 409)
        self.assertIsNone(self.relay.session)

    def test_signed_response(self):
        from chat.worker_protocol import settings, signature
        raw = canonical({'boot': 'b', 'ollama': 'ready'})
        path = '/api/worker/v1/connect'
        headers = signed_headers(CONFIG, path, raw, 'one')
        response = self.post('connect', {}, raw, headers)
        identity, key_id, key = settings(CONFIG)
        self.assertEqual(response.headers['X-OES-Signature'], signature(key, 'response', path,
                         identity, key_id, headers['X-OES-Time'], 'one', response.data))

    def test_authenticated_negotiated_telemetry_delivery(self):
        self.relay.emit('request_accepted', outcome='accepted')
        response = self.post('connect', {'boot':'telemetry-worker', 'ollama':'ready',
                                         'telemetry_version':1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json['telemetry']), 1)
        event_id = response.json['telemetry'][0]['event_id']
        owner = {'epoch':response.json['epoch'], 'lease':response.json['lease'],
                 'boot':'telemetry-worker'}
        acknowledged = self.post('heartbeat', {**owner, 'job':None, 'ollama':'ready',
                                                'telemetry_ack':[event_id]})
        self.assertEqual(acknowledged.status_code, 200)
        self.assertEqual(acknowledged.json['telemetry'], [])

    def test_stream_and_completed_job_cleanup(self):
        owner = self.connect()
        _, output, thread = self.start()
        job = self.claim(owner)
        self.assertEqual(self.result(owner, job).status_code, 200)
        thread.join(2)
        self.assertEqual(output.get().data, {'text': 'Hello.'})
        self.assertEqual(output.get().kind, 'done')
        self.assertIsNone(self.relay.job)

    def test_character_regeneration_reuses_completed_worker_lifecycle(self):
        owner = self.connect()
        provider = create_provider(self.app.config)
        output = queue.Queue()

        def converse():
            try:
                output.put(list(ChatService(provider, telemetry=self.relay.emit).stream(
                    "you're back", [], {})))
            except Exception as error:
                output.put(error)

        thread = threading.Thread(target=converse)
        thread.start()
        self.streams.append((provider, thread))
        for _ in range(100):
            if self.relay.job:
                break
            time.sleep(.005)

        first = self.claim(owner)
        trace_id = self.relay.job['request_id']
        self.assertIsNotNone(trace_id)
        self.assertEqual(self.relay.job['attempt'], 1)
        self.assertEqual(self.result(owner, first, text="I'm OES Eyeball. How can I assist you today?").status_code, 200)
        self.assertIsNone(self.relay.session['job'])
        stale_heartbeat = self.post('heartbeat', {**owner, 'job': first, 'ollama': 'ready'})
        self.assertEqual(stale_heartbeat.status_code, 200)
        self.assertFalse(stale_heartbeat.json['active'])
        self.assertIsNone(self.relay.session['job'])

        # The terminal result cannot be replayed, including while regeneration starts.
        self.assertEqual(self.result(owner, first).status_code, 409)
        second = self.claim(owner)
        self.assertNotEqual(first, second)
        self.assertEqual(self.relay.job['request_id'], trace_id)
        self.assertEqual(self.relay.job['attempt'], 2)
        self.assertEqual(self.relay.session['job'], second)
        self.post('heartbeat', {**owner, 'job': first, 'ollama': 'ready'})
        self.assertEqual(self.relay.session['job'], second)
        self.assertEqual(self.result(owner, second,
                         text="Unfortunately for everyone involved, I'm back.").status_code, 200)
        events = self.relay.telemetry.batch()
        self.assertEqual(sum(event['event_type'] == 'request_accepted' for event in events), 1)
        dispatched = [event for event in events
                      if event['event_type'] == 'worker_job_dispatched']
        self.assertEqual([event['attempt'] for event in dispatched], [1, 2])
        self.assertEqual(sum(event['event_type'] == 'correction_attempted'
                             for event in events), 1)

        thread.join(2)
        self.assertFalse(thread.is_alive())
        events = output.get()
        self.assertIsInstance(events, list)
        self.assertEqual([event.kind for event in events], ['start', 'delta', 'done'])
        self.assertIsNone(self.relay.job)

    def test_wrong_epoch_stale_lease_boot_and_sequence(self):
        owner = self.connect()
        self.start()
        job = self.claim(owner)
        for changes in ({'epoch':'wrong'}, {'lease':'wrong'}, {'boot':'wrong'}, {'seq':1}, {'seq':True}):
            self.assertEqual(self.result(owner, job, **changes).status_code, 409)
        self.assertEqual(self.relay.job['seq'], 0)

    def test_duplicate_result_fails_closed(self):
        owner = self.connect()
        self.start()
        job = self.claim(owner)
        self.assertEqual(self.result(owner, job, done=False).status_code, 200)
        self.assertEqual(self.result(owner, job, done=False).status_code, 409)

    def test_saturation_and_cancellation(self):
        owner = self.connect()
        provider, output, thread = self.start()
        job = self.claim(owner)
        second = create_provider(self.app.config)
        with self.assertRaises(RelayError):
            next(second.stream(MESSAGES))
        provider.cancel()
        thread.join(2)
        self.assertIsInstance(output.get(), RelayError)
        self.assertEqual(self.result(owner, job).status_code, 409)
        r = self.post('heartbeat', {**owner, 'job': job, 'ollama': 'ready'})
        self.assertFalse(r.json['active'])

    def test_disappearance_deadline_and_ollama_loss(self):
        for failure in ('lease', 'deadline', 'ollama'):
            with self.subTest(failure=failure):
                owner = self.connect()
                _, output, thread = self.start()
                job = self.claim(owner)
                with self.relay.cv:
                    if failure == 'lease': self.relay.session['expires'] = 0
                    if failure == 'deadline': self.relay.job['deadline'] = 0
                if failure == 'ollama':
                    self.post('heartbeat', {**owner, 'job': job, 'ollama': 'unavailable'})
                thread.join(2)
                self.assertIsInstance(output.get(), RelayError)
                self.relay.session = None

    def test_worker_and_ai_switches(self):
        for key in ('OES_WORKER_ENABLED', 'OES_AI_CHAT_ENABLED', 'OES_EYEBALL_ENABLED'):
            self.app.config[key] = 'false'
            with self.assertRaises(ValueError):
                list(create_provider(self.app.config).stream(MESSAGES))
            self.app.config[key] = 'true'
        self.app.config['OES_WORKER_ENABLED'] = 'false'
        self.assertEqual(self.post('connect', {'boot':'b', 'ollama':'ready'}).status_code, 401)

    def test_restart_and_overlapping_instances_have_distinct_ownership(self):
        owner = self.connect()
        other = WorkerRelay(dict(CONFIG))
        self.assertNotEqual(other.epoch, self.relay.epoch)
        other.dispatch('connect', {'boot':'boot-one', 'ollama':'ready'})
        with self.assertRaises(RelayError):
            other.dispatch('heartbeat', {**owner, 'job':None, 'ollama':'ready'})
        self.assertEqual(self.post('connect', {'boot':'other-process', 'ollama':'ready'}).status_code, 409)

    def test_bounded_nonce_cache(self):
        self.relay.nonces = {str(i): time.monotonic()+120 for i in range(2048)}
        self.assertEqual(self.post('connect', {'boot':'b', 'ollama':'ready'}).status_code, 401)

    def test_backpressure_does_not_accept_extra_batch(self):
        owner = self.connect()
        stream = self.relay.stream(MESSAGES)
        # Start and pause the consumer after one event to fill the bounded buffer.
        def deliver_first():
            while not self.relay.job: time.sleep(.005)
            job = self.relay.dispatch('poll', owner)['job']
            self.relay.dispatch('result', {**owner, 'job':job,'seq':0,'text':'a','done':False,'error':False})
        t = threading.Thread(target=deliver_first); t.start()
        next(stream); t.join()
        try:
            job = self.relay.job['id']
            for seq in range(1,9):
                self.assertTrue(self.relay.dispatch('result', {**owner,'job':job,'seq':seq,'text':'a','done':False,'error':False})['accepted'])
            self.assertFalse(self.relay.dispatch('result', {**owner,'job':job,'seq':9,'text':'a','done':False,'error':False})['accepted'])
            self.assertEqual(self.relay.job['seq'],9)
        finally:
            stream.close()

    def test_health_is_coarse_and_diagnostics_authenticated(self):
        self.assertEqual(self.client.get('/api/chat/health').status_code, 503)
        owner = self.connect()
        public = self.client.get('/api/chat/health')
        self.assertEqual(public.status_code, 200)
        self.assertNotIn('OLLAMA', public.get_data(as_text=True))
        private = self.post('heartbeat', {**owner, 'job':None, 'ollama':'ready'}).json['health']
        self.assertEqual(set(private), {'WEB_SERVICE_HEALTH','EYEBALL_CORE_HEALTH',
                         'AI_FEATURE_HEALTH','LOCAL_WORKER_HEALTH','OLLAMA_HEALTH','inference_readiness'})
        self.assertEqual(public.json['inference_readiness'], 'checking')
        self.assertIn('no-store', public.headers['Cache-Control'])

    def test_public_readiness_tracks_signed_worker_state(self):
        def readiness():
            return self.client.get('/api/chat/health').json['inference_readiness']

        self.assertEqual(readiness(), 'offline')
        owner = self.connect()
        heartbeat = {**owner, 'job': None, 'ollama': 'ready'}
        self.post('heartbeat', {**heartbeat, 'model': 'cold'})
        self.assertEqual(readiness(), 'cold')
        self.post('heartbeat', {**heartbeat, 'model': 'resident'})
        self.assertEqual(readiness(), 'ready')
        provider, _, thread = self.start()
        try:
            self.assertEqual(readiness(), 'busy')
            job = self.claim(owner)
            self.post('heartbeat', {**heartbeat, 'job': job, 'model': 'loading'})
            self.assertEqual(readiness(), 'loading')
            self.post('heartbeat', {**heartbeat, 'job': job, 'model': 'resident'})
            self.assertEqual(readiness(), 'busy')
        finally:
            provider.cancel()
            thread.join(2)
        self.post('heartbeat', {**heartbeat, 'ollama': 'unavailable'})
        self.assertEqual(readiness(), 'unavailable')

    def test_old_worker_must_acknowledge_idle_after_cancel(self):
        owner = self.connect()
        provider, _, thread = self.start()
        job = self.claim(owner)
        provider.cancel(); thread.join(2)
        self.assertEqual(self.relay.status()['LOCAL_WORKER_HEALTH'],'LOCAL_WORKER_DEGRADED')
        with self.assertRaises(RelayError):
            next(create_provider(self.app.config).stream(MESSAGES))
        self.post('heartbeat',{**owner,'job':None,'ollama':'ready'})
        self.assertEqual(self.relay.status()['LOCAL_WORKER_HEALTH'],'LOCAL_WORKER_HEALTHY')
        self.assertEqual(self.result(owner,job).status_code,409)

    def test_output_limit_and_malformed_result_fields(self):
        owner=self.connect(); self.start(); job=self.claim(owner)
        for change in ({'text':'x'*1025},{'text':42},{'done':1},{'error':'false'},
                       {'done':False,'error':True},{'text':'x','done':True,'error':True},
                       {'model':'other'}):
            self.assertEqual(self.result(owner,job,**change).status_code,409)
        self.relay.job['total']=16000
        self.assertEqual(self.result(owner,job).status_code,409)

    def test_switch_off_cancels_admitted_job(self):
        for key in ('OES_AI_CHAT_ENABLED','OES_WORKER_ENABLED'):
            owner=self.connect()
            _, output, thread=self.start(); self.claim(owner)
            self.app.config[key]='false'
            thread.join(2)
            self.assertIsInstance(output.get(),RelayError)
            self.app.config[key]='true'
            self.relay.session=None

    def test_only_one_long_poll_waiter(self):
        owner=self.connect()
        with patch('chat.worker_relay.POLL_SECONDS',.15):
            result=[]
            thread=threading.Thread(target=lambda:result.append(self.relay.dispatch('poll',owner)))
            thread.start()
            for _ in range(100):
                if self.relay.polling:break
                time.sleep(.001)
            with self.assertRaises(RelayError): self.relay.dispatch('poll',owner)
            thread.join(1)
            self.assertEqual(result,[{'job':None}])

    def test_disabled_ai_poll_does_not_spin(self):
        owner=self.connect()
        self.app.config['OES_AI_CHAT_ENABLED']='false'
        with patch('chat.worker_relay.POLL_SECONDS',.1):
            start=time.monotonic()
            self.assertEqual(self.relay.dispatch('poll',owner),{'job':None})
            self.assertGreaterEqual(time.monotonic()-start,.09)


class WebsiteHealthTests(unittest.TestCase):
    def test_health_never_constructs_or_probes_provider(self):
        from app import app
        with patch.dict(app.config, {'OES_CHAT_PROVIDER':'outbound_worker','OES_WORKER_ENABLED':'false',
                                    'OES_WORKER_SHARED_KEY':'','OES_AI_CHAT_ENABLED':'true'}), \
             patch('chat.providers.create_provider', side_effect=AssertionError('provider probe')), \
             patch('chat.routes.create_provider', side_effect=AssertionError('provider probe')), \
             patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('network')):
            response = app.test_client().get('/healthz')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {'status':'ok'})
            self.assertLess(len(response.data), 40)
            self.assertEqual(app.test_client().get('/').status_code, 200)

    def test_production_defaults_and_proxy_zero(self):
        import os, subprocess, sys
        env = {k:v for k,v in os.environ.items() if not k.startswith(('OES_','FLASK_'))}
        result = subprocess.run([sys.executable, '-B', '-c',
            "import wsgi; a=wsgi.app; assert not a.debug; assert not a.testing; "
            "assert a.config['OES_CHAT_PROVIDER']==''; assert a.config['OES_AI_CHAT_ENABLED']=='false'; "
            "assert a.config['OES_PROACTIVE_ENABLED']=='false'; "
            "assert a.test_client().get('/healthz').status_code==200"], env=env, capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr.decode())


class WorkerTests(unittest.TestCase):
    def config(self):
        return {**CONFIG, 'OES_WORKER_RELAY_URL':'https://relay.example', 'OES_WORKER_MODEL_DIGEST':'cd'*32}

    def _run_against_strict_server(self, telemetry):
        store = RecordingTelemetry()
        worker = OutboundWorker(self.config(), telemetry_store=store)
        server = StrictWorkerServer(self.config(), telemetry)
        worker.remote.open = server.open
        inferred = []
        def infer(job, owner):
            inferred.append((job, owner))
            worker.stop.set()
        with patch.object(worker, 'heartbeat'), \
             patch.object(worker, 'model_ready', return_value=True), \
             patch.object(worker, 'infer', side_effect=infer):
            worker.run()
        return worker, server, store, inferred

    def test_new_worker_falls_back_once_to_strict_legacy_authenticated_protocol(self):
        worker, server, store, inferred = self._run_against_strict_server(False)
        self.assertEqual([action for action, _ in server.requests],
                         ['connect', 'connect', 'poll'])
        self.assertEqual(set(server.requests[0][1]), {'boot', 'ollama', 'telemetry_version'})
        self.assertEqual(set(server.requests[1][1]), {'boot', 'ollama'})
        self.assertEqual(set(server.requests[2][1]), {'epoch', 'boot', 'lease'})
        self.assertFalse(worker.telemetry_negotiated)
        self.assertEqual(worker.telemetry_ack, [])
        self.assertEqual(len(inferred), 1)
        heartbeat = worker._session_body(worker.owner, job=None, ollama='ready')
        response = worker.rpc('heartbeat', heartbeat)
        self.assertEqual(set(heartbeat), {'epoch', 'boot', 'lease', 'job', 'ollama'})
        self.assertEqual(response, {'active':False, 'health':{}})
        event_types = [event_type for event_type, _ in store.events]
        self.assertEqual(event_types.count('worker_connection_failed'), 1)
        self.assertEqual(event_types.count('worker_connected'), 1)
        self.assertNotIn('worker_disconnected', event_types)
        failure = next(fields for event_type, fields in store.events
                       if event_type == 'worker_connection_failed')
        self.assertEqual(failure['reason'], 'protocol_rejection')
        diagnostics = repr(store.events)
        self.assertNotIn(CONFIG['OES_WORKER_SHARED_KEY'], diagnostics)
        self.assertNotIn('telemetry_version', diagnostics)
        self.assertNotIn('legacy-job', diagnostics)

    def test_new_worker_new_server_keeps_negotiated_telemetry(self):
        worker, server, store, inferred = self._run_against_strict_server(True)
        self.assertEqual([action for action, _ in server.requests], ['connect', 'poll'])
        self.assertIn('telemetry_ack', server.requests[1][1])
        self.assertTrue(worker.telemetry_negotiated)
        self.assertEqual(len(inferred), 1)
        self.assertNotIn('worker_connection_failed',
                         [event_type for event_type, _ in store.events])

    def test_preownership_failures_are_not_disconnections(self):
        cases = [('protocol_rejection', 'protocol_rejection'),
                 ('authentication_rejection', 'authentication_rejection'),
                 ('transport_failure', 'transport_failure'),
                 ('timeout', 'timeout')]
        for category, expected in cases:
            with self.subTest(category=category):
                store = RecordingTelemetry()
                worker = OutboundWorker(self.config(), telemetry_store=store)
                calls = 0
                def rpc(action, body):
                    nonlocal calls
                    calls += 1
                    if category == 'protocol_rejection' and calls == 1:
                        raise WorkerFailure(category)
                    worker.stop.set()
                    raise WorkerFailure(category)
                with patch.object(worker, 'heartbeat'), \
                     patch.object(worker, 'model_ready', return_value=True), \
                     patch.object(worker, 'rpc', side_effect=rpc):
                    worker.run()
                types = [event_type for event_type, _ in store.events]
                self.assertNotIn('worker_disconnected', types)
                self.assertTrue(all(fields['reason'] == expected for event_type, fields
                                    in store.events if event_type == 'worker_connection_failed'))

    def test_relay_connected_signal_only_follows_connection_ownership(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        actions = []
        polls = 0

        def rpc(action, body):
            nonlocal polls
            actions.append(action)
            if action == 'connect':
                return {'epoch':'epoch-1', 'lease':'lease-1'}
            self.assertEqual(action, 'poll')
            polls += 1
            if polls == 2:
                worker.stop.set()
            return {'job':None}

        with patch.object(worker, 'heartbeat'), \
             patch.object(worker, 'model_ready', return_value=True), \
             patch.object(worker, 'rpc', side_effect=rpc), \
             self.assertLogs('oes.worker', level='WARNING') as logs:
            worker.run()

        connected = [line for line in logs.output if 'worker relay connected' in line]
        self.assertEqual(actions, ['connect', 'poll', 'poll'])
        self.assertEqual(len(connected), 1)
        self.assertEqual(worker.owner['epoch'], 'epoch-1')

    def test_entrypoint_stdin_control_semantics(self):
        class InlineThread:
            def __init__(self, target, **kwargs): self.target = target
            def start(self): self.target()

        class FakeWorker:
            def __init__(self):
                self.stop = threading.Event()
                self.stopped_when_run = None
            def run(self): self.stopped_when_run = self.stop.is_set()

        for text, expected in [('STOP\n', True), ('stop\nanything\n', False), ('', False)]:
            with self.subTest(stdin=text):
                fake = FakeWorker()
                with patch.object(worker_main, 'OutboundWorker', return_value=fake), \
                     patch.object(worker_main.threading, 'Thread', InlineThread), \
                     patch.object(worker_main.sys, 'stdin', io.StringIO(text)):
                    worker_main.main()
                self.assertEqual(fake.stopped_when_run, expected)

    def test_fixed_destinations_and_tls(self):
        for field, value in [('OES_WORKER_RELAY_URL','http://relay.example'),
                             ('OES_WORKER_RELAY_URL','https://user:pass@relay.example'),
                             ('OES_WORKER_RELAY_URL','https://relay.example/path'),
                             ('OLLAMA_BASE_URL','http://192.168.1.2:11434'),
                             ('OLLAMA_MODEL','arbitrary'), ('OES_WORKER_MODEL_DIGEST','')]:
            with self.assertRaises(ValueError): OutboundWorker({**self.config(),field:value})
        with self.assertRaises(ValueError): OutboundWorker(self.config(),ssl._create_unverified_context())

    def test_invalid_message_and_context_budget(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        for messages in ([{'role':'tool','content':'x'},MESSAGES[-1]],
                         [MESSAGES[0],{'role':'user','content':'x','model':'x'}]):
            with self.assertRaises(ValueError): messages_valid(messages)
        huge = [{'role':'system','content':'x'*8000},MESSAGES[-1]]
        with self.assertRaisesRegex(ValueError,'Context budget') as raised:
            worker.infer({'job':'j','messages':huge,'seconds':90},{})
        self.assertEqual(raised.exception.category, 'context_budget')

    def test_model_unavailable_and_digest_mismatch(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        with patch.object(worker.local,'open',side_effect=TimeoutError()):
            self.assertFalse(worker.model_ready())
        with patch.object(worker.local,'open',return_value=io.BytesIO(b'{"models":[]}')):
            self.assertFalse(worker.model_ready())
        with patch.object(worker, 'model_ready', return_value=False):
            with self.assertRaises(WorkerFailure) as raised:
                worker.infer({'job':'j','messages':MESSAGES,'seconds':90},{})
        self.assertEqual(raised.exception.category, 'model_readiness_digest')

    def test_loaded_model_probe_is_digest_bound_and_fail_closed_to_cold(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        loaded = canonical({'models':[{'name':'llama3.2:latest',
                                      'digest':worker.digest}]})
        with patch.object(worker.local, 'open', return_value=io.BytesIO(loaded)):
            self.assertTrue(worker.model_loaded())
        wrong = canonical({'models':[{'name':'llama3.2:latest','digest':'0' * 64}]})
        with patch.object(worker.local, 'open', return_value=io.BytesIO(wrong)):
            self.assertFalse(worker.model_loaded())
        with patch.object(worker.local, 'open', side_effect=TimeoutError()):
            self.assertFalse(worker.model_loaded())

    def test_normal_upstream_close_is_not_failure_category(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        data = canonical({'model':'llama3.2','message':{'role':'assistant','content':'Hello'},
                          'done':True}) + b'\n'
        with patch.object(worker, 'model_ready', return_value=True), \
             patch.object(worker.local, 'open', return_value=io.BytesIO(data)), \
             patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}), \
             self.assertLogs('oes.worker', level='WARNING') as logs:
            worker.infer({'job':'j','messages':MESSAGES,'seconds':90},{})
        self.assertTrue(any('upstream stream closed' in line for line in logs.output))
        self.assertFalse(any('category=' in line for line in logs.output))

    def test_malformed_timeout_and_cancelled_ollama(self):
        for data in (b'bad\n', b'{"model":"other"}\n', b'{"model":"llama3.2","message":{"role":"assistant","content":"x","tool_calls":[{}]},"done":true}\n'):
            worker = OutboundWorker(self.config(), telemetry_store=False)
            with patch.object(worker,'model_ready',return_value=True), \
                 patch.object(worker.local,'open',return_value=io.BytesIO(data)), \
                 patch.object(worker,'rpc',return_value={'accepted':True,'active':True}) as rpc:
                with self.assertRaises(ValueError): worker.infer({'job':'j','messages':MESSAGES,'seconds':90},{})
                self.assertTrue(rpc.call_args.args[1]['error'])
        worker = OutboundWorker(self.config(), telemetry_store=False)
        with patch.object(worker,'model_ready',return_value=True), \
             patch.object(worker.local,'open',side_effect=TimeoutError()), \
             patch.object(worker,'rpc',return_value={'accepted':True,'active':True}):
            with self.assertRaises(TimeoutError): worker.infer({'job':'j','messages':MESSAGES,'seconds':90},{})

    def test_no_retry_after_ambiguous_result(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        data = canonical({'model':'llama3.2','message':{'role':'assistant','content':'Hello'},'done':True})+b'\n'
        with patch.object(worker,'model_ready',return_value=True), \
             patch.object(worker.local,'open',return_value=io.BytesIO(data)), \
             patch.object(worker,'rpc',side_effect=TimeoutError()) as rpc:
            with self.assertRaises(TimeoutError): worker.infer({'job':'j','messages':MESSAGES,'seconds':90},{})
            self.assertEqual(sum(not c.args[1]['error'] for c in rpc.call_args_list),1)

    def test_unauthenticated_and_oversized_relay_response(self):
        class RemoteResponse(io.BytesIO):
            headers={}
        worker=OutboundWorker(self.config(), telemetry_store=False)
        for data in (b'{"job":null}',b'x'*262145):
            with patch.object(worker.remote,'open',return_value=RemoteResponse(data)):
                with self.assertRaises(ValueError): worker.rpc('poll',{})

    def test_cancel_closes_ollama_response(self):
        worker=OutboundWorker(self.config(), telemetry_store=False)
        data=canonical({'model':'llama3.2','message':{'role':'assistant','content':'Hello'},'done':True})+b'\n'
        response=io.BytesIO(data)
        worker.cancelled.set()
        with patch.object(worker,'model_ready',return_value=True), \
             patch.object(worker.local,'open',return_value=response), patch.object(worker,'rpc') as rpc:
            with self.assertRaises(ValueError): worker.infer({'job':'j','messages':MESSAGES,'seconds':90},{})
            self.assertTrue(response.closed)
            rpc.assert_not_called()

    def test_terminal_worker_failure_clears_relay_idle_and_preserves_category(self):
        relay = WorkerRelay(CONFIG)
        connected = relay.dispatch('connect', {'boot':'boot-one', 'ollama':'ready'})
        owner = {**connected, 'boot':'boot-one'}
        from collections import deque
        job = {'id':'failed-job', 'messages':MESSAGES, 'deadline':relay.clock()+90,
               'events':deque(), 'claimed':True, 'error':False, 'done':False,
               'total':0, 'seq':0, 'failure':None,
               'request_id':'request-one', 'attempt':1}
        relay.job = job
        relay.session['job'] = job['id']
        accepted = relay.dispatch('result', {**owner, 'job':job['id'], 'seq':0,
                                  'text':'', 'done':True, 'error':True,
                                  'failure':'ollama_read_timeout'})
        self.assertTrue(accepted['accepted'])
        self.assertIsNone(relay.session['job'])
        self.assertTrue(job['done'])
        self.assertEqual(job['failure'], 'ollama_read_timeout')
        relay.job = None
        self.assertEqual(relay.status()['LOCAL_WORKER_HEALTH'], 'LOCAL_WORKER_HEALTHY')

    def test_timeout_then_next_inference_uses_clean_transport(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        good = canonical({'model':'llama3.2',
                          'message':{'role':'assistant','content':'Recovered'},
                          'done':True}) + b'\n'
        sent = []
        def rpc(action, body):
            sent.append((action, body.copy()))
            return {'accepted': True, 'active': True}
        original_local = worker.local
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response', side_effect=[TimeoutError(), io.BytesIO(good)]), \
             patch.object(worker, 'rpc', side_effect=rpc):
            with self.assertRaises(WorkerFailure) as raised:
                worker.infer({'job':'first','messages':MESSAGES,'seconds':90},{})
            self.assertEqual(raised.exception.category, 'ollama_cold_start_timeout')
            self.assertIsNot(worker.local, original_local)
            worker.infer({'job':'second','messages':MESSAGES,'seconds':90},{})
        self.assertEqual(sent[0][1]['failure'], 'ollama_cold_start_timeout')
        self.assertTrue(sent[-1][1]['done'])
        self.assertFalse(sent[-1][1]['error'])

    def test_malformed_and_incomplete_streams_do_not_contaminate_next_inference(self):
        valid_partial = canonical({'model':'llama3.2',
                                   'message':{'role':'assistant','content':'partial'},
                                   'done':False}) + b'\n'
        good = canonical({'model':'llama3.2',
                          'message':{'role':'assistant','content':'Recovered'},
                          'done':True}) + b'\n'
        for first, expected in ((b'bad\n', 'ollama_protocol_malformed_event'),
                                (valid_partial, 'incomplete_ollama_stream')):
            with self.subTest(category=expected):
                worker = OutboundWorker(self.config(), telemetry_store=False)
                sent = []
                def rpc(action, body):
                    sent.append(body.copy())
                    return {'accepted': True, 'active': True}
                first_response, next_response = io.BytesIO(first), io.BytesIO(good)
                with patch.object(worker, 'model_ready', return_value=True), \
                     patch('worker.client.open_response', side_effect=[first_response, next_response]), \
                     patch.object(worker, 'rpc', side_effect=rpc):
                    with self.assertRaises(WorkerFailure) as raised:
                        worker.infer({'job':'first','messages':MESSAGES,'seconds':90},{})
                    self.assertEqual(raised.exception.category, expected)
                    self.assertTrue(first_response.closed)
                    worker.infer({'job':'second','messages':MESSAGES,'seconds':90},{})
                self.assertEqual(sent[0]['failure'], expected)
                self.assertTrue(next_response.closed)
                self.assertTrue(sent[-1]['done'])

    def test_cancellation_then_next_inference_recovers(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        good = canonical({'model':'llama3.2',
                          'message':{'role':'assistant','content':'Recovered'},
                          'done':True}) + b'\n'
        first_response, next_response = io.BytesIO(good), io.BytesIO(good)
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response', side_effect=[first_response, next_response]), \
             patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}):
            worker.cancelled.set()
            with self.assertRaises(WorkerFailure) as raised:
                worker.infer({'job':'first','messages':MESSAGES,'seconds':90},{})
            self.assertEqual(raised.exception.category, 'cancellation')
            self.assertTrue(first_response.closed)
            worker.cancelled.clear()
            worker.infer({'job':'second','messages':MESSAGES,'seconds':90},{})
        self.assertTrue(next_response.closed)

    def test_delayed_first_ollama_event_within_deadline_succeeds(self):
        data = canonical({'model':'llama3.2',
                          'message':{'role':'assistant','content':'Loaded'},
                          'done':True}) + b'\n'
        class DelayedResponse(io.BytesIO):
            def read1(self, size=-1):
                time.sleep(.02)
                return super().read1(size)
        worker = OutboundWorker(self.config(), telemetry_store=False)
        response = DelayedResponse(data)
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response', return_value=response), \
             patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}):
            worker.infer({'job':'cold','messages':MESSAGES,'seconds':7},{})
        self.assertTrue(response.closed)

    def test_warm_and_cold_open_use_distinct_bounded_timeouts(self):
        data = canonical({'model':'llama3.2',
                          'message':{'role':'assistant','content':'Ready'},
                          'done':True}) + b'\n'
        for loaded, expected in ((True, OLLAMA_READ_SECONDS),
                                 (False, OLLAMA_COLD_START_SECONDS)):
            with self.subTest(loaded=loaded):
                worker = OutboundWorker(self.config(), telemetry_store=False)
                worker.model_was_loaded = loaded
                timeouts = []
                def opened(opener, request, timeout):
                    timeouts.append(timeout)
                    return io.BytesIO(data)
                with patch.object(worker, 'model_ready', return_value=True), \
                     patch('worker.client.open_response', side_effect=opened), \
                     patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}):
                    worker.infer({'job':'timing','messages':MESSAGES,'seconds':90},{})
                self.assertAlmostEqual(timeouts[-1], expected, delta=.1)

    def test_keep_alive_only_applies_to_a_real_bounded_job(self):
        config = self.config()
        config['OES_WORKER_KEEP_ALIVE_MINUTES'] = '10'
        worker = OutboundWorker(config, telemetry_store=False)
        data = canonical({'model':'llama3.2',
                          'message':{'role':'assistant','content':'Ready'},
                          'done':True}) + b'\n'
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response', return_value=io.BytesIO(data)) as opened, \
             patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}):
            worker.infer({'job':'timing','messages':MESSAGES,'seconds':20},{})
        opened.assert_called_once()
        self.assertEqual(json.loads(opened.call_args.args[1].data)['keep_alive'], '10m')
        self.assertAlmostEqual(opened.call_args.args[2], 15, delta=.1)
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response') as opened, \
             patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}):
            with self.assertRaisesRegex(WorkerFailure, 'job_deadline'):
                worker.infer({'job':'timing','messages':MESSAGES,'seconds':5},{})
        opened.assert_not_called()
        for value in ('-1', '16', '0', '1h'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                OutboundWorker({**config, 'OES_WORKER_KEEP_ALIVE_MINUTES': value}, telemetry_store=False)

    def test_cold_open_restores_normal_read_timeout(self):
        class Socket:
            def __init__(self): self.timeouts = []
            def settimeout(self, value): self.timeouts.append(value)
        class Raw: pass
        class FP: pass
        response = io.BytesIO(canonical({'model':'llama3.2',
            'message':{'role':'assistant','content':'Ready'},'done':True}) + b'\n')
        socket = Socket()
        response.fp = FP()
        response.fp.raw = Raw()
        response.fp.raw._sock = socket
        worker = OutboundWorker(self.config(), telemetry_store=False)
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response', return_value=response), \
             patch.object(worker, 'rpc', return_value={'accepted':True,'active':True}):
            worker.infer({'job':'cold','messages':MESSAGES,'seconds':90},{})
        self.assertEqual(socket.timeouts, [OLLAMA_READ_SECONDS])

    def test_ollama_timeout_is_bounded_and_fail_closed(self):
        worker = OutboundWorker(self.config(), telemetry_store=False)
        sent = []
        with patch.object(worker, 'model_ready', return_value=True), \
             patch('worker.client.open_response', side_effect=TimeoutError()), \
             patch.object(worker, 'rpc', side_effect=lambda action, body:
                          sent.append(body.copy()) or {'accepted':True,'active':True}):
            started = time.monotonic()
            with self.assertRaises(WorkerFailure) as raised:
                worker.infer({'job':'timeout','messages':MESSAGES,'seconds':7},{})
        self.assertLess(time.monotonic() - started, 1)
        self.assertEqual(raised.exception.category, 'ollama_cold_start_timeout')
        self.assertEqual(sent[-1]['failure'], 'ollama_cold_start_timeout')
        self.assertTrue(sent[-1]['error'])

    def test_ollama_read_timeout_and_connect_failure_are_distinct(self):
        first = canonical({'model':'llama3.2',
                           'message':{'role':'assistant','content':'partial'},
                           'done':False}) + b'\n'
        class ReadTimeout(io.BytesIO):
            def read1(self, size=-1):
                if self.tell() < len(self.getvalue()):
                    return super().read1(size)
                raise TimeoutError()
        cases = [(ReadTimeout(first), 'ollama_read_timeout'),
                 (OSError('loopback refused'), 'ollama_connect_failure')]
        for upstream, expected in cases:
            with self.subTest(category=expected):
                worker = OutboundWorker(self.config(), telemetry_store=False)
                sent = []
                behavior = ({'return_value': upstream} if not isinstance(upstream, Exception)
                            else {'side_effect': upstream})
                with patch.object(worker, 'model_ready', return_value=True), \
                     patch('worker.client.open_response', **behavior), \
                     patch.object(worker, 'rpc', side_effect=lambda action, body:
                                  sent.append(body.copy()) or {'accepted':True,'active':True}):
                    with self.assertRaises(WorkerFailure) as raised:
                        worker.infer({'job':'failed','messages':MESSAGES,'seconds':7},{})
                self.assertEqual(raised.exception.category, expected)
                self.assertEqual(sent[-1]['failure'], expected)

    def test_input_bounds(self):
        for messages in ([MESSAGES[0],*([MESSAGES[1]]*12)],
                         [MESSAGES[0],{'role':'user','content':'x'*4001}],
                         [MESSAGES[0],*([{'role':'assistant','content':'x'*4000}]*4),MESSAGES[1]]):
            with self.assertRaises(ValueError):messages_valid(messages)

    def test_default_worker_disabled(self):
        app=Flask(__name__); init_chat(app)
        self.assertEqual(app.config['OES_WORKER_ENABLED'],'false')

    def test_stalled_transport_wait_and_thread_count_are_bounded(self):
        worker=OutboundWorker(self.config(), telemetry_store=False)
        release=threading.Event()
        def stalled(*args):
            release.wait(2)
            return {'job':None}
        try:
            with patch.object(worker,'_rpc',side_effect=stalled) as rpc, \
                 patch('worker.client.RPC_SECONDS',.01):
                for _ in range(3):
                    with self.assertRaises(TimeoutError):worker.rpc('poll',{})
                self.assertEqual(rpc.call_count,2)
        finally:
            release.set()
