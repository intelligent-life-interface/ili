"""is_question entries (open_questions_service) must show up in /api/automat/decisions
and be answerable via /api/automat/decide without a board card.

Review 10.10.2026: fragen.html was ported with an age badge + "Verwerfen" action, but
automat.py's _compute_decisions() never set is_question/asked_at and decide() had no
is_question branch — the badge never rendered and answering a session question always
hit the generic board/card_id/choice 404. Run with `pytest tests/test_automat_is_question.py`.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from fastapi import HTTPException  # noqa: E402


class IsQuestionDecisionsTests(unittest.TestCase):
    def setUp(self):
        from app.api import automat
        from app.services import open_questions_service as svc
        self.automat = automat
        self.svc = svc
        self.tmp = Path(tempfile.mkdtemp()) / "open_questions.json"
        mock.patch.object(svc, "QUESTIONS_FILE", self.tmp).start()
        mock.patch.object(svc, "DECISIONS_DB", "").start()
        mock.patch.object(automat._manifest, "load", return_value={"boards": []}).start()

    def tearDown(self):
        mock.patch.stopall()

    def test_question_appears_with_age_fields(self):
        self.svc.ask("Noch aktuell?", project="demo")
        out = self.automat._compute_decisions()
        self.assertEqual(out["count"], 1)
        entry = out["decisions"][0]
        self.assertTrue(entry["is_question"])
        self.assertTrue(entry["asked_at"])

    def test_decide_answers_question_without_board(self):
        entry = self.svc.ask("Noch aktuell?")
        result = self.automat.decide({"card_id": entry["id"], "choice": "Verworfen", "is_question": True})
        self.assertEqual(result["status"], "ok")
        self.assertEqual(self.svc.open_questions(), [])

    def test_decide_unknown_question_is_404(self):
        with self.assertRaises(HTTPException) as ctx:
            self.automat.decide({"card_id": "frage-nope", "choice": "x", "is_question": True})
        self.assertEqual(ctx.exception.status_code, 404)

    def test_decide_missing_fields_is_400(self):
        with self.assertRaises(HTTPException) as ctx:
            self.automat.decide({"is_question": True})
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
