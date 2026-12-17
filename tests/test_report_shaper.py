"""Tests for report_shaper — automatic reports keep the bug's shape, lose user data."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.report_shaper import shape_message, shape_path  # noqa: E402


class ShapePathTest(unittest.TestCase):
    def test_slugs_and_ids_replaced(self):
        self.assertEqual(shape_path("/board/arzt-termine/cards/jan-1787440336353-2"),
                         "/<id>/<id>/<id>/<id>")

    def test_single_word_slug_masked(self):
        self.assertEqual(shape_path("/board/geheim"), "/<id>/<id>")
        self.assertEqual(shape_path("/project.html"), "/project.html")

    def test_route_template_keeps_code_words(self):
        from app.services.report_shaper import shape_route_template
        self.assertEqual(shape_route_template("/api/boards/{board}/cards/{card_id}"),
                         "/api/boards/<id>/cards/<id>")
        self.assertEqual(shape_route_template("/api/github/auth/status"), "/api/github/auth/status")

    def test_code_files_and_line_col_kept(self):
        self.assertEqual(shape_path("/js/board.js:120:7"), "/js/board.js:120:7")

    def test_empty(self):
        self.assertEqual(shape_path(""), "")


class ShapeMessageTest(unittest.TestCase):
    def test_quoted_literals_masked(self):
        out, n = shape_message("KeyError: 'Arzttermin Dr. Muster'")
        self.assertEqual(out, "KeyError: '<str>'")
        self.assertEqual(n, 1)

    def test_data_path_masked_code_path_keeps_basename(self):
        out, _ = shape_message("No such file: /app/data/boards/psychiatrie.json in /app/app/services/cards.py")
        self.assertNotIn("psychiatrie", out)
        self.assertIn("<path>/cards.py", out)

    def test_url_origin_dropped_and_slug_masked(self):
        out, _ = shape_message("at render (http://192.168.1.5:9998/board/geheim-projekt:45:3)")
        self.assertNotIn("geheim", out)
        self.assertNotIn("192.168", out)
        self.assertIn("/<id>/<id>:45:3", out)

    def test_js_stack_file_kept(self):
        out, _ = shape_message("TypeError: x is undefined\n  at f (https://ili.example.ch/js/board.js:120:7)")
        self.assertIn("/js/board.js:120:7", out)
        self.assertIn("TypeError: x is undefined", out)
        self.assertNotIn("example", out)

    def test_long_numbers_masked_short_kept(self):
        out, _ = shape_message("card 1787440336353 missing at position 12")
        self.assertIn("card <n> missing at position 12", out)

    def test_windows_path(self):
        out, _ = shape_message(r"open C:\Users\anna\Documents\steuer.pdf failed")
        self.assertNotIn("anna", out)
        self.assertNotIn("steuer", out)

    def test_length_capped(self):
        out, _ = shape_message("x" * 5000)
        self.assertLess(len(out), 1600)

    def test_code_identifiers_kept_in_code_context(self):
        out, _ = shape_message("'NoneType' object has no attribute 'get'")
        self.assertEqual(out, "'NoneType' object has no attribute 'get'")
        out, _ = shape_message("Cannot read properties of undefined (reading 'title')")
        self.assertIn("(reading 'title')", out)

    def test_single_word_key_masked(self):
        # A bare quoted word is user data (dict key = card title / board name).
        out, _ = shape_message("'Steuern'")
        self.assertEqual(out, "'<str>'")

    def test_unquoted_tail_masked(self):
        out, _ = shape_message("Datei nicht gefunden: arzttermin")
        self.assertEqual(out, "Datei nicht gefunden: <value>")

    def test_error_type_prefix_keeps_message(self):
        out, _ = shape_message("TypeError: x is undefined")
        self.assertEqual(out, "TypeError: x is undefined")
        out, _ = shape_message("Error: Board nicht gefunden: geheim")
        self.assertNotIn("geheim", out)

    def test_pydantic_input_value_masked(self):
        out, _ = shape_message("Input should be a valid integer [type=int_parsing, input_value=250 CHF Miete, input_type=str]")
        self.assertNotIn("Miete", out)
        self.assertIn("input_value=<value>", out)

    def test_relative_path_masked(self):
        out, _ = shape_message("cannot open notizen/arzt.md now")
        self.assertNotIn("arzt", out)
        out, _ = shape_message("expected read/write mode")
        self.assertIn("read/write", out)

    def test_empty(self):
        self.assertEqual(shape_message(""), ("", 0))


class IntegrationTest(unittest.TestCase):
    """build_payload/_render apply shaping to automatic reports only."""

    def test_backend_payload_shaped_manual_untouched(self):
        from app.services import github_issue_service as gis
        try:
            raise KeyError("Arzttermin Dr. Muster")
        except KeyError as exc:
            p = gis.build_payload("backend", "", "GET /api/boards/{board}", exc)
        self.assertNotIn("Muster", p["message"])
        self.assertEqual(p["component"], "GET /api/boards/<id>")
        f = gis.build_payload("frontend", "TypeError: x is undefined", "/board/geheim")
        self.assertNotIn("geheim", f["component"])
        m = gis.build_payload("manual", "Karte 'Arzttermin' exportiert", "/board")
        self.assertIn("Arzttermin", m["message"])

    def test_title_sanitized(self):
        from app.services import github_issue_service as gis
        p = gis.build_payload("manual", "text", "")
        title, _ = gis._render(p, "Fehler bei anna@example.ch auf 192.168.1.5")
        self.assertNotIn("anna@", title)
        self.assertNotIn("192.168", title)

    def test_two_label_domain_sanitized(self):
        from app.services.report_sanitizer import sanitize
        out, _ = sanitize("see meine-praxis.ch for details")
        self.assertNotIn("meine-praxis", out)


if __name__ == "__main__":
    unittest.main()
