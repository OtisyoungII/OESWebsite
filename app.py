import os

from flask import Flask, redirect, render_template, url_for
import rush_and_risk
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
    SPORTFOLIO_WEB_URL=os.environ.get(
        "SPORTFOLIO_WEB_URL",
        "https://sportfolio-api-ktd5.onrender.com/",
    ),
)


@app.context_processor
def inject_public_site_status():
    return {
        "site_status_updated": app.config["SITE_STATUS_UPDATED"],
        "openai_ads_pixel_id": app.config["OPENAI_ADS_PIXEL_ID"],
    }


@app.get('/healthz')
def healthz():
    """Website liveness only. Never consult optional AI dependencies."""
    return {'status': 'ok'}, 200, {'Cache-Control': 'no-store'}


@app.route("/")
def home():
    # Place only the authorized member-portal asset at this path. Text membership
    # disclosure remains usable until the approved badge is supplied.
    badge = "images/nvidia-inception-member.png"
    return render_template(
        "index.html",
        sportfolio_web_url=app.config["SPORTFOLIO_WEB_URL"],
        rush=rush_and_risk,
        inception_badge=badge if os.path.isfile(os.path.join(app.static_folder, badge)) else None,
    )


@app.get("/products")
def products():
    return render_template("products.html", rush=rush_and_risk,
                           sportfolio_web_url=app.config["SPORTFOLIO_WEB_URL"])


@app.get("/technology")
def technology():
    return render_template("technology.html")


@app.get("/business-solutions")
def business_solutions():
    return render_template("business_solutions.html")


@app.get("/products/rush-and-risk")
def rush_product():
    return render_template("rush_and_risk.html", rush=rush_and_risk)


@app.get("/rush-or-risk")
def rush_or_risk():
    return render_template("rush_and_risk.html", rush=rush_and_risk)


@app.get("/rush-or-risk/support")
def rush_or_risk_support():
    return render_template("rush_or_risk_support.html", rush=rush_and_risk)


@app.get("/rush-or-risk/privacy")
def rush_or_risk_privacy():
    return render_template("rush_or_risk_privacy.html", rush=rush_and_risk)


@app.route("/chaseingreen")
def chaseingreen():
    return redirect(f"{url_for('home')}#products")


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
