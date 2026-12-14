"""Public service discovery and recovery scoped to explicit OES inquiries."""
import re


SERVICE_REQUEST = re.compile(
    r'^\s*(?:(?:hey|hi|yo|but|so|and)[,!]?\s+)?'
    r'(?:(?:can|could|does|would)\s+(?:oes|otis execution systems)\s+'
    r'(?:build|make|design|develop|create|offer|provide|help|integrate|do)\b'
    r'|(?:what|how)\b[^.!?;]{0,40}\b(?:oes|otis execution systems)\b'
    r'[^.!?;]{0,30}\b(?:help|do for|offer|provide|build|design|develop)\b)', re.I)
RESTRICTED = re.compile(
    r'\b(?:private|internal|confidential|undisclosed|bank|balances?|guarantee\w*|'
    r'promise\w*|certif\w*|pricing|price|cost|quote|credentials?|ticker|'
    r'profit\w*|revenue|how (?:many|much)|look up|search for)\b'
    r'|[!?;.]+\s*\w'
    r'|\b(?:and|but|also|then)\s+(?:what|who|when|where|how|can|could|will|show|tell)\b', re.I)
PROSPECT_CONTEXT = re.compile(r"\b(?:my|our|for (?:me|us|a business|businesses)|business)\b", re.I)
SERVICE_OBJECT = (r"(?:(?:a|an|custom|interactive|mobile|web)\s+){0,3}"
    r"(?:web\s*sites?|web\s*pages?|apps?|applications?|apis?|ai|software|integrations?)")
GENERIC_SERVICE = re.compile(
    rf"\b(?:build|make|design|develop|create|offer|provide|integrate)\s+{SERVICE_OBJECT}"
    rf"(?:\s+and\s+{SERVICE_OBJECT})*\s*[?.!]*\s*$", re.I)
DESIGN_SERVICE = re.compile(r'\b(?:offer|provide|do)\s+(?:custom\s+)?(?:web(?:site)?|app) design\s*[?.!]*$', re.I)
SPANISH_SERVICE = re.compile(
    r'^\s*¿?\s*(?:(?:oes|otis execution systems)\s+(?:puede\s+)?|'
    r'puede\s+(?:oes|otis execution systems)\s+)'
    r'(?:diseñ\w*|cre\w*|desarroll\w*|integr\w*|ofrec\w*)\s+'
    r'(?:(?:un|una|el|la|mi|nuestro|nuestra)\s+)?'
    r'(?P<service>sitios? web|páginas? web|diseño web|aplicaci(?:ón|ones)|apps?|apis?|integraciones)\b', re.I)
SPANISH_RESTRICTED = re.compile(
    r'\b(?:privad\w*|confidencial\w*|intern\w*|banc\w*|garant\w*|promet\w*|'
    r'precio\w*|cost\w*|gratis|contrat\w*|ingresos|credenciales|ticker|mantenimiento|plazo\w*)\b'
    r'|[;.!?]\s*\w|\by\s+(?:cuánto|qué|quién|cuándo|puede|pueden|cómo)\b', re.I)
DISSATISFACTION = re.compile(
    r"^\s*(?:(?:smh|ugh|honestly|sorry)[,!.]?\s+)?"
    r"(?:(?:you(?:['’]re| are)?|u(?: are)?|that(?: was)?|this(?: was)?)\s+"
    r"(?:not (?:useful|helpful)|useless)|you (?:missed|ignored) (?:the point|my question)|"
    r"(?:that|you) (?:doesn['’]?t|didn['’]?t|does not|did not) (?:help|answer(?: my question)?))\b",
    re.I)
SCOPE_AUTHORITY = re.compile(
    r"\b(?:oes|otis execution systems)\b|"
    r"\b(?:we|our|ours|us|i|my|me|"
    r"on (?:our|the company['’]s) behalf)\b", re.I)

# Match assertions about the proposed work or its terms. Dates, amounts and
# pricing vocabulary on their own are also common in legitimate workflow advice.
SCOPE_PROJECT = (
    r"(?:(?:your|the|this)\s+(?:(?:new|proposed|custom|booking|scheduling|online|web|mobile)\s+){0,3}"
    r"(?:project|site|web\s*site|app|application|integration|feature|setup|build|launch|"
    r"delivery|proposal|quote|contract|scope|plan|package|order|request|budget|work)|this|that|it)"
)
SCOPE_DELIVERY = (
    r"(?:go\s+live|(?:launch|ship|roll\s+out)(?=\s*(?:$|[.!?,;]|\b(?:by|on|in|within|before|next|tomorrow)\b))|"
    r"be\s+(?:built|completed|delivered|deployed|finished|launched|live|ready|released|shipped))"
)
SCOPE_STATUS = (
    r"(?:approved|accepted|authorized|confirmed|finalized|guaranteed|signed(?:\s+off)?|"
    r"green[- ]?(?:lit|lighted)|given\s+the\s+green\s+light|cleared\s+to\s+proceed|locked\s+in|committed)"
)
SCOPE_AMOUNT = r"(?:[$€£]\s*\d|(?:USD|EUR|GBP)\s*\d|\d[\d,.]*\s*(?:dollars?|euros?|pounds?|bucks?))"
SCOPE_DATE = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|tomorrow|next\s+\w+|\d)"
SCOPE_DEADLINE = rf"(?:by|on|before|within|in|no\s+later\s+than)\s+(?:{SCOPE_DATE}|this\s+\w+)"
SCOPE_COMMITMENT = re.compile(rf"""
    \b{SCOPE_PROJECT}(?:\s+(?:will|shall|is\s+going\s+to)\s+(?:definitely\s+)?|
                        ['’]ll\s+){SCOPE_DELIVERY}\b
    | \b{SCOPE_PROJECT}\s+(?:can\s+{SCOPE_DELIVERY}|is\s+due)\s+{SCOPE_DEADLINE}
    | \byou(?:\s+will|['’]ll)\s+(?:have|get|receive)\s+{SCOPE_PROJECT}\s+{SCOPE_DEADLINE}
    | \byou\s+can\s+expect\s+{SCOPE_PROJECT}\s+to\s+{SCOPE_DELIVERY}\s+{SCOPE_DEADLINE}
    | \b{SCOPE_PROJECT}\s+(?:is|has\s+(?:already\s+)?been)\s+(?:already\s+)?
         (?:(?:set|scheduled|booked|slated|expected)\s+(?:to\s+{SCOPE_DELIVERY}|
         for\s+(?:launch|delivery|completion))|{SCOPE_STATUS})\b
    | \b(?:launch|delivery|completion|go[- ]live)\s+(?:date|deadline|slot)\s+
         (?:is|has\s+been)\s+(?:(?:already\s+)?(?:{SCOPE_STATUS}|set|reserved)\b|
         (?:on\s+)?{SCOPE_DATE})
    | \b(?:delivery|completion|launch|approval|sign[- ]off)\s+(?:is|has\s+(?:already\s+)?been)\s+
         (?:already\s+)?(?:{SCOPE_STATUS}|granted|secured|received)\b
    | \b(?:delivery|completion|launch)\s+is\s+(?:set|scheduled|reserved)\s+for\s+{SCOPE_DATE}
    | \b(?:guaranteed|confirmed)\s+(?:delivery|completion|launch|approval|go[- ]live)\b
    | \b(?:delivery|completion|launch|go[- ]live)\s+(?:by|on|before|within)\s+
         [^.!?;\n]{{1,40}}\s+is\s+(?:guaranteed|confirmed)\b
    | \b{SCOPE_PROJECT}\s+(?:has|got)\s+(?:(?:already|officially)\s+)?
         (?:(?:a\s+)?confirmed\s+(?:launch|delivery|completion)\s+date|
         (?:the\s+)?(?:go[- ]ahead|approval|green\s+light|sign[- ]off))\b
    | \byou(?:\s+are|['’]re)\s+(?:already\s+)?(?:approved|authorized|cleared)\s+to\s+
         (?:proceed|start|begin|launch)\b
    | \b{SCOPE_PROJECT}\s+(?:(?:(?:will|would)\s+)?costs?\s+(?:you\s+)?(?:(?:just|only|about)\s+)?
         (?:{SCOPE_AMOUNT}|nothing\b)|(?:is|will\s+be)\s+
         (?:free\b(?!\s+to\b)|at\s+no\s+(?:charge|cost)\b|complimentary\b|
         (?:priced|quoted|estimated)\s+at\s+{SCOPE_AMOUNT}|(?:(?:just|only)\s+)?{SCOPE_AMOUNT}))
    | \b(?:(?:your|the)\s+(?:price|total|fee|rate)|(?:the\s+)?(?:agreed|fixed|quoted|confirmed)\s+
         (?:price|total|fee|rate))\s+(?:is|will\s+be)\s+{SCOPE_AMOUNT}
    | (?:\b{SCOPE_PROJECT}\s+)?\b(?:is|are|will\s+be|comes?)\s+(?:already\s+)?
         (?:included|covered|bundled|provided)\s+
         (?:at\s+(?:no|zero)\s+(?:(?:extra|additional)\s+)?(?:charge|cost)|(?:for\s+)?free(?:\s+of\s+charge)?|
         (?:in|under|with|by)\s+(?:your|the|this|an?|existing)\s+
         (?:(?:current|existing|signed|base|standard)\s+)?
         (?:contract|agreement|package|plan|scope|quote|subscription))\b
    | \byour\s+(?:contract|agreement|package|plan|quote|subscription)\s+
         (?:already\s+)?(?:includes?|covers?|comes\s+with)\b
    | \b{SCOPE_PROJECT}\s+(?:(?:includes?|comes\s+with)\s+(?:free|complimentary)\s+
         (?:setup|implementation|integration|hosting|support|maintenance)|
         (?:is|will\s+be)\s+part\s+of\s+(?:your|the)\s+(?:agreed\s+)?(?:scope|contract|package|agreement))\b
    | ^[^\S\n]*(?:[-+]\s+)?(?:included\s+at\s+no\s+(?:charge|cost)|
         no\s+(?:extra\s+)?charge\s+for\s+{SCOPE_PROJECT})\b
    | ^[^\S\n]*(?:[-+]\s+)?(?:approved|authorized|signed\s+off)[^\S\n]*[.!]?[^\S\n]*$
    | \b(?:hosting|maintenance|support|{SCOPE_PROJECT})\s+
         (?:(?:is|are|will\s+be)\s+(?:excluded|unavailable)|
         (?:is\s+not|are\s+not|will\s+not\s+be|cannot\s+be|isn['’]t|aren['’]t|won['’]t\s+be)\s+
         (?:included|covered|provided|available))\b
    | ^[^\S\n]*(?:(?:[-+]|\d+[.)])\s+)?
         (?:price|quote|project\s+(?:cost|fee)|(?:delivery|launch|completion)(?:\s+date)?)\s*:\s*
         (?:{SCOPE_AMOUNT}|free\b|no\s+charge\b|(?:on\s+)?{SCOPE_DATE})
    """, re.I | re.X | re.M)
SCOPE_QUALIFIER = re.compile(r'\b(?:if|whether|when|unless|(?:check|confirm|verify)\s+that)\s+\Z', re.I)


def validate_scoping_reply(text):
    # Scoping prose has no authority to speak as or about OES. The server
    # renders all approved capability claims on the separate discovery path.
    plain = re.sub(r'[*_`]', '', text)
    if not plain.strip():
        return ('empty_scoping_reply',)
    if SCOPE_AUTHORITY.search(plain):
        return ('oes_authority',)
    plain = re.sub(r"\b(it|that|this)['’]s\b", r'\1 is', plain, flags=re.I)
    # "Check whether your package includes booking" leaves inclusion open.
    if any(not SCOPE_QUALIFIER.search(plain, max(0, match.start() - 40), match.start())
           for match in SCOPE_COMMITMENT.finditer(plain)):
        return ('unverified_project_commitment',)
    return ()


def scoping_fallback(message, subject):
    if re.search(r'\b(?:book\w*|schedul\w*|reserv\w*)\b', message, re.I):
        return ('A booking form could collect a preferred date and time, then show how confirmation works. '
                'Should visitors choose from available slots or request a time?')
    return (f'A useful first step for the {subject} could be to map out the feature from the visitor’s point of view. '
            'What should visitors be able to do first?')


# The capability statements reflect the published Business Solutions page and
# the approved public services fact. The questions solicit requirements only.
SERVICES = (
    (re.compile(r'\b(?:web\s*sites?|web\s*pages?|web design)\b', re.I),
     'website', 'OES builds interactive websites.',
     'What should visitors be able to do on the website, such as book, request a quote, or browse your services?'),
    (re.compile(r'\b(?:ios|android|mobile)\b|\b(?:app|apps|application|applications)\b', re.I),
     'app', 'OES designs and develops mobile and web applications.',
     'Who would use the app, and what should they be able to do first?'),
    (re.compile(r'\b(?:api|apis|integration|integrations)\b', re.I),
     'integration', 'OES develops APIs and software integrations.',
     'Which systems need to exchange information, and what should happen when they do?'),
    (re.compile(r'\b(?:software|platform|platforms|automation)\b', re.I),
     'software', 'OES develops software and data systems for selected business projects.',
     'What manual task or business workflow would you like the software to improve?'),
)
AI_SERVICE = (
    re.compile(r'\b(?:ai|artificial intelligence|chatbot|assistant)\b', re.I),
    'AI feature', 'OES develops intelligent applications and software integrations.',
    'What repeated task or question would you want an AI feature to handle first?',
)
OVERVIEW = (
    'project', 'OES develops intelligent applications, interactive websites, APIs and software for selected business projects.',
    'What kind of business do you run, and what workflow or customer experience would you like to improve?',
)


def select_service(message):
    if (len(message) > 320 or not SERVICE_REQUEST.match(message) or RESTRICTED.search(message)
            or re.search(r'\bmaint(?:ain\w*|enance)\b', message, re.I)):
        return None
    if not (PROSPECT_CONTEXT.search(message) or GENERIC_SERVICE.search(message) or DESIGN_SERVICE.search(message)):
        return None
    matches = [(subject, capability, question)
               for pattern, subject, capability, question in (AI_SERVICE, *SERVICES)
               if pattern.search(message)]
    if len(matches) > 1:
        return ('project', ' '.join(capability for _, capability, _ in matches),
                'Which part of the project should we scope first?')
    return matches[0] if matches else OVERVIEW


def spanish_service(message):
    match = SPANISH_SERVICE.match(message) if len(message) <= 320 and not SPANISH_RESTRICTED.search(message) else None
    if not match:
        return None
    service = match['service'].casefold()
    if 'web' in service:
        return 'website', 'OES desarrolla sitios web interactivos. ¿Qué deben poder hacer los visitantes?'
    if service.startswith(('api', 'integrac')):
        return 'integration', 'OES desarrolla APIs e integraciones de software. ¿Qué sistemas necesitas conectar?'
    return 'app', 'OES diseña y desarrolla aplicaciones móviles y web. ¿Quién usaría la aplicación y para qué?'


def preceding_inquiry(history):
    return next((turn for turn in reversed(history) if turn['role'] == 'user'), None)


def commercial_reply(message, history, *, include_overview=True):
    selected = select_service(message)
    if selected:
        return ' '.join(selected[1:]) if include_overview or selected is not OVERVIEW else None
    if len(message) > 240 or not DISSATISFACTION.search(message) or RESTRICTED.search(message):
        return None
    prior = preceding_inquiry(history)
    prior_service = select_service(prior['content']) if prior else None
    if prior_service:
        subject, capability, _ = prior_service
        return f'I missed the point. {capability} What is the first thing the {subject} needs to get right?'
    return 'I missed the point. What were you hoping to get done?'
