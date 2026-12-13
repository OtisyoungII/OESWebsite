"""In-memory test model for a future consented collector. No application imports it."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import secrets

TOPICS = frozenset({'software_development', 'enterprise_ai', 'eyeball_licensing',
                    'government_procurement', 'investment_partnership', 'product_inquiry',
                    'general_conversation', 'technical_support'})
NETWORKS = frozenset({'corporate', 'university', 'government', 'residential', 'hosting', 'unknown'})
SESSION_SECONDS = 30 * 60
VISITOR_SECONDS = 90 * 86400
LEAD_SECONDS = 90 * 86400


@dataclass(frozen=True)
class Network:
    country: str
    asn: int
    organization: str
    category: str
    confidence: str
    source: str

    def __post_init__(self):
        if (not re.fullmatch(r'[A-Z]{2}', self.country) or type(self.asn) is not int
                or not 1 <= self.asn <= 4294967295 or self.category not in NETWORKS
                or self.confidence not in {'low', 'medium', 'unknown'}
                or not 1 <= len(self.organization) <= 100 or not 1 <= len(self.source) <= 60
                or any(ord(c) < 32 for c in self.organization + self.source)):
            raise ValueError('Invalid coarse network metadata')

    @property
    def notice(self):
        return 'Inferred network attribution only. Visitor identity and employment are unverified.'


class VisitorPrototype:
    def __init__(self, clock, *, enabled=False, campaigns=(), referrals=()):
        self.clock, self.enabled = clock, enabled
        self.campaigns, self.referrals = frozenset(campaigns), frozenset(referrals)
        self.visitors = {}
        self.leads = {}

    def purge(self):
        now = int(self.clock())
        self.visitors = {k: v for k, v in self.visitors.items()
                         if now - v['last_seen'] < VISITOR_SECONDS}
        self.leads = {k: v for k, v in self.leads.items()
                      if now - v['created'] < LEAD_SECONDS}

    def visit(self, token=None, *, consent=False, campaign=None, referral=None,
              network=None, authenticated_test=False, automation_signal=False):
        self.purge()
        if not self.enabled or consent is not True:
            self.withdraw_analytics(token)
            return None
        if network is not None and not isinstance(network, Network):
            raise ValueError('Only preclassified network metadata is accepted')
        now = int(self.clock())
        if token not in self.visitors:
            token = secrets.token_urlsafe(24)
            self.visitors[token] = {'first_seen': now, 'last_seen': now, 'sessions': 0}
        record = self.visitors[token]
        if not record['sessions'] or now - record['last_seen'] >= SESSION_SECONDS:
            record.update(session=secrets.token_urlsafe(24), sessions=record['sessions'] + 1,
                          campaign=campaign if campaign in self.campaigns else None,
                          referral=referral if referral in self.referrals else None,
                          network=network, traffic=('internal_test' if authenticated_test is True
                               else 'suspected_automation' if automation_signal is True else 'unknown'))
        record['last_seen'] = now
        return token, dict(record, returning=record['sessions'] > 1)

    def withdraw_analytics(self, token):
        self.visitors.pop(token, None)

    def submit_lead(self, *, contact_permission=False, name, company, email, topic):
        self.purge()
        if not self.enabled or contact_permission is not True:
            return None
        values = [value.strip() for value in (name, company, email)]
        if (any(not 1 <= len(v) <= 200 or any(ord(c) < 32 for c in v) for v in values)
                or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', values[2])
                or topic not in TOPICS):
            raise ValueError('Invalid lead information')
        for identifier, record in self.leads.items():
            if record['email'].casefold() == values[2].casefold() and record['topic'] == topic:
                return identifier
        identifier = secrets.token_urlsafe(24)
        self.leads[identifier] = dict(zip(('name', 'company', 'email'), values),
                                     topic=topic, created=int(self.clock()), consent_version='prototype-1')
        return identifier

    def withdraw_lead(self, identifier):
        self.leads.pop(identifier, None)


def interest_topic(*, declared=None, route=None):
    """Use approved structured signals only. No model, prompt or transcript."""
    if declared in TOPICS:
        return declared, 'declared'
    if route == 'oes_question':
        return 'product_inquiry', 'inferred'
    if route in {'conversation', 'teasing', 'character_banter', 'character_followup'}:
        return 'general_conversation', 'inferred'
    return 'unknown', 'unclassified'
