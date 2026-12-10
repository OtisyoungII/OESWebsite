import unittest

from app import app


class DrinksWithFriendzPrivacyTests(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()

    def test_privacy_policy_route_is_public(self):
        response = self.client.get('/drinks-with-friendz/privacy')

        self.assertEqual(response.status_code, 200)
        self.assertIn('text/html', response.content_type)

    def test_homepage_links_to_both_privacy_policies_near_the_top(self):
        html = self.client.get('/').get_data(as_text=True)
        header = html.split('</header>', 1)[0]

        self.assertIn('href="/privacy"', header)
        self.assertIn('href="/drinks-with-friendz/privacy"', header)
        self.assertIn('Drinks With Friendz Privacy Policy', header)

    def test_homepage_uses_verified_app_store_destination(self):
        html = self.client.get('/').get_data(as_text=True)

        self.assertIn('https://apps.apple.com/us/app/drinks-with-friendz/id6803617345', html)
        self.assertNotIn('https://testflight.apple.com/join/mzknJ42e', html)

    def test_privacy_policy_contains_required_product_disclosures(self):
        html = self.client.get('/drinks-with-friendz/privacy').get_data(as_text=True)

        for expected in (
            'September 30, 2026',
            'Location Information',
            'Google Maps and Google Places',
            'does not request or use\n                            background location access',
            'does not have user accounts',
            'does not currently use OES-owned\n                            analytics or advertising tracking',
            'search for an address or area without granting',
            'being searched are sent to Google Places',
            'device identifiers, search history, app interactions',
            'SDK data as linked to the user or device',
            'for tracking. Google processes SDK data',
            'app displays them alongside the photo',
            'info@otisexecutionsystems.com',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, html)

    def test_privacy_policy_internal_navigation_targets_exist(self):
        html = self.client.get('/drinks-with-friendz/privacy').get_data(as_text=True)
        targets = (
            'information-we-access',
            'how-information-is-used',
            'location-information',
            'google-maps-and-places',
            'third-party-services',
            'data-storage',
            'analytics-and-tracking',
            'childrens-privacy',
            'changes',
            'contact',
        )

        for target in targets:
            with self.subTest(target=target):
                self.assertIn(f'href="#{target}"', html)
                self.assertIn(f'id="{target}"', html)


if __name__ == '__main__':
    unittest.main()
