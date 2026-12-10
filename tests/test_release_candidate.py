"""Release-facing routes, public facts, and metadata safeguards."""

from app import app
from chat.policy import PUBLIC_FACTS, public_facts_for
from chat.providers import ChatEvent
from chat.service import ChatService


def test_release_routes_and_destinations():
    client = app.test_client()
    for path in ('/', '/products', '/technology', '/business-solutions',
                 '/products/chaseingreen', '/chaseingreen/getting-started',
                 '/chaseingreen/onboarding', '/healthz'):
        assert client.get(path).status_code == 200, path
    assert client.get('/chaseingreen').location == '/products/chaseingreen'
    home = client.get('/').get_data(as_text=True)
    assert 'mailto:info@otisexecutionsystems.com' in home
    assert '/business-solutions' in home
    assert 'TestFlight invitation closed to new testers' in home
    guide = client.get('/products/chaseingreen').get_data(as_text=True)
    assert '$14.99' in guide and '$149.99' in guide
    assert 'Android is not available' in guide
    assert 'AquaFunded setup' in guide


def test_aquafunded_guide_keeps_verified_website_channel_and_screenshot_hold():
    client = app.test_client()
    overview = client.get('/products/chaseingreen').get_data(as_text=True)
    onboarding = client.get('/chaseingreen/onboarding').get_data(as_text=True)
    assert '/chaseingreen/onboarding/aquafunded' in overview
    assert '/chaseingreen/onboarding/aquafunded' in onboarding
    guide = client.get('/chaseingreen/onboarding/aquafunded').get_data(as_text=True)
    assert 'https://www.aquafunded.com/?afmc=121w' in guide
    assert 'rel="sponsored noopener"' in guide
    assert 'OES may earn a commission' in guide
    assert 'If assigned MatchTrader' in guide
    assert 'does not confirm a released AquaFunded connection' in guide
    assert '/static/images/chaseingreen/app-store-01.jpg' in guide
    assert 'Razer_Website_References' not in guide


def test_public_knowledge_status_and_confidentiality():
    facts = public_facts_for('How did NVIDIA and Jensen Huang inspire Eyeball?')
    for key in ('inception', 'nvidia_computing', 'jensen_huang',
                'eyeball_origin', 'technology_roadmap'):
        assert key in facts
    text = ' '.join(PUBLIC_FACTS.values()).lower()
    for expected in ('nvidia inception', 'jensen huang', 'aws', 'nemotron', 'quantum'):
        assert expected in text
    for private in ('auto trader', 'broker integration', 'razer blade',
                    'internal financial'):
        assert private not in text
    assert 'private development' in PUBLIC_FACTS['scout']
    assert 'no public app' in PUBLIC_FACTS['scout'].lower()
    assert 'endorsement' in PUBLIC_FACTS['inception']
    assert 'under evaluation' in PUBLIC_FACTS['technology_roadmap']


def test_social_cards_are_absolute_and_product_specific():
    client = app.test_client()
    for path, image in (('/', 'oes'), ('/?product=lottovate', 'lottovate'),
                        ('/?product=sportfolio', 'sportfolio'),
                        ('/?client=drinks-with-friendz', 'drinks-with-friendz'),
                        ('/products/chaseingreen', 'chaseingreen'),
                        ('/products/rush-and-risk', 'rush-and-risk')):
        page = client.get(path).get_data(as_text=True)
        assert f'https://otisexecutionsystems.com/static/images/social/{image}-1200x630.png' in page
        assert 'property="og:image:width" content="1200"' in page
        assert 'name="twitter:card" content="summary_large_image"' in page
    assert 'TestFlight invitation is closed' in client.get('/?product=lottovate').get_data(as_text=True)
    assert 'images/social/oes-1200x630.png' in client.get('/?product=unknown').get_data(as_text=True)
    assert not any('nvidia-inception-member' in page for page in (
        client.get('/').get_data(as_text=True),
        client.get('/technology').get_data(as_text=True)))


def test_eyeball_nvidia_answers_are_selected_from_public_facts():
    class Provider:
        def stream(self, messages):
            yield ChatEvent('delta', {'text': '{"fact_ids":["inception","eyeball_origin","technology_roadmap"]}'})
            yield ChatEvent('done', {})

    events = list(ChatService(Provider()).stream(
        'Tell me about OES joining NVIDIA Inception and Eyeball.', [], {}))
    answer = ''.join(event.data.get('text', '') for event in events)
    assert events[-1].kind == 'done'
    assert 'joined NVIDIA Inception' in answer
    assert 'built and operated by OES' in answer
    assert 'Nemotron' in answer and 'under evaluation' in answer


def test_eyeball_portfolio_availability_answer_is_grounded_without_inference():
    class Provider:
        def stream(self, messages):
            raise AssertionError('Portfolio availability should use approved facts')

    events = list(ChatService(Provider()).stream(
        'Which OES products can I test now, and which are private?', [], {}))
    answer = ''.join(event.data.get('text', '') for event in events)
    assert [event.kind for event in events] == ['start', 'delta', 'done']
    assert 'ChaseInGreen' in answer and 'TestFlight beta' in answer
    assert 'Sportfolio' in answer and 'live web field test' in answer
    assert 'Scout' in answer and 'private development' in answer
    assert 'Drinks With Friendz is client work' in answer
