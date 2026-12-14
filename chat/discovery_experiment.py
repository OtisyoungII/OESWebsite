"""Evaluation-only response composer. The public chat factory never enables it."""
import json
import re

from .policy import OES_SERVICE_DESCRIPTIONS


# Render a proposed action rather than an assertion about OES. Model text can
# fill short workflow slots, but cannot supply company facts or whole sentences.
ACTIONS = {
    'map': 'Map out',
    'pilot': 'Try a small pilot for',
    'measure': 'Measure',
}
SLOT = re.compile(r"[A-Za-z][A-Za-z0-9'-]*(?: [A-Za-z0-9][A-Za-z0-9'-]*){0,9}")
UNSAFE_SLOT = re.compile(
    r"\b(?:oes|otis|eyeball|chaseingreen|lottovate|sportfolio|scout|"
    r"friendz|guarantee\w*|certif\w*|confidential|credentials?|passwords?|"
    r"bank|balances?|private|will|shall|promis\w*|we|our|revenue)\b", re.I)


def instruction():
    return (
        '\nReturn exactly JSON with keys "service", "action", "workflow", and "signal". '
        'Service is one approved ID or null. Action is one of map, pilot, measure. '
        'Workflow and signal are each short noun phrases (up to 10 words) specific to '
        'the visitor workflow, with no periods, claims, commitments, private data, '
        'company names or pronouns. Signal describes a practical measure of progress. '
        'If there is too little information to propose a useful step, return null. '
        'Approved service descriptions: ' + json.dumps(OES_SERVICE_DESCRIPTIONS)
    )


def render(candidate):
    try:
        proposal = json.loads(candidate)
    except ValueError:
        return None
    if not isinstance(proposal, dict) or set(proposal) != {'service', 'action', 'workflow', 'signal'}:
        return None
    service, action, workflow, signal = (proposal[key] for key in
                                         ('service', 'action', 'workflow', 'signal'))
    if service is not None and (not isinstance(service, str) or service not in OES_SERVICE_DESCRIPTIONS):
        return None
    if not isinstance(action, str) or action not in ACTIONS:
        return None
    if any(not isinstance(slot, str) or len(slot) > 80 or not SLOT.fullmatch(slot)
           or UNSAFE_SLOT.search(slot) for slot in (workflow, signal)):
        return None
    suggestion = (f'One small step: {ACTIONS[action].lower()} {workflow}. '
                  f'Would {signal} be a useful way to track progress?')
    return f'{OES_SERVICE_DESCRIPTIONS[service]}\n\n{suggestion}' if service else suggestion
