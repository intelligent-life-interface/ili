"""auto_boards() must hand each board to exactly one automat instance (owner tag).

Regression-Schutz 03.10.2026 (Karte idea_7367f3cbfd): Host-Automat und privat-Instanz-Automat
sprechen dieselbe Dashboard-API an — ohne Owner-Filter arbeiten beide dieselbe Karte ab.
Run with `python3 -m unittest tests.test_automat_owner` or `pytest tests/`.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "automat"))

import automat_lib as lib  # noqa: E402


def _board(bid, tags=None, auto=True, status="in_bearbeitung"):
    return {"id": bid, "auto": auto, "status": status, "tags": tags or [], "parent_ids": []}


def _run(monkeypatch, boards, instance):
    monkeypatch.setattr(lib, "list_boards_all", lambda: boards)
    monkeypatch.setattr(lib, "AUTOMAT_INSTANCE_ID", instance)
    return [b["id"] for b in lib.auto_boards()]


def test_board_without_owner_tag_belongs_to_host(monkeypatch):
    boards = [_board("alpha")]
    assert _run(monkeypatch, boards, "host") == ["alpha"]
    assert _run(monkeypatch, boards, "privat") == []


def test_owner_tag_routes_board_to_instance_only(monkeypatch):
    boards = [_board("log-server", tags=["automat:privat"]), _board("alpha")]
    assert _run(monkeypatch, boards, "host") == ["alpha"]
    assert _run(monkeypatch, boards, "privat") == ["log-server"]


def test_other_tags_do_not_change_owner(monkeypatch):
    boards = [_board("alpha", tags=["ili-dev", "automat-privat", "automat:"])]
    assert lib.board_owner(boards[0]) == "host"
    assert _run(monkeypatch, boards, "host") == ["alpha"]


def test_auto_false_is_still_skipped_before_owner(monkeypatch):
    boards = [_board("alpha", auto=False)]
    assert _run(monkeypatch, boards, "host") == []


def test_owner_skip_is_logged(monkeypatch, caplog):
    import logging
    boards = [_board("log-server", tags=["automat:privat"])]
    with caplog.at_level(logging.INFO, logger=lib.logger.name):
        _run(monkeypatch, boards, "host")
    assert any("automat_owner='privat'" in r.getMessage() and "ich='host'" in r.getMessage()
               for r in caplog.records)


def test_multiple_owner_tags_first_wins(monkeypatch):
    board = _board("beta", tags=["automat:privat", "automat:host"])
    assert lib.board_owner(board) == "privat"
