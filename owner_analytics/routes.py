"""Private owner-only knowledge routes; absent unless explicitly configured."""
import hashlib
import json
import hmac
import os
import re
import secrets

from flask import (Blueprint, current_app, make_response, redirect, render_template,
                   request, url_for)

from .auth import (COOKIE, CSRF_COOKIE, LoginLimiter, OwnerAuthStore, PASSWORD, SESSION_SECONDS,
                   totp_counter, verify_password)
from knowledge_store import KnowledgeStore
from public_knowledge import parse_utc, render, snapshot, validate
from persistent_analytics.database import AnalyticsTarget


bp = Blueprint('owner_analytics', __name__, template_folder='templates')
HOST = re.compile(r'^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$')


def _enabled(value):
    return str(value).strip().lower() == 'true'


def _fingerprint():
    # Ephemeral rate-limit key only; never logged or persisted.
    value = request.remote_addr or 'unknown'
    secret = current_app.config['OES_OWNER_SESSION_SECRET'].encode('utf-8')
    return hmac.new(secret, value.encode('utf-8'), hashlib.sha256).digest()


def _login_csrf(value=None):
    nonce = value or secrets.token_urlsafe(24)
    secret = current_app.config['OES_OWNER_SESSION_SECRET'].encode('utf-8')
    signature = hmac.new(secret, nonce.encode('ascii'), hashlib.sha256).hexdigest()
    return f'{nonce}.{signature}'


def _valid_login_csrf(value):
    if not isinstance(value, str) or value.count('.') != 1 or len(value) > 160:
        return False
    nonce, signature = value.rsplit('.', 1)
    if not re.fullmatch(r'[A-Za-z0-9_-]{32}', nonce) or not re.fullmatch(r'[0-9a-f]{64}', signature):
        return False
    return hmac.compare_digest(_login_csrf(nonce), value)


def _security(response):
    response.headers['Cache-Control'] = 'no-store, private'
    response.headers['Content-Security-Policy'] = (
        "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'")
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


def _set_cookie(response, name, value, max_age):
    response.set_cookie(name, value, max_age=max_age, httponly=True,
                        secure=current_app.config['OES_OWNER_COOKIE_SECURE'],
                        samesite='Strict', path='/owner/knowledge')


def _clear(response):
    for name in (COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path='/owner/knowledge',
                               secure=current_app.config['OES_OWNER_COOKIE_SECURE'],
                               samesite='Strict')


def _login_page(error=None, status=200):
    csrf = _login_csrf()
    response = make_response(render_template(
        'owner_analytics/login.html', csrf_token=csrf, error=error), status)
    _set_cookie(response, CSRF_COOKIE, csrf, 600)
    return response


def _authenticated(csrf=False, touch=True):
    token = request.cookies.get(COOKIE)
    supplied = request.form.get('csrf_token', '') if csrf else None
    if csrf and not re.fullmatch(r'[A-Za-z0-9_-]{32}', supplied):
        return False
    try:
        return current_app.extensions['owner_analytics_auth'].validate(
            token, supplied, touch=touch)
    except Exception:
        return False


@bp.after_request
def secure_owner_response(response):
    return _security(response)


@bp.before_request
def canonical_owner_host():
    expected = current_app.config['OES_OWNER_CANONICAL_HOST']
    if not request.is_secure or request.host.lower() != expected:
        return 'Not found.', 404
    if request.method == 'POST':
        request.max_content_length = 16384
        if (request.content_length or 0) > 16384:
            return 'Invalid request size.', 413


@bp.get('/login')
def login_form():
    if _authenticated():
        return redirect(url_for('owner_analytics.dashboard'))
    return _login_page()


@bp.post('/login')
def login():
    limiter = current_app.extensions['owner_analytics_limiter']
    key = _fingerprint()
    if not limiter.allow(key):
        return _login_page('Sign-in unavailable.', 429)
    try:
        if not current_app.extensions['owner_analytics_auth'].allow_login(key):
            return _login_page('Sign-in unavailable.', 429)
    except Exception:
        return _login_page('Sign-in unavailable.', 503)
    csrf = request.form.get('csrf_token', '')
    if not (_valid_login_csrf(csrf)
            and hmac.compare_digest(csrf, request.cookies.get(CSRF_COOKIE, ''))):
        return _login_page('Sign-in unavailable.', 400)
    username = request.form.get('username', '')
    password = request.form.get('password', '')
    code = request.form.get('totp', '')
    password_valid = len(password) <= 256 and verify_password(password, current_app.config['OES_OWNER_PASSWORD_HASH'])
    valid = (hmac.compare_digest(username.encode('utf-8'), current_app.config['OES_OWNER_USERNAME'].encode('utf-8'))
             and password_valid)
    counter = totp_counter(current_app.config['OES_OWNER_TOTP_SECRET'], code) if valid else None
    try:
        accepted = counter is not None and current_app.extensions[
            'owner_analytics_auth'].consume_totp(counter)
        if not accepted:
            return _login_page('Sign-in unavailable.', 401)
        session = current_app.extensions['owner_analytics_auth'].create()
    except Exception:
        return _login_page('Sign-in unavailable.', 503)
    limiter.clear(key)
    try:
        current_app.extensions['owner_analytics_auth'].clear_login(key)
    except Exception:
        pass
    response = redirect(url_for('owner_analytics.dashboard'))
    _set_cookie(response, COOKIE, session.token, SESSION_SECONDS)
    _set_cookie(response, CSRF_COOKIE, session.csrf, SESSION_SECONDS)
    return response


@bp.get('/')
def dashboard():
    if not _authenticated():
        response = redirect(url_for('owner_analytics.login_form'))
        _clear(response)
        return response
    try:
        drafts, revisions = current_app.extensions['owner_knowledge_store'].owner_rows()
        active_revision, active = snapshot()
    except Exception:
        return 'Knowledge management unavailable.', 503
    return render_template('owner_analytics/dashboard.html',
                           drafts=[(key, version, record, render(record)) for key, version, record in drafts],
                           revisions=revisions, active_revision=active_revision,
                           active=[(key, render(record)) for key, record in active.items()],
                           csrf_token=request.cookies.get(CSRF_COOKIE, ''))


@bp.post('/change')
def change():
    if not _authenticated(csrf=True):
        return 'Invalid request.', 403
    action = request.form.get('action', '')
    fact_id = request.form.get('fact_id', '')
    try:
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', fact_id):
            raise ValueError('Invalid fact ID')
        version = int(request.form.get('version', '0'))
        record = validate(fact_id, json.loads(request.form['record'])) if action == 'draft' else None
        effective = parse_utc(request.form.get('effective', '')) if action == 'publish' else None
        expires = parse_utc(request.form.get('expires', '')) if action == 'publish' else None
        if (action == 'publish' and fact_id.endswith('_community_invite') and not expires):
            raise ValueError('Community invitations require a verified expiration')
        if expires and effective and expires <= effective:
            raise ValueError('Invalid expiration')
        current_app.extensions['owner_knowledge_store'].change(
            action, fact_id, current_app.config['OES_OWNER_USERNAME'], record=record, version=version,
            effective_at=effective, expires_at=expires)
    except (ValueError, TypeError, KeyError):
        return 'Invalid change. Reload the dashboard and review the current draft.', 400
    except Exception:
        return 'Knowledge management unavailable.', 503
    return redirect(url_for('owner_analytics.dashboard'), code=303)


@bp.post('/logout')
def logout():
    token = request.cookies.get(COOKIE)
    if not _authenticated(csrf=True, touch=False):
        return 'Invalid request.', 400
    try:
        current_app.extensions['owner_analytics_auth'].delete(token)
    except Exception:
        pass
    response = redirect(url_for('owner_analytics.login_form'))
    _clear(response)
    return response


def init_owner_knowledge(app):
    defaults = {
        'OES_OWNER_KNOWLEDGE_ENABLED': 'false',
        'OES_KNOWLEDGE_REQUIRE_DATABASE': 'false',
        'OES_OWNER_USERNAME': '', 'OES_OWNER_PASSWORD_HASH': '',
        'OES_OWNER_TOTP_SECRET': '', 'OES_OWNER_SESSION_SECRET': '',
        'OES_OWNER_COOKIE_SECURE': 'true', 'OES_OWNER_CANONICAL_HOST': '',
    }
    for key in ('OES_KNOWLEDGE_OWNER_DSN', 'OES_KNOWLEDGE_PUBLIC_DSN',
                'OES_KNOWLEDGE_DATABASE', 'OES_KNOWLEDGE_SCHEMA', 'OES_KNOWLEDGE_TOPIC_DSN'):
        defaults[key] = ''
    for key, default in defaults.items():
        app.config.setdefault(key, os.environ.get(key, default))
    app.config['OES_OWNER_COOKIE_SECURE'] = _enabled(app.config['OES_OWNER_COOKIE_SECURE'])
    target = None
    try:
        target = AnalyticsTarget(app.config['OES_KNOWLEDGE_DATABASE'], app.config['OES_KNOWLEDGE_SCHEMA'])
    except ValueError:
        return False
    read_dsn = str(app.config['OES_KNOWLEDGE_PUBLIC_DSN']).strip()
    if read_dsn and target.schema and target.expected_database:
        app.extensions['oes_public_knowledge_reader'] = KnowledgeStore(read_dsn, target)
    topic_dsn = str(app.config['OES_KNOWLEDGE_TOPIC_DSN']).strip()
    if topic_dsn and target.schema and target.expected_database and topic_dsn not in {
            read_dsn, app.config['OES_KNOWLEDGE_OWNER_DSN']}:
        from chat.postgres_company_topic import PostgresCompanyTopicStore
        app.extensions['chat_company_topics'] = PostgresCompanyTopicStore(topic_dsn, target)
    if not _enabled(app.config['OES_OWNER_KNOWLEDGE_ENABLED']):
        return False
    database_url = str(app.config.get('OES_KNOWLEDGE_OWNER_DSN', '')).strip()
    required = (database_url, app.config['OES_OWNER_USERNAME'],
                app.config['OES_OWNER_PASSWORD_HASH'], app.config['OES_OWNER_TOTP_SECRET'],
                app.config['OES_OWNER_SESSION_SECRET'], app.config['OES_OWNER_CANONICAL_HOST'])
    if (not all(required) or not read_dsn or database_url == read_dsn
            or not app.config['OES_OWNER_COOKIE_SECURE']):
        return False
    try:
        import base64
        totp_key = base64.b32decode(
            str(app.config['OES_OWNER_TOTP_SECRET']).strip().upper(), casefold=True)
    except Exception:
        return False
    canonical = str(app.config['OES_OWNER_CANONICAL_HOST']).strip().lower()
    if (not PASSWORD.fullmatch(str(app.config['OES_OWNER_PASSWORD_HASH']))
            or len(totp_key) < 20 or not 1 <= len(str(app.config['OES_OWNER_USERNAME'])) <= 64):
        return False
    if not HOST.fullmatch(canonical) or '..' in canonical:
        return False
    app.config['OES_OWNER_CANONICAL_HOST'] = canonical
    try:
        if not target.schema or not target.expected_database:
            return False
        auth = OwnerAuthStore(database_url, app.config['OES_OWNER_SESSION_SECRET'],
                              target=target)
    except ValueError:
        return False
    app.extensions['owner_analytics_auth'] = auth
    app.extensions['owner_knowledge_store'] = KnowledgeStore(database_url, target)
    app.extensions['owner_analytics_limiter'] = LoginLimiter()
    app.register_blueprint(bp, url_prefix='/owner/knowledge')
    return True
