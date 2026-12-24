"""Founder-approved public referrals. Add entries here, not in templates.

Only publish public codes, URLs and handles authorized by the founder.
Never repurpose a tracking parameter as a referral code or publish credentials.
Slugs are stable public URLs and analytics identifiers.
"""
from dataclasses import dataclass
from urllib.parse import urlsplit
import re


SITE_ORIGIN = 'https://otisexecutionsystems.com'
HUB_URL = SITE_ORIGIN + '/affiliates'
AFFILIATE_DISCLOSURE = (
    'OES may earn compensation if you use this referral link or code.'
)
TRADING_NOTICE = (
    'Trading involves risk. Review the provider’s eligibility, fees, risks and terms. '
    'OES does not promise trading results, discounts or rewards.'
)
CATEGORIES = (
    ('trading', 'Trading platforms'),
    ('technology', 'Software and technology'),
)


@dataclass(frozen=True)
class Affiliate:
    slug: str
    name: str
    category: str
    description: str
    referral_code: str | None = None
    referral_url: str | None = None
    public_username: str | None = None
    aliases: tuple[str, ...] = ()

    def __post_init__(self):
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', self.slug) or len(self.slug) > 64:
            raise ValueError('Invalid affiliate slug')
        if self.category not in dict(CATEGORIES):
            raise ValueError('Invalid affiliate category')
        if not any((self.referral_code, self.referral_url, self.public_username)):
            raise ValueError('No approved public referral information')
        if self.referral_url is not None:
            parsed = urlsplit(self.referral_url)
            if (parsed.scheme != 'https' or not parsed.hostname or parsed.username
                    or parsed.password or any(c.isspace() for c in self.referral_url)):
                raise ValueError('Affiliate URL must be a public HTTPS destination')

    @property
    def share_url(self):
        return f'{HUB_URL}/{self.slug}'

    @property
    def disclosure(self):
        return AFFILIATE_DISCLOSURE if self.referral_code or self.referral_url else None


# AquaPerps: founder supplied the code and exact URL on December 24, 2026.
# AquaFunded: migrate the existing owner-approved website affiliate channel
# from app.py unchanged; it is not an AquaPerps code or an approved username.
AFFILIATES = (
    Affiliate(
        slug='aquaperps', name='AquaPerps', category='trading',
        description='AquaPerps referral information provided by the OES founder.',
        referral_code='oessystems01',
        referral_url='https://app.aquaperps.com/u/oessystems01',
        aliases=('aqua perps', 'aqua-perps'),
    ),
    Affiliate(
        slug='aquafunded', name='AquaFunded', category='trading',
        description='The existing OES website referral link for AquaFunded’s simulated-account programs.',
        referral_url='https://www.aquafunded.com/?afmc=121w',
        aliases=('aqua funded', 'aqua-funded'),
    ),
)
AFFILIATE_BY_SLUG = {entry.slug: entry for entry in AFFILIATES}
if len(AFFILIATE_BY_SLUG) != len(AFFILIATES):
    raise ValueError('Duplicate affiliate slug')
# Includes only entries with a referral destination, not usernames-only entries.
AFFILIATE_LINK_TARGETS = frozenset(entry.slug for entry in AFFILIATES if entry.referral_url)


def affiliate_groups(entries=AFFILIATES):
    return [(label, tuple(entry for entry in entries if entry.category == category))
            for category, label in CATEGORIES
            if any(entry.category == category for entry in entries)]


def public_affiliate_fact(entry):
    """One source for page data and Eyeball's approved factual answers."""
    parts = [f'{entry.name} — {entry.description}']
    if entry.referral_code:
        parts.append(f'Referral code: {entry.referral_code}.')
    else:
        parts.append('No separate referral code is published.')
    if entry.referral_url:
        parts.append(f'Referral link: {entry.referral_url}')
    if entry.public_username:
        parts.append(f'Approved public trading username: {entry.public_username}.')
    else:
        parts.append('No separate public trading username is listed.')
    parts.append(f'Share: {entry.share_url}')
    if entry.disclosure:
        parts.append(entry.disclosure)
    if entry.category == 'trading':
        parts.append('No discount or trading benefit is confirmed by OES.')
    return '\n'.join(parts)


def affiliate_directory_fact():
    names = ', '.join(entry.name for entry in AFFILIATES)
    codes = '; '.join(f'{entry.name}: {entry.referral_code}' for entry in AFFILIATES
                      if entry.referral_code)
    return (f'Find founder-approved affiliate links, codes and public trading usernames at {HUB_URL}. '
            f'Listed programs: {names}. '
            + (f'Published referral codes: {codes}. ' if codes else '')
            + 'Only the information shown is approved. ' + AFFILIATE_DISCLOSURE)


def matching_affiliates(message):
    return tuple(entry for entry in AFFILIATES if any(
        re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', message, re.I)
        for name in (entry.name, *entry.aliases)))
