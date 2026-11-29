import os

from flask import Flask, g, redirect, render_template, request, url_for
from chat import init_chat
from product_intelligence import init_product_intelligence
from android_interest import init_android_interest
from public_destinations import AQUAFUNDED_WEBSITE, active_community_invites
from marketing_metrics import init_marketing_metrics
from owner_analytics.routes import init_owner_knowledge
from public_knowledge import gold_price, snapshot, https_url

app = Flask(__name__)
init_chat(app)
init_product_intelligence(app)
init_android_interest(app)
init_marketing_metrics(app)

# Public website freshness and product endpoints live here so templates do not
# duplicate release-sensitive values.
app.config.update(
    DWF_MAPS_NOTICE_ENABLED=os.environ.get("OES_DWF_MAPS_NOTICE_ENABLED", "true").strip().lower() == "true",
    SITE_STATUS_UPDATED="September 2026",
    OPENAI_ADS_PIXEL_ID=os.environ.get("OPENAI_ADS_PIXEL_ID", "").strip(),
)

init_owner_knowledge(app)


def site_facts():
    if 'website_knowledge' not in g:
        g.website_knowledge = snapshot()[1]
    return g.website_knowledge


def app_store_url(facts, key):
    fact = facts.get(key, {})
    if fact.get('availability') == 'app_store':
        return next((url for url in fact['urls'] if url.startswith('https://apps.apple.com/')), '')
    return ''


def sportfolio_field_test_url(facts):
    record = facts.get('sportfolio', {})
    if record.get('availability') != 'field_test':
        return ''
    approved = record.get('urls', [])
    return next((url for url in approved if https_url(url)), '')


def lottovate_status(facts, closed_label='TestFlight · Closed to new testers'):
    if facts.get('lottovate', {}).get('availability') == 'closed':
        return closed_label
    return 'Check with OES for testing availability'


@app.context_processor
def inject_public_site_status():
    facts = site_facts()
    invites = active_community_invites()
    if app.config['OES_KNOWLEDGE_PUBLIC_DSN']:
        invites = {}
        for product in ('chaseingreen', 'lottovate'):
            fact = facts.get(product + '_community_invite')
            if fact and fact['product'] == product and fact['urls']:
                invites[product] = fact['urls'][0]
    return {
        "social_origin": "https://otisexecutionsystems.com",
        "social_url": "https://otisexecutionsystems.com" + request.path,
        "chase_app_store": app_store_url(facts, 'chaseingreen'),
        "dwf_app_store": app_store_url(facts, 'drinks_with_friendz'),
        "lottovate_status": lottovate_status(facts),
        "sportfolio_web_url": sportfolio_field_test_url(facts),
        "dwf_maps_notice": facts.get("dwf_maps_notice"),
        "chase_gold_price": gold_price(facts.get("chaseingreen_gold")),
        "site_status_updated": app.config["SITE_STATUS_UPDATED"],
        "openai_ads_pixel_id": app.config["OPENAI_ADS_PIXEL_ID"],
        "community_invites": invites,
    }


@app.get('/healthz')
def healthz():
    """Website liveness only. Never consult optional AI dependencies."""
    return {'status': 'ok'}, 200, {'Cache-Control': 'no-store'}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/chaseingreen")
def chaseingreen():
    return render_template("chaseingreen.html", social_image=("chaseingreen", "ChaseInGreen gold bull and bear emblem"))


@app.get("/chaseingreen/getting-started")
def chaseingreen_getting_started():
    return render_template("chaseingreen_getting_started.html")


@app.get('/chaseingreen/onboarding')
def chaseingreen_onboarding():
    return render_template('chaseingreen_onboarding.html')


@app.get('/chaseingreen/onboarding/aquafunded')
def aquafunded_onboarding():
    return render_template('aquafunded_onboarding.html', affiliate_url=AQUAFUNDED_WEBSITE)


@app.route("/lottovate")
def lottovate():
    return product_detail('lottovate')


PRODUCT_PAGES = {
    'lottovate': ('Lottovate', 'Beta testing · Not accepting new testers',
                  'Explore Michigan Daily 3 and Daily 4 results, compare historical patterns and organize your picks. No number or outcome is guaranteed.',
                  None, None, None),
    'sportfolio': ('Sportfolio', 'Baseball field testing',
                  'Keep teams, rosters, scoring and player records together. Baseball is the first sport in field testing.',
                  'Try the web field test', None, 'web_app_link_activated'),
    'drinks-with-friendz': ('Drinks With Friendz', 'Available on the App Store · Client work',
                          'An iPhone app developed by OES for the Drinks With Friendz client brand. Discover nearby venues and explore them on a map.',
                          'Download on the App Store', None,
                          'external_product_link_activated'),
    'scout': ('OES Scout', 'In development',
              'Scout is an OES project for supervised software operations and repository analysis.',
              None, None, None),
    'rush-and-risk': ('Rush & Risk', 'Public availability unconfirmed',
                      'Contact OES for confirmed product information.', None, None, None),
    'eyeball': ('Eyeball', 'Available on the OES website',
                'Eyeball is the public OES assistant. Ask about our technology or say hello. Do not share private information.',
                'Meet Eyeball', '/#eyeball', None),
}


@app.get('/products')
def products():
    return render_template('product_portfolio.html', products=PRODUCT_PAGES)


@app.get('/products/<slug>')
def product_detail(slug):
    if slug == 'chaseingreen':
        query = request.query_string.decode('latin-1')
        destination = url_for('chaseingreen')
        return redirect(f'{destination}?{query}' if query else destination)
    if slug not in PRODUCT_PAGES:
        return '', 404
    product = PRODUCT_PAGES[slug]
    destination = product[4]
    if slug == 'lottovate':
        product = (product[0], lottovate_status(site_facts(), 'Beta testing · Not accepting new testers'), *product[2:])
    if slug == 'sportfolio':
        destination = sportfolio_field_test_url(site_facts())
        if not destination:
            product = (product[0], 'Check with OES for field-test availability', *product[2:])
    if slug == 'drinks-with-friendz':
        destination = app_store_url(site_facts(), 'drinks_with_friendz')
        if not destination:
            product = (product[0], 'Client work', *product[2:])
    return render_template(
        'product_detail.html', slug=slug, product=product, destination=destination,
        social_image={
            'lottovate': ('lottovate', 'Lottovate app icon'),
            'sportfolio': ('sportfolio', 'Sportfolio athlete and stadium artwork'),
            'drinks-with-friendz': ('drinks-with-friendz', 'Drinks With Friendz neon logo'),
        }.get(slug),
    )


@app.route("/contact")
def contact():
    return redirect(f"{url_for('home')}#contact")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/drinks-with-friendz/privacy")
def drinks_with_friendz_privacy():
    return render_template("drinks_with_friendz_privacy.html")


@app.get("/previews/hamtramck-parks")
def hamtramck_parks_preview():
    """Independent, non-transactional procurement concept."""
    return render_template("hamtramck_parks_preview.html"), 200, {
        "X-Robots-Tag": "noindex, nofollow, noarchive",
        "Cache-Control": "public, max-age=300",
    }


if __name__ == "__main__":
    app.run(host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', '5000')),
            debug=os.environ.get('OES_DEV_DEBUG', 'true').lower() == 'true')
