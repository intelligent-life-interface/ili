"""Test for GET /api/automat/blocked-cards endpoint.

Geparkte Karten ("⏸️ Wartet (Automat blockiert)") nach Board gruppiert.
Run with: python3 -m unittest tests.test_automat_blocked_cards
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class AutomatBlockedCardsTests(unittest.TestCase):
    def _call_blocked_cards(self, manifest, boards_dict):
        from app.api import automat
        automat._blocked_cache.invalidate()  # clear cache between test calls
        with mock.patch.object(automat._manifest, "load", return_value=manifest), \
                mock.patch.object(automat._boards, "load_many", return_value=boards_dict):
            return automat.blocked_cards()

    def test_no_parked_cards(self):
        """No parked cards -> empty result."""
        manifest = {"boards": [{"id": "test", "name": "Test", "status": None}]}
        boards = {"test": {"columns": [{"title": "Backlog", "cards": []}]}}
        result = self._call_blocked_cards(manifest, boards)
        self.assertEqual(result["count_boards"], 0)
        self.assertEqual(result["count_cards"], 0)
        self.assertEqual(result["boards"], [])

    def test_parked_column_recognized(self):
        """Parked column recognized by title hints (⏸️, geparkt, etc.)."""
        manifest = {"boards": [{"id": "test", "name": "Test", "status": None}]}
        boards = {
            "test": {
                "columns": [
                    {
                        "title": "⏸️ Wartet (Automat blockiert)",
                        "cards": [
                            {"id": "c1", "title": "Blocked Card 1", "deleted_at": None},
                        ],
                    }
                ]
            }
        }
        result = self._call_blocked_cards(manifest, boards)
        self.assertEqual(result["count_boards"], 1)
        self.assertEqual(result["count_cards"], 1)
        self.assertEqual(len(result["boards"]), 1)
        self.assertEqual(result["boards"][0]["board"], "test")
        self.assertEqual(result["boards"][0]["count"], 1)
        self.assertEqual(result["boards"][0]["cards"][0]["id"], "c1")

    def test_deleted_cards_skipped(self):
        """Deleted cards (deleted_at set) are skipped."""
        manifest = {"boards": [{"id": "test", "name": "Test"}]}
        boards = {
            "test": {
                "columns": [
                    {
                        "title": "⏸️ Wartet (Automat blockiert)",
                        "cards": [
                            {"id": "c1", "title": "Card 1", "deleted_at": "2026-10-11T12:00:00"},
                            {"id": "c2", "title": "Card 2", "deleted_at": None},
                        ],
                    }
                ]
            }
        }
        result = self._call_blocked_cards(manifest, boards)
        self.assertEqual(result["count_cards"], 1)
        self.assertEqual(result["boards"][0]["count"], 1)

    def test_paused_and_archived_skipped(self):
        """Paused and archived boards are skipped."""
        manifest = {
            "boards": [
                {"id": "active", "name": "Active", "status": None},
                {"id": "paused", "name": "Paused", "status": "pausiert"},
                {"id": "archived", "name": "Archived", "status": "archiviert"},
            ]
        }
        boards = {
            "active": {
                "columns": [
                    {
                        "title": "⏸️ Wartet",
                        "cards": [{"id": "c1", "title": "Card", "deleted_at": None}],
                    }
                ]
            },
            "paused": {
                "columns": [
                    {
                        "title": "⏸️ Wartet",
                        "cards": [{"id": "c2", "title": "Card", "deleted_at": None}],
                    }
                ]
            },
            "archived": {
                "columns": [
                    {
                        "title": "⏸️ Wartet",
                        "cards": [{"id": "c3", "title": "Card", "deleted_at": None}],
                    }
                ]
            },
        }
        result = self._call_blocked_cards(manifest, boards)
        self.assertEqual(result["count_boards"], 1)
        self.assertEqual(result["count_cards"], 1)
        self.assertEqual(result["boards"][0]["board"], "active")

    def test_sorted_by_count_desc(self):
        """Boards sorted by card count (descending)."""
        manifest = {
            "boards": [
                {"id": "a", "name": "A"},
                {"id": "b", "name": "B"},
            ]
        }
        boards = {
            "a": {
                "columns": [
                    {
                        "title": "⏸️ Wartet",
                        "cards": [
                            {"id": "a1", "title": "Card", "deleted_at": None},
                            {"id": "a2", "title": "Card", "deleted_at": None},
                        ],
                    }
                ]
            },
            "b": {
                "columns": [
                    {
                        "title": "⏸️ Wartet",
                        "cards": [
                            {"id": "b1", "title": "Card", "deleted_at": None},
                        ],
                    }
                ]
            },
        }
        result = self._call_blocked_cards(manifest, boards)
        self.assertEqual(result["boards"][0]["board"], "a")  # 2 cards
        self.assertEqual(result["boards"][1]["board"], "b")  # 1 card


if __name__ == "__main__":
    unittest.main()
