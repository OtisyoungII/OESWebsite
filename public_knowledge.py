"""Approved public knowledge. Owner writes and public reads use separate roles."""
from datetime import datetime, timezone
from decimal import Decimal
import re
from urllib.parse import urlsplit

from flask import current_app, has_app_context

ORIGIN = 'https://otisexecutionsystems.com'
CHASE_STORE = 'https://apps.apple.com/us/app/chaseingreen/id6770096789'
DWF_STORE = 'https://apps.apple.com/us/app/drinks-with-friendz/id6803617345'
SPORT_TEST = 'https://sportfolio-api-ktd5.onrender.com/'
PRODUCTS = frozenset(('company', 'chaseingreen', 'drinks_with_friendz', 'lottovate',
                      'sportfolio', 'scout', 'rush_and_risk'))


def seed(product, text, **details):
    return {'product': product, 'text': text, 'source': ORIGIN, 'urls': [],
            'translations': {}, **details}


SEED = {
    'company_overview': seed('company', 'Otis Execution Systems LLC is a Detroit company developing intelligent software, trading technology, predictive products and digital platforms.'),
    'services': seed('company', 'OES builds AI, mobile/web apps, APIs, data systems, SaaS, automation and sports/trading technology; it also offers product consulting and digital-skills training.'),
    'chaseingreen': seed('chaseingreen', 'ChaseInGreen helps traders review market context, plan risk and log trades. Free covers essential context and planning. Gold adds AI market analysis, alerts and deeper planning tools. It is not a brokerage, exchange or wallet. Get it on the App Store.', availability='app_store', urls=[CHASE_STORE], source=CHASE_STORE),
    'chaseingreen_gold': seed('chaseingreen', 'Gold subscription pricing in the U.S. Confirm local pricing and terms in the App Store.', prices={'currency': 'USD', 'monthly_cents': 2999, 'annual_cents': 29999}, source=CHASE_STORE),
    'chaseingreen_android': seed('chaseingreen', 'ChaseInGreen is not available on Android. Android early-access registration is closed.', availability='closed'),
    'chaseingreen_boundary': seed('chaseingreen', 'ChaseInGreen is not a brokerage, exchange, wallet, or financial institution.'),
    'lottovate': seed('lottovate', 'Lottovate is an iOS lottery assistant in beta testing. Testing is closed to new testers. No number or outcome is guaranteed.', availability='closed'),
    'lottovate_boundary': seed('lottovate', 'Lottovate does not guarantee any number or outcome.'),
    'sportfolio': seed('sportfolio', 'Sportfolio is an OES multi-sport platform for teams and leagues. Baseball is the first sport in field testing, with rosters, live scoring and independent scorekeeping to help corroborate game stats and build lasting player records.', availability='field_test', urls=[SPORT_TEST]),
    'drinks_with_friendz': seed('drinks_with_friendz', 'OES developed Drinks With Friendz as client work. The iPhone app remains available on the App Store.', availability='app_store', urls=[DWF_STORE, 'https://drinkswithfriendz.com/', ORIGIN + '/drinks-with-friendz/privacy'], source=DWF_STORE),
    'dwf_maps_notice': seed('drinks_with_friendz', 'Drinks With Friendz is experiencing issues with its Google Maps integration. Some location-based features may be temporarily unavailable. The app remains available on the App Store.', service_status='disrupted'),
    'chaseingreen_setup': seed('chaseingreen', 'The ChaseInGreen getting-started guide covers iPhone and iPad setup and support.',
                                urls=[ORIGIN + '/chaseingreen/getting-started']),
    'product_communities': seed('company', 'Check the product pages for current community availability.',
                          urls=[ORIGIN + '/chaseingreen/getting-started', ORIGIN + '/lottovate']),
    'contact': seed('company', 'Contact OES at info@otisexecutionsystems.com for confirmed information.'),
}
SEED_REVISION = 'oes-public-knowledge-v1'
DEFAULT_LIMITATION = 'That information is not in the approved public OES facts.'


def https_url(value):
    if not isinstance(value, str) or len(value) > 240 or not value.isascii() or re.search(r'\s', value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme == 'https' and bool(url.hostname) and not (url.username or url.password)
    except ValueError:
        return False


def validate(fact_id, record):
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', fact_id) or not isinstance(record, dict):
        raise ValueError('Invalid fact ID or record')
    required = {'product', 'text', 'source', 'urls', 'translations'}
    optional = {'availability', 'service_status', 'prices', 'platforms', 'details'}
    if required - record.keys() or record.keys() - required - optional:
        raise ValueError('Invalid record fields')
    if record['product'] not in PRODUCTS or not https_url(record['source']):
        raise ValueError('Invalid product or verification URL')
    if not isinstance(record['text'], str) or not 1 <= len(record['text'].strip()) <= 320:
        raise ValueError('Statement must contain 1 to 320 characters')
    for key, limit in (('urls', 3), ('platforms', 4), ('details', 3)):
        value = record.get(key, [])
        if not isinstance(value, list) or len(value) > limit or not all(
                https_url(item) if key == 'urls' else isinstance(item, str) and 0 < len(item) <= 100
                for item in value):
            raise ValueError('Invalid supporting data')
    translations = record['translations']
    if not isinstance(translations, dict) or len(translations) > 8 or not all(
            re.fullmatch(r'[a-z]{2}(?:-[A-Z]{2})?', key) and isinstance(value, str)
            and 0 < len(value.strip()) <= 320 for key, value in translations.items()):
        raise ValueError('Invalid translations')
    if record.get('availability') not in (None, 'app_store', 'closed', 'field_test', 'unconfirmed'):
        raise ValueError('Invalid availability')
    if record.get('service_status') not in (None, 'disrupted', 'restored'):
        raise ValueError('Invalid service status')
    if fact_id in ('chaseingreen_community_invite', 'lottovate_community_invite'):
        product = fact_id.removesuffix('_community_invite')
        if record['product'] != product or len(record['urls']) != 1 or not re.fullmatch(
                r'https://discord\.gg/[A-Za-z0-9]+', record['urls'][0]):
            raise ValueError('Use an approved Discord invitation for that product')
    if 'prices' in record:
        prices = record['prices']
        if (not isinstance(prices, dict) or set(prices) != {'currency', 'monthly_cents', 'annual_cents'}
                or prices['currency'] != 'USD' or any(type(prices[key]) is not int
                or not 0 <= prices[key] <= 100_000_000 for key in ('monthly_cents', 'annual_cents'))):
            raise ValueError('Invalid USD price')
    return record


def gold_price(record):
    prices = record.get('prices') if record else None
    if not prices:
        return ''
    monthly = Decimal(prices['monthly_cents']) / 100
    annual = Decimal(prices['annual_cents']) / 100
    return f'${monthly:,.2f} monthly or ${annual:,.2f} annually'


def render(record, locale='en'):
    text = record['translations'].get(locale, record['text'])
    return ' '.join(part for part in (text, gold_price(record),
                    ' '.join(record.get('details', [])), ' '.join(record['urls'])) if part)


def snapshot(app=None):
    """Return only current published rows. A configured reader failure fails closed."""
    app = app or (current_app._get_current_object() if has_app_context() else None)
    if app is not None:
        reader = app.extensions.get('oes_public_knowledge_reader')
        if reader:
            try:
                return reader.snapshot()
            except Exception:
                app.logger.warning('public knowledge snapshot unavailable')
                return 'unavailable', {}
        if (app.config.get('OES_KNOWLEDGE_PUBLIC_DSN')
                or str(app.config.get('OES_KNOWLEDGE_REQUIRE_DATABASE', '')).lower() == 'true'):
            return 'unavailable', {}
        if not app.config.get('DWF_MAPS_NOTICE_ENABLED', True):
            return SEED_REVISION + '-maps-hidden', {key: value for key, value in SEED.items()
                                                   if key != 'dwf_maps_notice'}
    return SEED_REVISION, SEED


def public_text(locale='en', *, app=None):
    return {key: render(record, locale) for key, record in snapshot(app)[1].items()}


def parse_utc(value):
    if not value:
        return None
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}', value):
        raise ValueError('Use a UTC date and time')
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
