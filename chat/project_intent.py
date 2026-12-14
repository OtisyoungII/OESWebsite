"""Classify bounded visitor project turns without granting business authority."""
from dataclasses import dataclass
from enum import Enum
import re

from .commercial import (AI_SERVICE, DISSATISFACTION, SERVICES, RESTRICTED,
                         SPANISH_RESTRICTED, select_service, spanish_service)


class ProjectIntent(Enum):
    SCOPE = 'scope'
    TERMS = 'terms'
    OTHER = 'other'


class Term(Enum):
    HOSTING = 'hosting'
    MAINTENANCE = 'maintenance'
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
    (Term.MAINTENANCE, re.compile(r'\bmaint(?:ain\w*|enance)\b', re.I)),
    (Term.HOSTING, re.compile(r'\bhost(?:ing)?\b.*\b(?:free|includ\w*|charge|cost)\b'
                              r'|\b(?:includ\w*|cover\w*|free)\b.*\bhosting\b', re.I)),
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
    r'|^\s*(?:(?:can|could|does|would|will)\s+(?:oes|otis execution systems)\s+'
    r'(?:maintain|offer|provide|handle|include)\b|(?:and\s+)?(?:what about\s+)?maintenance\s*[?!]?\s*$)'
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
SPANISH_SCOPE = re.compile(
    r'^\s*¿?\s*(?:podría\w*|puede\w*|y si|necesitamos|queremos)\b[^.!?;]{0,160}'
    r'\b(?:reserv\w*|pagos?|formularios?|calendarios?|consultas?|integr\w*)\b', re.I)
SPANISH_TERMS = (
    (Term.MAINTENANCE, r'mantenimiento|mantener'),
    (Term.HOSTING, r'alojamiento|hosting'),
    (Term.PRICE, r'cuánto (?:cuesta|costaría)(?=\s*[?]?\s*$)|'
                 r'(?:precio|presupuesto)\s+(?:de (?:mi|nuestro|este) proyecto|del proyecto|es)'),
    (Term.DELIVERY, r'fecha de entrega|(?:list[oa]|entreg\w*) para el \w+|plazo de entrega'),
    (Term.INCLUSION, r'contrato|incluid[oa]'),
)
SPANISH_SENSITIVE = re.compile(
    r'\b(?:confidencial\w*|privad\w*|intern\w*|banc\w*|ingresos|credenciales|ticker)\b'
    r'|[;.!?]\s*\w|\by\s+(?:qué|quién|dónde|cómo)\b', re.I)


def service_surfaces(message):
    return tuple(subject for pattern, subject, _, _ in (AI_SERVICE, *SERVICES) if pattern.search(message))


def project_term(message, locale='en'):
    if locale == 'es':
        if (len(message) > 240 or SPANISH_SENSITIVE.search(message)
                or not re.match(r'^\s*¿?\s*(?:y\b|oes\b|cu[aá]nto\b|'
                                r'(?:se |est[aá] )?incluye?\w*\b|'
                                r'(?:se |lo )?podr[ií]a\w*\b|puede\w*\b|'
                                r'el\b|la\b)', message, re.I)):
            return None
        return next((term for term, pattern in SPANISH_TERMS
                     if re.search(rf'\b(?:{pattern})\b', message, re.I)), None)
    if len(message) > 240 or PROTECTED.search(message) or not TERM_REFERENT.search(message):
        return None
    return next((kind for kind, pattern in TERMS if pattern.search(message)), None)


def is_scope(message, locale='en'):
    if locale == 'es':
        return bool(len(message) <= 240 and SPANISH_SCOPE.search(message) and not SPANISH_RESTRICTED.search(message))
    return bool(len(message) <= 240 and not RESTRICTED.search(message)
                and (SCOPE_FORM.search(message) or SCOPE_ADDITION.search(message))
                and WORKFLOW.search(message))


def resolve_project(history, locale='en'):
    """Rebuild only the latest uninterrupted project from visitor-authored turns."""
    recent = [row for row in history if row['role'] == 'user'][-5:]
    active = None
    for row in recent:
        message = row['content']
        spanish = spanish_service(message) if locale == 'es' else None
        if spanish or (locale == 'en' and select_service(message)):
            active = ProjectContext((spanish[0],) if spanish else service_surfaces(message), (row,))
        elif active and is_scope(message, locale):
            surfaces = tuple(dict.fromkeys((*active.surfaces, *service_surfaces(message))))
            active = ProjectContext(surfaces, (*active.turns, row))
        elif not project_term(message, locale) and not (active and len(message) <= 240
                                               and DISSATISFACTION.search(message)
                                               and not PROTECTED.search(message)):
            active = None
    return active


def classify_project(message, history, locale='en'):
    context = resolve_project(history, locale)
    term = project_term(message, locale)
    if term and (context or (term == Term.MAINTENANCE and re.search(
            r'\b(?:oes|otis execution systems|my|our|mi|nuestr[oa])\b', message, re.I))):
        return ProjectDecision(ProjectIntent.TERMS, context, term)
    if context:
        if is_scope(message, locale):
            return ProjectDecision(ProjectIntent.SCOPE, context)
    return ProjectDecision(ProjectIntent.OTHER)


def render_unconfirmed_term(term, locale='en'):
    """No approved fact in this service authorizes a negotiated project term."""
    if locale == 'es':
        return {
            Term.MAINTENANCE: 'El mantenimiento no está confirmado. Conviene acordar por escrito las actualizaciones, la asistencia y los cargos.',
            Term.HOSTING: 'El alojamiento y su costo no están confirmados. Pide que la propuesta especifique quién lo administra y cuánto cuestan las renovaciones.',
            Term.PRICE: 'El precio del proyecto no está confirmado. Una cotización por escrito puede detallar el alcance y los cargos.',
            Term.DELIVERY: 'La fecha de entrega no está confirmada. Incluye la fecha objetivo en la propuesta.',
            Term.INCLUSION: 'El alcance del contrato no está confirmado. Pide una lista de las tareas incluidas y los cargos recurrentes.',
        }[term]
    return {
        Term.MAINTENANCE: ('Maintenance for this project is unconfirmed. A support scope can specify '
                           'updates, backups, response expectations, and recurring fees.'),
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
