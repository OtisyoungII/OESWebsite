"""Read-only host inspection. No generation, credentials printed, or network search."""
import argparse
import json
import os
import subprocess
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

from .eyeball_conversation_eval import resource_sample


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(port, model):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    results = {'port': port, 'host': os.environ.get('COMPUTERNAME') or os.uname().nodename
               if hasattr(os, 'uname') else os.environ.get('COMPUTERNAME'),
               'model': model, 'resources': resource_sample(),
               'openai_api_key_present': bool(os.environ.get('OPENAI_API_KEY')),
               'queue_depth': None, 'queue_note': 'Use the authorized local worker/relay telemetry; Ollama residency is not queue depth.'}
    for path, name in (('/api/version', 'version'), ('/api/tags', 'installed'), ('/api/ps', 'resident')):
        try:
            with opener.open(f'http://127.0.0.1:{port}{path}', timeout=3) as response:
                raw = response.read(1_048_577)
                if len(raw) > 1_048_576:
                    raise ValueError('Oversize metadata')
                data = json.loads(raw)
            if name == 'version':
                results[name] = data.get('version')
            else:
                results[name] = [{k: item.get(k) for k in ('name', 'digest', 'size', 'size_vram', 'expires_at', 'details')}
                                 for item in data['models'] if item.get('name') == model]
        except (OSError, ValueError, KeyError, TypeError):
            results[name] = None
    try:
        results['ollama_ps'] = subprocess.check_output(['ollama', 'ps'], text=True, timeout=3,
                                                       stderr=subprocess.DEVNULL,
                                                       env={**os.environ, 'OLLAMA_HOST': f'127.0.0.1:{port}'}).strip()
    except (OSError, subprocess.SubprocessError):
        results['ollama_ps'] = None
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, choices=(11434, 11435), default=11434)
    parser.add_argument('--model', default='llama3.2:latest')
    args = parser.parse_args()
    print(json.dumps(probe(args.port, args.model), indent=2))
