import unittest
from html.parser import HTMLParser
from struct import unpack
from unittest.mock import patch
from urllib.parse import urlsplit

from app import app


class HeadMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}

    def handle_starttag(self, tag, attributes):
        if tag == 'meta':
            attributes = dict(attributes)
            key = attributes.get('property') or attributes.get('name')
            if key and key.startswith(('og:', 'twitter:')):
                self.fields.setdefault(key, []).append(attributes.get('content'))


class WebsiteSharingTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_public_cards_use_the_correct_brand_and_png(self):
        origin = 'https://otisexecutionsystems.com'
        cases = (
            ('/', '/', 'oes', 'Otis Execution Systems'),
            ('/?product=chaseingreen&utm_source=facebook&ref=oes', '/', 'oes', 'Otis Execution Systems'),
            ('/chaseingreen', '/chaseingreen', 'chaseingreen', 'ChaseInGreen'),
            ('/lottovate', '/lottovate', 'lottovate', 'Lottovate'),
            ('/products/sportfolio', '/products/sportfolio', 'sportfolio', 'Sportfolio'),
            ('/products/drinks-with-friendz', '/products/drinks-with-friendz',
             'drinks-with-friendz', 'Drinks With Friendz'),
        )
        for path, canonical, image, title in cases:
            with self.subTest(path=path):
                response = self.client.get(path, headers={'User-Agent': 'facebookexternalhit/1.1',
                                                         'Host': 'preview.example'})
                self.assertEqual(response.status_code, 200)
                meta = HeadMetadata()
                meta.feed(response.get_data(as_text=True).split('</head>', 1)[0])
                fields = meta.fields
                image_url = f'{origin}/static/images/social/{image}-1200x630.png'
                self.assertEqual(fields['og:url'], [origin + canonical])
                self.assertEqual(fields['og:image'], [image_url])
                self.assertEqual(fields['twitter:image'], [image_url])
                self.assertEqual(len(fields['og:title']), 1)
                self.assertIn(title, fields['og:title'][0])
                self.assertEqual(fields['og:title'], fields['twitter:title'])
                self.assertEqual(fields['og:description'], fields['twitter:description'])
                self.assertTrue(fields['og:description'][0])
                with self.client.get(urlsplit(image_url).path) as asset:
                    self.assertEqual(asset.status_code, 200)
                    self.assertEqual(asset.mimetype, 'image/png')
                    header = asset.get_data()[:24]
                    self.assertEqual(header[:8], b'\x89PNG\r\n\x1a\n')
                    self.assertEqual(unpack('>II', header[16:24]), (1200, 630))

    def test_chaseingreen_alias_preserves_referrals(self):
        response = self.client.get('/products/chaseingreen?ref=oes&utm_source=facebook')
        self.assertEqual(response.location, '/chaseingreen?ref=oes&utm_source=facebook')

    def test_maps_notice_switch_preserves_app_store_and_privacy(self):
        for enabled in (True, False):
            with patch.dict(app.config, {'DWF_MAPS_NOTICE_ENABLED': enabled}):
                for path in ('/', '/products/drinks-with-friendz'):
                    with self.subTest(enabled=enabled, path=path):
                        body = self.client.get(path).get_data(as_text=True)
                        self.assertEqual('issues with the app’s Google Maps integration' in body, enabled)
                        self.assertIn('apps.apple.com/us/app/drinks-with-friendz/id6803617345', body)
                        self.assertIn('/drinks-with-friendz/privacy', body)
