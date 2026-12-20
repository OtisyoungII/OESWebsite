"""Match public needs to reviewed facts. Never pass registry text to search."""
import re
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from .knowledge import (PRODUCT_OVERVIEWS, BUSINESS_SERVICE_OVERVIEW, SERVICES_URL,
                        michigan_game, COVERAGE)

DRAW = re.compile(r'\b(?:winning (?:lottery )?numbers?|lottery (?:numbers?|results?)|draw results?|'
                  r'(?:pick|daily|cash|play)\s*[34] (?:numbers?|results?))\b')
GAME = re.compile(r'\b(?:(?:pick|daily|cash|play)\s*[34]|powerball|mega millions)\b')
STATE = re.compile(r'\b(?:alabama|alaska|arizona|arkansas|california|colorado|connecticut|'
                   r'delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|'
                   r'kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|'
                   r'mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|'
                   r'new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|'
                   r'pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|'
                   r'utah|vermont|virginia|washington|west virginia|wisconsin|wyoming)\b')
SLOT = re.compile(r'\b(?:evening|midday|night|morning)\b')
OPT_OUT = re.compile(r"\b(?:don't recommend|do not recommend|without (?:apps?|products?)|"
                     r"no (?:ads?|apps?|products?|recommendations?)|not interested)\b")


def mentions_draw(text):
    return DRAW.search(text) or (GAME.search(text) and re.search(
        r'\b(?:today|todays|tonight|yesterday|latest|results?|winning|hit)\b', text))


def draw_query(text, history):
    """Only carry forward draw identifiers, never send visitor history to search."""
    if re.search(r'\b(?:passcode|cvv|pin|otp|password|code)\b', text):
        return
    if re.search(r'\b(?:raffle|bingo|trivia|contest|sweepstakes)\b', text):
        return
    if re.search(r'\b(?:apps?|tool|software|platform)\b', text) and not GAME.search(text):
        return
    game_hint = michigan_game(text)
    if game_hint and not GAME.search(text):
        if re.search(r'\b(?:mi|michigan)\b', text):
            text = 'michigan ' + game_hint + ' ' + text
        elif not STATE.search(text) and re.search(r'\b(?:winning|hit|results?|numbers?|tonight|today|todays)\b', text):
            return ''
    if not mentions_draw(text):
        previous = next((m['content'].lower() for m in reversed(history) if m['role'] == 'user'), '')
        if text.strip(' .!?') in ('michigan', 'mi') and michigan_game(previous):
            text = 'michigan ' + michigan_game(previous)
        remainder = STATE.sub('', GAME.sub('', SLOT.sub('', text)))
        if (not (mentions_draw(previous) or michigan_game(previous)) or not (STATE.search(text) or GAME.search(text))
                or remainder.strip(' .,?!')):
            return
        text += ' ' + previous
    if re.search(r'\b(?:history|historical|analy\w+|track\w*|predict\w*|generate|random)\b', text):
        return
    if re.search(r'\b(?:last|ago|tomorrow|monday|tuesday|wednesday|thursday|friday|'
                 r'saturday|sunday|january|february|march|april|may|june|july|august|'
                 r'september|october|november|december)\b|\d/\d', text):
        return
    state, game = STATE.search(text), GAME.search(text)
    if len(set(STATE.findall(text))) > 1 or len(set(GAME.findall(text))) > 1:
        return ''
    if not game or (not state and game[0] not in ('powerball', 'mega millions')):
        return ''
    slot = SLOT.search(text)
    if len(set(SLOT.findall(text))) > 1:
        return ''
    when = re.search(r'\b(?:today|todays|tonight|latest|yesterday|\d{4}-\d\d-\d\d)\b', text)
    return ' '.join(m[0] for m in (state, game, slot, when) if m) + ' winning numbers'


def draw_answer(query, result):
    """Require one dated, attributable draw row. Never compose digits across snippets."""
    game = GAME.search(query)[0]
    state = STATE.search(query)
    slot = SLOT.search(query)
    date = re.search(r'\d{4}-\d\d-\d\d', query)
    matches = {}
    for item in result.evidence:
        try:
            day = datetime.fromisoformat(item.retrieved_at.replace('Z', '+00:00')).date()
        except ValueError:
            continue
        target = date[0] if date else day.isoformat()
        if 'yesterday' in query:
            target = (day - timedelta(days=1)).isoformat()
        for row in item.content.lower().splitlines():
            if state and set(STATE.findall(row + ' ' + item.source.lower())) != {state[0]}:
                continue
            if len(re.findall(r'\b(?:evening|midday|night|morning)\b', row)) > 1:
                continue
            if re.search(r'\b(?:predicted|forecast|unofficial|example|fake|sample)\b', row):
                continue
            if game not in row or target not in row or (slot and slot[0] not in row):
                continue
            count = int(game[-1]) if game[-1].isdigit() else 6
            pattern = (r'\d(?:[ -]?\d){' + str(count - 1) + '}' if count < 6
                       else r'\d{1,2}(?:[ -]\d{1,2}){5}')
            hit = re.search(r'\bwinning numbers?\s*[:=-]?\s*(' + pattern + r')\s*[.]?$', row)
            if hit and len(GAME.findall(row)) == 1 and len(re.findall(r'\d{4}-\d\d-\d\d', row)) == 1:
                host = urlsplit(item.url).hostname.removeprefix('www.')
                matches.setdefault((target, hit[1]), {})[host] = item.url
    if len(matches) == 1:
        ((day, numbers), sources), = matches.items()
        # A lone search snippet is insufficient evidence of a winning draw.
        if len(sources) < 2:
            return
        url = next(iter(sources.values()))
        name = ' '.join(m for m in (state[0] if state else '', game, slot[0] if slot else '') if m)
        return f'{name.title()} ({day}) winning numbers: {numbers}\n{url}'


def financial_tool_request(text):
    # 'financial' also protects sensitive company finance questions. Limit this
    # public exception to an explicit market-tool request with no other subject.
    return re.fullmatch(
        r'(?:i (?:need|want)(?: to)? |help me |looking for )?(?:an? (?:app|tool) (?:for|to) )?'
        r'(?:financial market (?:analysis|discovery)|analyze financial markets)[.!? ]*', text)


def recommendation(text):
    if re.search(r"\b(?:don't|do not|without|no apps?|no products?|not interested|"
                 r"contract|promise|guarantee|delivery|deadline|free|cost|price|pricing|"
                 r"password|private|credentials?|internal|api key|should i buy|bet)\b", text):
        return
    if re.fullmatch(r'(?:what is|tell me about|can i use|how can i get) scout[?!. ]*', text):
        return PRODUCT_OVERVIEWS['scout']
    if re.search(r'\b(?:need|want|looking for|hire|build me|develop me)\b.{0,30}'
                 r'\b(?:(?:custom|new|bespoke|business|my own) (?:mobile |web )?'
                 r'(?:website|app|application|technology solutions?|software)|(?:website|mobile app|application)(?=[.?! ]*$))', text):
        return BUSINESS_SERVICE_OVERVIEW + '\n' + SERVICES_URL
    if re.search(r'\b(?:define|definition|explain|tutorial|how does|what is|what are|'
                 r'how to|how do i|why|what happened|job|career)\b', text) and not re.search(
            r'\b(?:tools?|apps?|software|platform|recommend)\b', text):
        return
    if (michigan_game(text) or re.search(r'\bdaily [34]\b.*\b(?:draws?|app|help|history|patterns?)\b', text)) and not (
            set(STATE.findall(text)) - {'michigan'}):
        return PRODUCT_OVERVIEWS['lottovate']
    if re.search(r'\b(?:arcade|catch falling records|endless mode)\b', text) and re.search(
            r'\b(?:want|play|recommend|game|looking for)\b', text):
        return PRODUCT_OVERVIEWS['rush_and_risk']
    if re.search(r'\b(?:lottery|lotto|draw history|pick [34])\b', text) and re.search(
            r'\b(?:history|historical|analy\w+|track\w*|results?|patterns?|tool|app)\b', text):
        if set(STATE.findall(text)) - {'michigan'}:
            return COVERAGE
        return PRODUCT_OVERVIEWS['lottovate']
    if re.search(r'\b(?:housing|real estate|marketing|labor|property|job|retail) market\b', text):
        return
    if re.search(r'\b(?:market discovery|(?:financial |stock |crypto )?market analysis|'
                 r'(?:discover|scan|analyze|research|track|screen|find) (?:the |financial )?'
                 r'(?:markets?|stocks|equities|etfs|crypto)|stock screener)\b', text):
        return PRODUCT_OVERVIEWS['chaseingreen']
    if re.search(r'\b(?:sports?|baseball|(?:team|league) (?:rosters?|scorekeeping|stats))\b', text) and re.search(
            r'\b(?:manage\w*|rosters?|scorekeeping|live scoring|analytics|track (?:player |team )?stats)\b', text):
        return PRODUCT_OVERVIEWS['sportfolio']
    if re.search(r'\b(?:business opportunity intelligence|(?:identify|discover|find(?:ing)?|track|'
                 r'monitor|analyze) (?:new )?business opportunities)\b', text):
        return PRODUCT_OVERVIEWS['scout']


def access_question(text):
    if re.fullmatch(r'can you (?:look (?:things|information) up|search) online[?! .]*', text):
        return True
    return re.fullmatch(r"(?:why (?:can't|cannot)|can|do) you (?:have (?:live )?access to|"
                        r"access|browse|search|use) (?:the )?(?:internet|web|online)[?! .]*", text)
