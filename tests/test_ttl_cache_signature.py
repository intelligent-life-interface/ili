"""Regressionstest gegen stille Signaturdrift von app.services.ttl_cache.TTLCache.

Release- und Dashboard-Fassung sind bewusst divergiert (siehe Docstring in
ttl_cache.py, Karte jan-1790734513713-31): das Release hat kein
`stale_while_revalidate`, weil kein Release-Service es braucht. Dieser Test
fixiert die Ist-Signatur, damit eine künftige, unbeabsichtigte Angleichung
oder Erweiterung auffällt statt unbemerkt durchzurutschen.
"""
import inspect
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ttl_cache import TTLCache


class TTLCacheSignatureTests(unittest.TestCase):

    def test_init_hat_kein_stale_while_revalidate(self):
        params = inspect.signature(TTLCache.__init__).parameters
        self.assertNotIn(
            "stale_while_revalidate", params,
            "Release-TTLCache hat jetzt stale_while_revalidate - Divergenz "
            "zum Dashboard ist aufgehoben. Falls gewollt: Docstring in "
            "ttl_cache.py aktualisieren und diesen Test anpassen.",
        )

    def test_init_signatur_unveraendert(self):
        params = list(inspect.signature(TTLCache.__init__).parameters)
        self.assertEqual(params, ["self", "ttl_seconds", "allow_none"])

    def test_erwartete_basis_api_vorhanden(self):
        for name in ("get", "invalidate", "is_valid"):
            self.assertTrue(hasattr(TTLCache, name), f"TTLCache.{name} fehlt")


if __name__ == "__main__":
    unittest.main()
