"""report_shaper.py — reduce automatic error reports to their *shape*.

report_sanitizer.py removes known patterns (paths, IPs, e-mails, tokens). That
is not enough for automatic reports: exception messages routinely embed user
data that no pattern can recognise — a card title in a KeyError, a board file
name in a FileNotFoundError, an input value in a validation error. Automatic
reports (kind "backend"/"frontend") are sent without the user ever seeing them,
so their free text is reduced to what a developer needs to locate the bug:

* quoted literals          'Arzttermin'          → '<str>'
                           (code identifiers in code-error context stay:
                           "'NoneType' object has no attribute 'get'")
* value after ': '         "Datei nicht gefunden: x" → "...: <value>"
                           (a leading "TypeError: " prefix is skipped)
* pydantic input_value=…   → input_value=<value>
* relative file paths      notizen/arzt.md       → <path>
* absolute paths           /app/data/boards/x.json → <path>
                           code files keep their basename: <path>/cards.py
* URL / route paths        /board/arzt-termine   → /board/<id>
* long digit runs          1787440336353         → <n>   (line/column kept)

What stays: exception type, the wording of the message, code file names, line
numbers. Manual card exports are NOT shaped — the user sees and edits the text
before sending, that preview is the consent.

Interface
---------
shape_message(text: str) -> tuple[str, int]   # (shaped_text, replacements)
shape_path(path: str) -> str                  # page/URL path → generic path
shape_route_template(t: str) -> str           # backend route template → <id> placeholders
"""
import logging
import re

log = logging.getLogger("dashboard.services.report_shaper")

_MAX_LEN = 1500
_CODE_FILE = re.compile(r"^[A-Za-z0-9_.-]+\.(?:py|js|mjs|html|css)$")
# Only these fixed path words survive in page/URL paths; a single lowercase
# word may just as well be a board slug ("steuern"), so no generic rule.
_STATIC_SEGS = {"api", "js", "css", "static", "assets", "i18n", "img"}
_TEMPLATE_VAR = re.compile(r"\{[^}/]*\}")

# Quoted literals: '...', "...", `...` on one line, max 300 chars.
_QUOTED = re.compile(r"""(['"`])(?:(?!\1)[^\n\\]|\\.){1,300}\1""")
# URL with scheme: drop origin, keep a shaped path (+ :line:col for stack frames).
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s)\"'<>]+(/[^\s)\"'<>?#]*)?")
# Absolute filesystem / URL path with at least one segment.
_ABS_PATH = re.compile(r"(?<![\w.:/<>])/(?:[\w.%~+-]+/)*[\w.%~+-]+/?")
_WIN_PATH = re.compile(r"\b[A-Za-z]:\\(?:[^\\\s\"']+\\)*[^\\\s\"']*")
# Long numbers (ids, timestamps) — but not :line:col suffixes of stack frames.
_LONG_NUM = re.compile(r"(?<![:\w])\d{4,}\b")
_LINE_COL = re.compile(r"((?::\d+){1,2})$")
# Relative paths: a/b with a file extension or a long segment somewhere (notizen/arzt.md).
_REL_PATH = re.compile(r"(?<![\w/<])([\w.-]+/[\w./-]+)(?![\w/])")
# Pydantic: input_value=<anything up to , or ]>
_INPUT_VALUE = re.compile(r"(input_value=)([^,\]\n]+)")
# Tail after the last ': ' of a line, e.g. f"Datei nicht gefunden: {rel}".
_TAIL = re.compile(r"(: )([^\n]{1,300})$", re.MULTILINE)
# A quoted identifier is code (kept) only right after/before these words.
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,39}$")
_CODE_BEFORE = re.compile(r"(?:attribute|reading|property|module|argument|operand|type\(s\)|name|"
                          r"keyword|for|of|and|to)\s*\(?$", re.IGNORECASE)
_CODE_AFTER = re.compile(r"^\s*(?:object|is not|has no)\b")


def shape_path(path: str) -> str:
    """Keep static route words and code file names, replace everything else.

    /board/arzt-termine/cards/jan-17-2  → /<id>/<id>/<id>/<id>
    /js/board.js:120:7                  → /js/board.js:120:7
    """
    if not path:
        return ""
    suffix = ""
    m = _LINE_COL.search(path)
    if m:
        suffix, path = m.group(1), path[: m.start()]
    out = []
    for i, seg in enumerate(path.split("/")):
        if seg == "":
            out.append(seg)
        elif _CODE_FILE.match(seg) or seg in _STATIC_SEGS:
            out.append(seg)
        else:
            out.append("<id>")
    return "/".join(out) + suffix


def shape_route_template(template: str) -> str:
    """Backend component: '/api/boards/{board}' → '/api/boards/<id>'.

    A route template is code (the variable parts are {placeholders}), so only
    the placeholders are replaced. Anything that is not a template (no route
    matched) is treated as a concrete path and shaped strictly."""
    if not template:
        return ""
    if template.startswith("/") and "{" not in template and template.count("/") > 1:
        return template  # static route like /api/github/auth/status
    return _TEMPLATE_VAR.sub("<id>", template)


def _shape_fs_path(match: re.Match) -> str:
    p = match.group(0)
    base = re.split(r"[\\/]", p.rstrip("/\\"))[-1]
    base_core = _LINE_COL.sub("", base)
    if _CODE_FILE.match(base_core):
        return "<path>/" + base
    return "<path>"


def _shape_rel_path(match: re.Match) -> str:
    p = match.group(1)
    segs = p.split("/")
    if not any("." in seg or len(seg) > 20 for seg in segs) and len(segs) < 3:
        return p  # e.g. "type/subtype", "read/write" — not a file path
    base = _LINE_COL.sub("", segs[-1])
    return "<path>/" + segs[-1] if _CODE_FILE.match(base) else "<path>"


def _shape_quoted(match: re.Match) -> str:
    """Keep quoted code identifiers ('NoneType', 'get') in code-error context only.

    A bare quoted word is otherwise user data (KeyError('Steuern'), a card title)."""
    q, whole = match.group(1), match.group(0)
    content = whole[1:-1]
    if _IDENT.match(content):
        before = match.string[max(0, match.start() - 20):match.start()]
        after = match.string[match.end():match.end() + 12]
        if _CODE_BEFORE.search(before) or _CODE_AFTER.match(after):
            return whole
    return q + "<str>" + q


_ERR_PREFIX = re.compile(r"^\s*[\w.]*(?:Error|Exception|Warning)$")


def _mask_tail(match: re.Match) -> str:
    """Mask the free value after ': ' unless it is already shaped/quoted.

    'TypeError: x is undefined' — the part before ': ' is only the error type,
    so the message itself is kept and checked again for its own ': ' tail."""
    rest = match.group(2)
    line_start = match.string.rfind("\n", 0, match.start()) + 1
    if _ERR_PREFIX.match(match.string[line_start:match.start()]):
        return match.group(1) + _TAIL.sub(_mask_tail, rest)
    if "'" in rest or '"' in rest or "`" in rest or rest.strip().startswith("<"):
        return match.group(0)
    return match.group(1) + "<value>"


def _shape_url(match: re.Match) -> str:
    return shape_path(match.group(1) or "/")


def _sub(pattern: re.Pattern, repl, s: str) -> tuple[str, int]:
    """re.subn that counts only replacements which actually changed the text."""
    changed = 0

    def wrap(m: re.Match) -> str:
        nonlocal changed
        out = repl(m) if callable(repl) else m.expand(repl)
        if out != m.group(0):
            changed += 1
        return out
    return pattern.sub(wrap, s), changed


def shape_message(text: str) -> tuple[str, int]:
    """Return (shaped_text, number_of_replacements). Never raises."""
    if not text:
        return "", 0
    try:
        total = 0
        s = str(text)
        s, n = _sub(_INPUT_VALUE, lambda m: m.group(1) + "<value>", s)
        total += n
        s, n = _sub(_QUOTED, _shape_quoted, s)
        total += n
        # File paths before URLs: a shaped URL path must not be re-read as a
        # file path (the path regex never matches inside scheme://host/…).
        s, n = _sub(_WIN_PATH, _shape_fs_path, s)
        total += n
        s, n = _sub(_ABS_PATH, _shape_fs_path, s)
        total += n
        s, n = _sub(_URL, _shape_url, s)
        total += n
        s, n = _sub(_REL_PATH, _shape_rel_path, s)
        total += n
        s, n = _sub(_TAIL, _mask_tail, s)
        total += n
        s, n = _sub(_LONG_NUM, "<n>", s)
        total += n
        if len(s) > _MAX_LEN:
            s = s[:_MAX_LEN] + " …"
        log.debug("shape_message: %d replacements (%d → %d chars)", total, len(text), len(s))
        return s, total
    except Exception as exc:  # pragma: no cover — never break a report
        log.error("shape_message failed (%s) — dropping message text", type(exc).__name__)
        return "<message dropped>", 1
