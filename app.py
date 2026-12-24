import os

from flask import Flask, abort, redirect, render_template, request, url_for
import rush_and_risk
from affiliate_registry import AFFILIATE_BY_SLUG, affiliate_groups, TRADING_NOTICE
from chat import init_chat
from product_intelligence import init_product_intelligence

app = Flask(__name__)
init_chat(app)
init_product_intelligence(app)

# Public website freshness and product endpoints live here so templates do not
# duplicate release-sensitive values.
app.config.update(
    SITE_STATUS_UPDATED="September 2026",
    OPENAI_ADS_PIXEL_ID=os.environ.get("OPENAI_ADS_PIXEL_ID", "").strip(),
    SPORTFOLIO_WEB_URL="https://sportfolio.otisexecutionsystems.com/",
)

OFFICIAL_INCEPTION_BADGE = "images/nvidia-inception-member.png"
SOCIAL_ORIGIN = "https://otisexecutionsystems.com"
# Owner-verified website affiliate channel. Other channel assignments stay separate.
AQUAFUNDED_WEBSITE = AFFILIATE_BY_SLUG["aquafunded"].referral_url


@app.context_processor
def inject_public_site_status():
    return {
        "site_status_updated": app.config["SITE_STATUS_UPDATED"],
        "openai_ads_pixel_id": app.config["OPENAI_ADS_PIXEL_ID"],
        "inception_badge": (OFFICIAL_INCEPTION_BADGE if os.path.isfile(
            os.path.join(app.static_folder, OFFICIAL_INCEPTION_BADGE)) else None),
        "social_origin": SOCIAL_ORIGIN,
        "social_url": SOCIAL_ORIGIN + request.path,
    }


@app.get('/healthz')
def healthz():
    """Website liveness only. Never consult optional AI dependencies."""
    return {'status': 'ok'}, 200, {'Cache-Control': 'no-store'}


@app.route("/")
def home():
    product = request.args.get('product', '')
    share = {
        'chaseingreen': ('chaseingreen', 'ChaseInGreen bull and bear emblem',
                         'ChaseInGreen | Otis Execution Systems',
                         'Explore OES’s trading research and risk planning companion.'),
        'lottovate': ('lottovate', 'Lottovate app artwork',
                      'Lottovate | Otis Execution Systems',
                      'Explore OES’s lottery assistant, available in public TestFlight beta.'),
        'sportfolio': ('sportfolio', 'Sportfolio athlete and stadium artwork',
                       'Sportfolio | Otis Execution Systems',
                       'Explore OES’s multi-sport platform in baseball field testing.'),
        'rush-and-risk': ('rush-and-risk', 'Rush or Risk game artwork',
                          'Rush or Risk | Otis Execution Systems',
                          'Explore OES’s Detroit-inspired arcade game and TestFlight beta.'),
    }.get(product)
    client_work = request.args.get('client', '') == 'drinks-with-friendz'
    if client_work:
        share = ('drinks-with-friendz', 'Drinks With Friendz client artwork',
                 'Drinks With Friendz | Client work by OES',
                 'Explore the Drinks With Friendz iPhone app developed by OES for a client-owned brand.')
    return render_template(
        "index.html",
        sportfolio_web_url=app.config["SPORTFOLIO_WEB_URL"],
        rush=rush_and_risk,
        social_image=share[:2] if share else None,
        share_title=share[2] if share else 'OES joins NVIDIA Inception | Otis Execution Systems',
        share_description=(share[3] if share else
                           'OES is entering a new era of intelligence, building applications and digital experiences from Detroit.'),
        social_url=(SOCIAL_ORIGIN + '/?client=drinks-with-friendz' if client_work else
                    SOCIAL_ORIGIN + '/?product=' + product if share else SOCIAL_ORIGIN + '/'),
    )


@app.get("/products")
def products():
    return render_template("products.html", rush=rush_and_risk,
                           sportfolio_web_url=app.config["SPORTFOLIO_WEB_URL"])


@app.get("/affiliates")
@app.get("/affiliates/<slug>")
def affiliates(slug=None):
    entry = AFFILIATE_BY_SLUG.get(slug) if slug else None
    if slug and entry is None:
        abort(404)
    groups = affiliate_groups((entry,)) if entry else affiliate_groups()
    return render_template("affiliates.html", groups=groups, entry=entry,
                           trading_notice=TRADING_NOTICE)


@app.get("/technology")
def technology():
    return render_template("technology.html")


@app.get("/business-solutions")
def business_solutions():
    return render_template("business_solutions.html")


@app.get("/products/rush-and-risk")
def rush_product():
    return render_template("rush_and_risk.html", rush=rush_and_risk,
                           social_image=('rush-and-risk', 'Rush or Risk game artwork'))


@app.get("/rush-or-risk")
def rush_or_risk():
    return render_template("rush_and_risk.html", rush=rush_and_risk,
                           social_image=('rush-and-risk', 'Rush or Risk game artwork'))


@app.get("/rush-or-risk/support")
def rush_or_risk_support():
    return render_template("rush_or_risk_support.html", rush=rush_and_risk)


@app.get("/rush-or-risk/privacy")
def rush_or_risk_privacy():
    return render_template("rush_or_risk_privacy.html", rush=rush_and_risk)


@app.route("/chaseingreen")
def chaseingreen():
    return redirect(url_for('chaseingreen_overview'))


@app.get('/products/chaseingreen')
def chaseingreen_overview():
    return render_template('chaseingreen.html',
                           social_image=('chaseingreen', 'ChaseInGreen bull and bear emblem'))


@app.get('/chaseingreen/getting-started')
def chaseingreen_getting_started():
    return render_template('chaseingreen_getting_started.html',
                           social_image=('chaseingreen', 'ChaseInGreen bull and bear emblem'))


@app.get('/chaseingreen/onboarding')
def chaseingreen_onboarding():
    return render_template('chaseingreen_onboarding.html',
                           social_image=('chaseingreen', 'ChaseInGreen bull and bear emblem'))


@app.get('/chaseingreen/onboarding/aquafunded')
def aquafunded_onboarding():
    return render_template('aquafunded_onboarding.html', affiliate_url=AQUAFUNDED_WEBSITE,
                           social_image=('chaseingreen', 'ChaseInGreen bull and bear emblem'))


@app.route("/lottovate")
def lottovate():
    return redirect(f"{url_for('home')}#products")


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
