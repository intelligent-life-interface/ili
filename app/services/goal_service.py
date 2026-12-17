"""Validation of project-goal manifest fields that carry an importance rating.

`goal_importance` (project goal) and `goal_criteria[i].importance` (each measurable
criterion) are user-set prioritisation inputs (constants.GOAL_IMPORTANCE). Called from
board_service.patch_board for every PATCH that touches these fields.
"""
import logging

from constants import GOAL_IMPORTANCE

log = logging.getLogger("dashboard.services.goal")


def _clean_criteria(board_id: str, criteria) -> list | None:
    """Drop unknown importance values per criterion; other criterion fields pass through."""
    if not isinstance(criteria, list):
        log.warning("Board '%s': goal_criteria ist keine Liste (%s) — ignoriert",
                    board_id, type(criteria).__name__)
        return None
    cleaned = []
    for crit in criteria:
        if not isinstance(crit, dict):
            log.warning("Board '%s': Kriterium ohne Objekt-Form verworfen: %r", board_id, crit)
            continue
        crit = dict(crit)
        imp = crit.get("importance")
        if not imp:
            crit.pop("importance", None)
        elif imp not in GOAL_IMPORTANCE:
            log.warning("Board '%s': unbekannte Kriterium-importance %r entfernt", board_id, imp)
            crit.pop("importance")
        cleaned.append(crit)
    return cleaned


def normalize_goal_field(board_id: str, field: str, value) -> tuple[str, object]:
    """Return (action, value): "set" → store value, "pop" → remove field, "ignore" → keep old."""
    if field == "goal_importance":
        if not value:
            log.debug("Board '%s' goal_importance entfernt (nicht bewertet)", board_id)
            return "pop", None
        if value not in GOAL_IMPORTANCE:
            log.warning("Board '%s': unbekannte goal_importance %r ignoriert", board_id, value)
            return "ignore", None
        return "set", value
    if field == "goal_criteria":
        cleaned = _clean_criteria(board_id, value)
        return ("set", cleaned) if cleaned is not None else ("ignore", None)
    return "set", value
