"""Streaming error-block detection for one container's log stream.

Same filter as the on-demand scanner (log_scanner._ERROR_PATTERNS /
_IGNORE_PATTERNS / _extract_level), so bugs.html shows the same severity no
matter which source a line came through. Difference: lines arrive one at a
time, so a traceback block stays open until a non-continuation line arrives or
`flush_stale()` closes it after a short quiet period.
"""
import logging
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from log_scanner import _ERROR_PATTERNS, _IGNORE_PATTERNS, _extract_level

log = logging.getLogger("ili.log_collector.block_parser")

# Continuation of a traceback / multi-line error (same idea as log_scanner._parse_log_lines).
_CONTINUATION = re.compile(r"(^\s+|^Traceback|  File |Error:|Exception|^During handling|^The above exception)")
_EXC_LINE = re.compile(r"^\w[\w.]*(Error|Exception|Exit|Interrupt)\b.*")

PRE_CONTEXT_LINES = 3
MAX_BLOCK_LINES = 40
STALE_AFTER_S = 2.0


@dataclass
class Block:
    service: str
    ts: str               # ISO 8601 event time of the first error line
    level: str            # "ERROR" | "WARNING"
    headline: str
    lines: list[str] = field(default_factory=list)

    @property
    def context(self) -> str:
        return "\n".join(self.lines)


class BlockParser:
    """Feeds lines of one container, emits finished error blocks."""

    def __init__(self, service: str):
        self.service = service
        self._pre: deque[str] = deque(maxlen=PRE_CONTEXT_LINES)
        self._open: Block | None = None
        self._open_since = 0.0
        self._lock = threading.Lock()

    def feed(self, ts: str, line: str) -> list[Block]:
        """One log line (timestamp already split off). Returns finished blocks."""
        done: list[Block] = []
        with self._lock:
            if self._open is not None:
                if _CONTINUATION.search(line) and len(self._open.lines) < MAX_BLOCK_LINES:
                    self._open.lines.append(line)
                    if _EXC_LINE.match(line.strip()):
                        # Python traceback: the final "XyzError: …" line is the useful headline
                        self._open.headline = line.strip()[:200]
                    self._open_since = time.monotonic()
                    return done
                done.append(self._close())

            if _ERROR_PATTERNS.search(line) and not _IGNORE_PATTERNS.search(line):
                level = "ERROR" if _extract_level(line) == "error" else "WARNING"
                self._open = Block(self.service, ts, level, line.strip()[:200], [*self._pre, line])
                self._open_since = time.monotonic()
                log.debug("[%s] Fehlerblock geöffnet (%s): %s", self.service, level, line[:120])
            else:
                self._pre.append(line)
        return done

    def flush_stale(self, force: bool = False) -> list[Block]:
        """Closes an open block after STALE_AFTER_S without new lines (or always with force)."""
        with self._lock:
            if self._open is None:
                return []
            if force or time.monotonic() - self._open_since >= STALE_AFTER_S:
                return [self._close()]
            return []

    def _close(self) -> Block:
        block, self._open = self._open, None
        self._pre.clear()
        log.debug("[%s] Fehlerblock geschlossen: %d Zeile(n)", self.service, len(block.lines))
        return block
