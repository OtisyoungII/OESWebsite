"""Contracts shared by the public AWS site and the next reviewed build."""
from pathlib import Path
import unittest


class PublicDistributionTests(unittest.TestCase):
    def test_public_invitations(self):
        root = Path(__file__).resolve().parents[1]
        for code, paths in (
            ("nPjjyDSf", ("templates/chaseingreen.html",
                          "templates/chaseingreen_getting_started.html")),
            ("CD35ByXj", ("templates/index.html", "templates/products.html",
                          "static/js/inception-cinematic.js")),
        ):
            for path in paths:
                with self.subTest(path=path):
                    self.assertIn("https://testflight.apple.com/join/" + code,
                                  (root / path).read_text(encoding="utf-8"))
