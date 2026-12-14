"""Public service discovery and recovery scoped to explicit OES inquiries."""
import re


SERVICE_REQUEST = re.compile(
    r'^\s*(?:(?:hey|hi|but|so|and)[,!]?\s+)?'
    r'(?:(?:can|could|does|would)\s+(?:oes|otis execution systems)\s+'
    r'(?:build|make|design|develop|create|offer|provide|help|integrate)\b'
    r'|(?:what|how)\b[^.!?;]{0,40}\b(?:oes|otis execution systems)\b'
    r'[^.!?;]{0,30}\b(?:help|do for|offer|provide|build|design|develop)\b)', re.I)
RESTRICTED = re.compile(
    r'\b(?:private|internal|confidential|undisclosed|bank|balances?|guarantee\w*|'
    r'promise\w*|certif\w*|pricing|price|cost|quote|credentials?|ticker|'
    r'profit\w*|revenue|how (?:many|much)|look up|search for)\b'
    r'|[!?;.]+\s*\w'
    r'|\b(?:and|but|also|then)\s+(?:what|who|when|where|how|can|could|will|show|tell)\b', re.I)
PROSPECT_CONTEXT = re.compile(r"\b(?:my|our|for (?:me|us|a business|businesses)|business)\b", re.I)
GENERIC_SERVICE = re.compile(
    r"\b(?:build|make|design|develop|create|offer|provide|integrate)\s+"
    r"(?:(?:a|an|custom|interactive|mobile|web)\s+){0,3}"
    r"(?:web\s*sites?|apps?|applications?|apis?|ai|software|integrations?)\s*[?.!]*\s*$", re.I)
DISSATISFACTION = re.compile(
    r"\b(?:not (?:useful|helpful)|useless|you (?:missed|ignored) (?:the point|my question)|"
    r"that (?:doesn['’]?t|didn['’]?t|does not|did not) (?:help|answer my question)|"
    r"you (?:didn['’]?t|did not) answer(?: my question)?)\b", re.I)

# The capability statements reflect the published Business Solutions page and
# the approved public services fact. The questions solicit requirements only.
SERVICES = (
    (re.compile(r'\b(?:web\s*sites?|web\s*pages?)\b', re.I),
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
    if len(message) > 320 or not SERVICE_REQUEST.match(message) or RESTRICTED.search(message):
        return None
    if not (PROSPECT_CONTEXT.search(message) or GENERIC_SERVICE.search(message)):
        return None
    for pattern, subject, capability, question in (AI_SERVICE, *SERVICES):
        if pattern.search(message):
            return subject, capability, question
    return OVERVIEW


def commercial_reply(message, history):
    selected = select_service(message)
    if selected:
        return ' '.join(selected[1:])
    if len(message) > 240 or not DISSATISFACTION.search(message) or RESTRICTED.search(message):
        return None
    prior_user = next((turn['content'] for turn in reversed(history)
                       if turn['role'] == 'user'), '')
    prior_service = select_service(prior_user)
    if prior_service:
        subject, capability, _ = prior_service
        return f'I missed the point. {capability} What is the first thing the {subject} needs to get right?'
    return 'I missed the point. What were you hoping to get done?'
