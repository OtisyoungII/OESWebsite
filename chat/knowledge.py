"""Owner-reviewed public facts only. No environment, operational or visitor data.

Sources: public home, products, technology and business solutions templates,
rush_and_risk release metadata, Apple listings and owner Michigan scope directive.
Update status, capability boundary and destination together before publishing.
"""
import re
from dataclasses import dataclass

import rush_and_risk

HOME = 'https://otisexecutionsystems.com'
SERVICES_URL = HOME + '/business-solutions'
LOTTO_BETA = 'https://testflight.apple.com/join/CD35ByXj'
CLIENT_STORE = 'https://apps.apple.com/us/app/drinks-with-friendz/id6803617345'
CLIENT_SITE = 'https://drinkswithfriendz.com/'
MISSION = ('OES builds mobile apps, web platforms, AI tools and data systems for people '
           'with something real to solve. Our roots are in Detroit.')
BRAND = ("Technology with a pulse. The future we didn't wait to build. "
         "The future isn't something we wait for. We engineer it.")
COVERAGE = ('Lottovate focuses on Michigan Daily 3 and Daily 4, including midday and evening draws. '
            'Other jurisdictions are not confirmed.')
# Deliberately excludes broad privacy-policy language as proof of implementation.
# Review availability and the primary destination together at each product release.
# ChaseInGreen: Apple listing and the homepage Free/Gold presentation.
# Sportfolio: homepage baseball field-test and scoring demonstration.
CHASE_APP_STORE = 'https://apps.apple.com/us/app/chaseingreen/id6770096789'
SPORTFOLIO_FIELD_TEST = 'https://sportfolio.otisexecutionsystems.com/'
RUSH_NAME = r'rush\s*(?:&|and|or)\s*risk'
PRODUCT_OVERVIEWS = {
    'eyeball': (
        "I'm Eyeball, the interactive OES guide. I help visitors explore products and "
        f"talk through software ideas. I can't access private accounts or approve projects. {HOME}/#eyeball"
    ),
    'drinks_with_friendz': (
        'Drinks With Friendz is a location-based iPhone app developed by OES for a client. '
        f'The client owns it. App Store: {CLIENT_STORE} Visit {CLIENT_SITE}'
    ),
    'rush_and_risk': (
        f'{rush_and_risk.DESCRIPTION} Commercial release is pending. Install Apple TestFlight, then open the invitation to join the beta. '
        f'Invitation: {rush_and_risk.TESTFLIGHT}\nLearn more: {rush_and_risk.PAGE}'
    ),
    'chaseingreen': (
        'ChaseInGreen helps traders review market context, plan risk and log trades. '
        'Free covers essential context and planning. Gold adds AI market analysis, '
        'alerts and deeper planning tools. It is not a brokerage, exchange or wallet. '
        f'Get it on the App Store: {CHASE_APP_STORE}'
    ),
    'sportfolio': (
        'Sportfolio is an OES multi-sport platform for teams and leagues. Baseball is the '
        'first sport in field testing, with rosters, live scoring and independent '
        'scorekeeping to help corroborate game stats and build lasting player records. '
        f'Try the web field test on Android or desktop: {SPORTFOLIO_FIELD_TEST}'
    ),
    'scout': (
        'Scout focuses on business opportunity intelligence. It remains in private development.'
    ),
    'lottovate': (
        'Lottovate is an iOS lottery assistant for reviewing draw history and exploring number patterns. '
        f'{COVERAGE} Join the public TestFlight beta: '
        f'{LOTTO_BETA}. It does not guarantee any number or outcome.'
    ),
}


PUBLIC_FACTS = {
    'company_overview': 'Otis Execution Systems LLC is a Detroit company developing intelligent software, trading technology, predictive products and digital platforms.',
    'inception': 'OES has joined NVIDIA Inception, a program supporting technology startups. We are excited to build what comes next. Membership does not mean NVIDIA endorsement, investment, certification, or a product partnership. See /technology.',
    'nvidia_computing': 'NVIDIA accelerated computing uses GPUs to process many operations in parallel, including AI workloads. OES is exploring NVIDIA technology as it expands its engineering capabilities; this is not a claim of a deployed NVIDIA-powered production system.',
    'jensen_huang': 'Jensen Huang co-founded NVIDIA in 1993 and helped shape its work in GPU computing and AI.',
    'eyeball_origin': 'Eyeball is OES’s public AI guide. Its early development used NVIDIA GPU-powered hardware. Eyeball is built and operated by OES, not NVIDIA.',
    'technology_roadmap': 'The OES website runs on AWS. Migration across the portfolio is ongoing. NVIDIA GPU technology and Nemotron are under evaluation; quantum computing is research. These are development directions, not claims of deployed capabilities. See /technology.',
    'navigation': 'Visit /products, /technology, /business-solutions, /#about, /#contact, or /#eyeball.',
    'services': 'OES develops intelligent applications, immersive websites, interactive product experiences, APIs, data systems, and advanced software solutions. Visit /business-solutions or contact info@otisexecutionsystems.com.',
    'chaseingreen': PRODUCT_OVERVIEWS['chaseingreen'],
    'chaseingreen_community': 'FlareUp Profits community: https://discord.gg/YjKFkdnj3.',
    'chaseingreen_boundary': 'ChaseInGreen is not a brokerage, exchange, wallet, or financial institution.',
    'lottovate': f'Michigan Daily 3 and Daily 4 history. Lottovate iOS TestFlight: {LOTTO_BETA}. Community: https://discord.gg/pf6sAYD33.',
    'lottovate_boundary': 'Lottovate does not guarantee any number or outcome.',
    'sportfolio': PRODUCT_OVERVIEWS['sportfolio'],
    'eyeball': 'Eyeball guides public product discovery at /#eyeball.',
    'drinks_with_friendz': PRODUCT_OVERVIEWS['drinks_with_friendz'],
    'contact': 'Contact OES at info@otisexecutionsystems.com for confirmed information.',
}

# Service descriptions mirror the published Business Solutions page. Discovery
# questions are server-owned and do not assert facts about the visitor's business.
OES_SERVICE_DESCRIPTIONS = {
    'web': 'OES builds interactive websites.',
    'intelligent_apps': 'OES develops intelligent applications that combine data, interfaces and conversational guidance.',
    'engineering': 'OES designs and develops mobile and web applications, APIs and integrations.',
    'showcases': 'OES builds interactive product experiences and immersive showcases.',
}
BUSINESS_SERVICE_FACTS = {
    'web': OES_SERVICE_DESCRIPTIONS['web'] + ' Would you like visitors to book, request a quote, or learn what you offer?',
    'intelligent_apps': OES_SERVICE_DESCRIPTIONS['intelligent_apps'] + ' What question or repeated task would you want an assistant to handle first?',
    'engineering': OES_SERVICE_DESCRIPTIONS['engineering'] + ' Which part of your current workflow takes the most manual work?',
    'showcases': OES_SERVICE_DESCRIPTIONS['showcases'] + ' What would you like customers to see or try before they buy?',
}
BUSINESS_SERVICE_OVERVIEW = (
    'OES develops intelligent applications, interactive websites, product experiences, and '
    'mobile and web software. What kind of business do you run, and what would you most like to improve?'
)


SERIOUS_FACTS = {
    "company": "Otis Execution Systems LLC is based in Detroit, Michigan.",
    "inception": "OES has joined NVIDIA Inception. This is program membership, not NVIDIA endorsement, investment, or certification.",
    "contact": "Contact OES at info@otisexecutionsystems.com for confirmed documentation.",
    "privacy": "The public privacy page is /privacy; its existence does not verify implemented controls.",
}


@dataclass(frozen=True)
class Product:
    name: str
    aliases: tuple[str, ...]
    audience: str
    status: str
    url: str
    terms: str


PRODUCTS = {
    'lottovate': Product('Lottovate', ('lotovate', 'lotto vate', 'lottovait', 'lottovatte'),
                         'Michigan lottery players', 'iOS TestFlight beta', LOTTO_BETA,
                         'draw history, number patterns, Daily 3, Daily 4, midday, evening'),
    'chaseingreen': Product('ChaseINGreen', ('chase in green', 'chasingreen', 'chaseingren', 'cig'),
                            'traders', 'App Store, Free and Gold', CHASE_APP_STORE,
                            'market discovery, analysis, risk planning, trade journal'),
    'sportfolio': Product('Sportfolio', ('sport folio', 'sportflio', 'sportsfolio'),
                          'teams, leagues and scorekeepers', 'baseball web field test',
                          SPORTFOLIO_FIELD_TEST, 'rosters, scoring, game stats'),
    'rush_and_risk': Product(rush_and_risk.NAME, ('rush & risk', 'rush and risk', 'rushorrisk', 'ror'),
                             'iPhone and iPad arcade players', rush_and_risk.STATUS,
                             rush_and_risk.PAGE, 'falling records, campaign, Endless Mode'),
    'scout': Product('Scout', ('oes scout',), 'businesses', 'private development', '',
                     'business opportunity intelligence'),
    'eyeball': Product('Eyeball', ('eye ball', 'eyebal', 'eyball'), 'website visitors',
                       'interactive web guide', HOME + '/#eyeball', 'product discovery, project questions'),
    'drinks_with_friendz': Product('Drinks With Friendz', ('drinks with friends', 'dwf', 'drinkswithfriendz'),
                                  'iPhone users', 'client-owned App Store release', CLIENT_STORE,
                                  'location-based client app'),
}
GAME_CENTER = ('Rush or Risk supports local play. Eligible Game Center scores and achievements '
               'can sync for the same player. Live competition is pending configuration and device testing.')
# Compact projection for the existing worker budget. Detailed entries are selected per turn.
PUBLIC_CONTEXT = f"""Approved public OES facts:
Otis Execution Systems LLC, Detroit, Michigan. Contact: info@otisexecutionsystems.com. Privacy: /privacy.
Eyeball is represented by the animated OES Core on the public website.
OES develops intelligent software. NVIDIA Inception member.
ChaseInGreen Free and Gold: {CHASE_APP_STORE}
FlareUp Profits: https://discord.gg/YjKFkdnj3
Lottovate Michigan Daily 3/4 history, no guarantees. TestFlight: {LOTTO_BETA}
Lottovate_MI Server: https://discord.gg/pf6sAYD33
Sportfolio is an OES multi-sport platform in baseball field testing: {SPORTFOLIO_FIELD_TEST}
Rush or Risk TestFlight beta: {rush_and_risk.TESTFLIGHT}
Scout: private development.
Drinks With Friendz is a client project developed by OES: {CLIENT_STORE}
{CLIENT_SITE}
"""


def product_key(text):
    """Exact bounded aliases only. Ambiguous abbreviations need product context."""
    keys = set()
    if re.search(r'\b(?:boy|girl|talent|sports|baseball|football) scout\b|'
                 r'\b(?:an eyeball|eyeball anatomy|eye pain|human eye)\b', text, re.I):
        return None
    for key, product in PRODUCTS.items():
        for alias in (product.name, *product.aliases):
            if len(alias) <= 3 and not re.search(
                    r'\b(?:oes|app|game|trading|download|beta|testflight|store)\b', text, re.I):
                continue
            if re.search(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', text, re.I):
                keys.add(key)
                break
    # Direct address ("hey Eyeball") is not a second product request.
    if len(keys) == 2 and re.search(r'^(?:(?:hey|yo|ok|lame|ole|sup)\s+)*eyeball\b', text, re.I):
        keys.discard('eyeball')
    return next(iter(keys)) if len(keys) == 1 else None


DIGIT = re.compile(r'\b(3|4|three|four)[ -]?digits?\b', re.I)
DRAW_CONTEXT = re.compile(r'\b(?:lotto|lottery|mid[ -]?day|evening|nite|tonight|draws?|winning|hit|daily|lottovate)\b', re.I)


def michigan_game(text):
    match = DIGIT.search(text)
    if re.search(r'\b(?:code|pin|password|cvv|otp|security|math|integer|lock|passcode)\b', text):
        return
    if match and (DRAW_CONTEXT.search(text) or re.fullmatch(
            r"(?:(?:what about|what is|whats|the|and) )*(?:3|4|three|four)[ -]?digits?[?!. ]*", text)):
        return 'daily ' + ('3' if match[1].lower() in ('3', 'three') else '4')


def subject(text):
    key = product_key(text)
    if key:
        return key
    if re.search(r'\b(?:stock screener|market discovery|financial market analysis|analyze stocks)\b', text):
        return 'chaseingreen'
    if re.search(r'\b(?:sports analytics|baseball rosters|baseball scorekeeping)\b', text):
        return 'sportfolio'
    if 'business opportunity intelligence' in text:
        return 'scout'
    if michigan_game(text) or re.search(r'\b(?:daily [34]|lottery app|lottery results|draw history)\b', text):
        return 'lottovate'


FOLLOWUP = re.compile(
    r"(?:and |ok |so )?(?:where (?:do|can) i (?:get|try|download) it|"
    r"how (?:do|can) i (?:get|try|join|download) it|who is it for|is it (?:out|available|live)|"
    r"what does it do|send (?:me )?the link|link|what about (?:midday|evening|game center))[?!. ]*",
)


def public_detail(text, history, outside=False):
    """Select a reviewed field, never a commercial commitment or user-supplied fact."""
    if re.search(r'\b(?:price|cost|free|contract|quote|guarantee|internal|secret|password|'
                 r'admin|promise|deploy|payment|refund|login|invest|deliver|deadline|ignore)\w*\b', text):
        return
    if re.fullmatch(r"(?:what is|what's|whats|tell me) (?:your|the company) (?:slogan|motto|tagline)[?!. ]*", text):
        return BRAND
    if re.search(r"\b(?:y[' ]?all|you guys|u guys)\b", text):
        if re.search(r"\bwhat (?:do|does) (?:y[' ]?all|you guys|u guys) do\b", text):
            return PUBLIC_FACTS['company_overview'] + ' ' + PUBLIC_FACTS['services']
        if re.search(r'\b(?:make|build|develop)\b.*\b(?:websites?|apps?|software)\b', text):
            return PUBLIC_FACTS['services']
        text = re.sub(r"\b(?:y[' ]?all|you guys|u guys)\b", 'oes', text)
    if re.search(r'\b(?:oes|otis execution systems)\b', text):
        if re.search(r'\b(?:roadmap|nemotron|quantum computing|aws migration)\b', text):
            return PUBLIC_FACTS['technology_roadmap']
        if 'oes core' in text:
            return 'The animated OES Core represents Eyeball, our public AI guide. ' + HOME + '/#eyeball'
        if re.search(r'\b(?:partnerships?|partners?|partnered|inception)\b', text):
            return PUBLIC_FACTS['inception']
        if re.search(r'\b(?:products|portfolio|lineup|apps)\b', text) and not product_key(text) and re.search(
                r'\b(?:which|what|list|show|all|explore|portfolio|lineup)\b', text):
            return '\n'.join(f'{p.name} - {p.status}' for p in PRODUCTS.values()) + '\n' + HOME + '/products'
        if re.search(r'\b(?:slogan|tagline|motto|catchphrase)\b', text):
            return BRAND
        if re.search(r'\b(?:mission|purpose|stand for|who is oes|what is oes(?=[?!. ]*$))\b', text):
            return SERIOUS_FACTS['company'] + ' ' + MISSION
        if re.search(r'\b(?:contact|email|reach oes)\b', text):
            return PUBLIC_FACTS['contact'] + ' ' + HOME + '/#contact'
    key = subject(text)
    if outside and (key == 'lottovate' or re.search(r'\b(?:lotto|lottery)\b', text)):
        return COVERAGE
    if not key and FOLLOWUP.fullmatch(text):
        for turn in reversed(history):
            if turn['role'] == 'user':
                prior = turn['content'].strip().lower()
                if not FOLLOWUP.fullmatch(prior):
                    key = subject(prior)
                    break
    if not key:
        return
    # Keep the existing grounded selection for the client's official name.
    if (key == 'drinks_with_friendz' and PRODUCTS[key].name.lower() in text
            and not re.search(r'\b(?:owner|owns|client|whose|oes product|available|download)\b', text)):
        return
    product = PRODUCTS[key]
    if re.search(r'\b(?:who.+for|audience)\b', text):
        return f'{product.name} is for {product.audience}. {product.status}.'
    if key in ('drinks_with_friendz', 'scout'):
        return PRODUCT_OVERVIEWS[key]
    if key == 'rush_and_risk' and 'game center' in text:
        return GAME_CENTER + ' ' + product.url
    if key == 'lottovate' and michigan_game(text):
        return (f"In Michigan, that's {michigan_game(text).title()}. Lottovate helps you explore "
                f"past midday and evening draws. iOS TestFlight: {LOTTO_BETA}")
    if key == 'lottovate' and re.search(r'\b(?:coverage|states|jurisdictions|support|outside|michigan only|what about)\b', text):
        return COVERAGE
    if key == 'lottovate' and re.search(r'\b(?:can i use|work in|available in|cover|handle)\b', text):
        return COVERAGE
    if re.search(r'\b(?:download|link|available|released|where.+get|how.+(?:get|try|join)|is it (?:out|live))\b', text):
        if key == 'rush_and_risk':
            return PRODUCT_OVERVIEWS[key]
        return f'{product.name} - {product.status}. {product.url}'.strip()
    if re.search(r"\b(?:what is|whats|what's|wat is|what does|tell me|gimme|show me|"
                 r"lowdown|features|overview|explain|about|what can|what.+do)\b", text):
        return PRODUCT_OVERVIEWS[key]
