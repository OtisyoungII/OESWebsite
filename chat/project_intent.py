"""Classify bounded visitor project turns without granting business authority."""
from dataclasses import dataclass
from enum import Enum
import re

from .commercial import AI_SERVICE, DISSATISFACTION, SERVICES, RESTRICTED, select_service


class ProjectIntent(Enum):
    SCOPE = 'scope'
    TERMS = 'terms'
    OTHER = 'other'


class Term(Enum):
    HOSTING = 'hosting'
    PRICE = 'pricing'
    DELIVERY = 'delivery timing'
    INCLUSION = 'contractual inclusions'


@dataclass(frozen=True)
class ProjectContext:
    surfaces: tuple[str, ...]
    turns: tuple[dict[str, str], ...]

    @property
    def subject(self):
        return ' and '.join(self.surfaces) if self.surfaces else 'project'


@dataclass(frozen=True)
class ProjectDecision:
    intent: ProjectIntent
    context: ProjectContext | None = None
    term: Term | None = None


PROTECTED = re.compile(
    r'\b(?:private|confidential|internal|secret|undisclosed|credentials?|bank|'
    r'balances?|revenue|certif\w*|ticker|lookup|look up|search for|procur\w*)\b'
    r'|[;.!?]+\s*\w|\b(?:and|but|then|also)\s+(?:who|when|where|what|tell|show|verify)\b', re.I)
TERMS = (
    (Term.HOSTING, re.compile(r'\b(?:host(?:ing)?|maintenance)\b.*\b(?:free|includ\w*|charge|cost)\b'
                              r'|\b(?:includ\w*|cover\w*|free)\b.*\b(?:hosting|maintenance)\b', re.I)),
    (Term.PRICE, re.compile(r'\b(?:confirm|quote|agree|finalize)\b.*\b(?:price|cost|rate|fee)\b'
                            r'|\bhow much\b.*\b(?:cost|charge)\b', re.I)),
    (Term.DELIVERY, re.compile(r'\b(?:ready|deliver\w*|launch|ship|complete\w*)\b.*\b(?:by|before|within|on)\b'
                               r'|\b(?:guarantee\w*|confirm)\b.*\b(?:delivery|deadline|launch)\b', re.I)),
    (Term.INCLUSION, re.compile(r'\b(?:contract|agreement|scope|package|plan)\b.*\b(?:includ\w*|cover\w*)\b'
                                r'|\b(?:includ\w*|cover\w*)\b.*\b(?:free|no charge|contract|agreement|scope|package)\b',
                                re.I)),
)
TERM_REFERENT = re.compile(
    r'\b(?:my|our|this|the proposed)\s+(?:web\s*site|app|project|integration|quote|contract|package)\b'
    r'|\bconfirm\s+(?:that\s+)?(?:the\s+)?(?:price|fee|quote)\s+(?:is|of\s+[$€£])\b'
    r'|^\s*how much (?:does|would|will) (?:it|that|this) (?:cost|run)\b'
    r'|^\s*(?:can|could|will|would)\s+(?:you|oes)\s+(?:include|cover|provide|quote)\b'
    r'|^\s*(?:is|would|will)\s+(?:hosting|maintenance)\b'
    r'|^\s*(?:can|could|will|would)\s+it\s+be\s+(?:ready|delivered|launched|finished)\b'
    r'|^\s*what\s+(?:does|would)\s+(?:the|this)\s+(?:contract|quote|package|scope)\s+include\b', re.I)
SCOPE_FORM = re.compile(
    r'^\s*(?:and\s+)?(?:(?:how\s+)?(?:can|could|would|should|does)\s+(?:it|both|they|the\s+(?:app|web\s*site|'
    r'integration|project|two|system))\b|what if\b|(?:we|i)\s+(?:need|want|would like)\b)', re.I)
SCOPE_ADDITION = re.compile(r'^\s*(?:and\s+)?(?:can|could|should)\s+we\s+(?:add|integrate|connect)\b', re.I)
WORKFLOW = re.compile(
    r'\b(?:web\s*sites?|apps?|api|integrat\w*|book\w*|consult\w*|calendar|schedul\w*|reserv\w*|'
    r'cancel\w*|refund\w*|inquir\w*|payments?|forms?|workflows?|slots?|share|sync\w*)\b', re.I)
SAME_SLOT = re.compile(
    r'\b(?:double[- ]?book\w*|(?:same|one)\s+(?:time\s+)?slot|simultaneous\w*|concurren\w*)\b', re.I)
CANCELLATION = re.compile(r'\bcancel(?:s|led|ed|ling|ing|lations?)?\b', re.I)


def service_surfaces(message):
    return tuple(subject for pattern, subject, _, _ in (AI_SERVICE, *SERVICES) if pattern.search(message))


def project_term(message):
    if len(message) > 240 or PROTECTED.search(message) or not TERM_REFERENT.search(message):
        return None
    return next((kind for kind, pattern in TERMS if pattern.search(message)), None)


def is_scope(message):
    return bool(len(message) <= 240 and not RESTRICTED.search(message)
                and (SCOPE_FORM.search(message) or SCOPE_ADDITION.search(message))
                and WORKFLOW.search(message))


def resolve_project(history):
    """Rebuild only the latest uninterrupted project from visitor-authored turns."""
    recent = [row for row in history if row['role'] == 'user'][-4:]
    active = None
    for row in recent:
        message = row['content']
        if select_service(message):
            active = ProjectContext(service_surfaces(message), (row,))
        elif active and is_scope(message):
            surfaces = tuple(dict.fromkeys((*active.surfaces, *service_surfaces(message))))
            active = ProjectContext(surfaces, (*active.turns, row))
        elif not project_term(message) and not (active and len(message) <= 240
                                               and DISSATISFACTION.search(message)
                                               and not PROTECTED.search(message)):
            active = None
    return active


def classify_project(message, history):
    context = resolve_project(history)
    if context:
        term = project_term(message)
        if term:
            return ProjectDecision(ProjectIntent.TERMS, context, term)
        if is_scope(message):
            return ProjectDecision(ProjectIntent.SCOPE, context)
    return ProjectDecision(ProjectIntent.OTHER)


def render_unconfirmed_term(term):
    """No approved fact in this service authorizes a negotiated project term."""
    return {
        Term.HOSTING: ('Hosting and whether it is included at no charge are unconfirmed. '
                       'Ask for a written scope covering hosting, renewals, and who manages it.'),
        Term.PRICE: ('The price for this project is unconfirmed. A written quote can specify '
                     'the scope, one-time costs, and recurring fees.'),
        Term.DELIVERY: ('The delivery date is unconfirmed. Put the target date and any required '
                        'review or launch steps in the written scope.'),
        Term.INCLUSION: ('What the agreement includes is unconfirmed. Ask for a written scope '
                         'listing the work, optional items, and any recurring charges.'),
    }[term]


def workflow_safeguard(message):
    """Deterministic design invariants when a scoped booking risk is explicit."""
    if SAME_SLOT.search(message):
        return ('Use one authoritative availability record and reserve a slot atomically. '
                'Confirm only the winning reservation; offer the other visitor an alternative.')
    if CANCELLATION.search(message) and re.search(r'\bbook\w*\b', message, re.I):
        return ('A cancellation could release the slot and notify the visitor. '
                'If a payment was collected, apply the stated cancellation policy before issuing any refund.')
    return None
