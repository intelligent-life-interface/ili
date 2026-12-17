"""Follows the log stream of ONE container and hands error blocks to a sink.

Runs in its own thread until the container stops (stream ends) or the
collector shuts down. Resumes from the newest event time already stored for
this container, so a collector restart never re-ingests old lines.
"""
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.log_collector.block_parser import Block, BlockParser
from app.log_collector.rate_limit import RateLimiter

log = logging.getLogger("ili.log_collector.follower")

Sink = Callable[[Block], None]


def _split_ts(raw: str) -> tuple[str, str]:
    """'2026-10-25T12:00:00.123456789Z message' → (iso ts, message)."""
    head, sep, rest = raw.partition(" ")
    if sep and len(head) >= 20 and head[4] == "-" and head[10] == "T":
        return head, rest
    return datetime.now(timezone.utc).isoformat(), raw


_ISO = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$")


def parse_iso(ts: str) -> datetime | None:
    """RFC 3339 incl. Docker's nanoseconds (trimmed trailing zeros) → aware datetime.
    datetime.fromisoformat() in 3.11 rejects more than 6 fractional digits."""
    m = _ISO.match(ts.strip())
    if not m:
        return None
    frac = (m.group(2) or "0")[:6].ljust(6, "0")
    zone = m.group(3) or "Z"
    zone = "+00:00" if zone == "Z" else zone
    try:
        return datetime.fromisoformat(f"{m.group(1)}.{frac}{zone}")
    except ValueError:
        return None


class Follower(threading.Thread):
    def __init__(self, container, resume_ts: str | None, backfill_hours: int,
                 sink: Sink, limiter: RateLimiter):
        super().__init__(name=f"follow-{container.name}", daemon=True)
        self.container = container
        self.service = container.name
        self.parser = BlockParser(self.service)
        self.resume_ts = resume_ts
        self.backfill_hours = backfill_hours
        self.sink = sink
        self.limiter = limiter
        self.last_seen: str | None = resume_ts
        self.saved_ts: str | None = resume_ts  # last value persisted by runner.save_cursors

    def _since(self) -> datetime:
        resume = parse_iso(self.resume_ts) if self.resume_ts else None
        if resume:
            # Docker's `since` has second granularity → start one second early,
            # lines at or before resume_ts are dropped in run().
            return resume - timedelta(seconds=1)
        return datetime.now(timezone.utc) - timedelta(hours=self.backfill_hours)

    def _emit(self, blocks: list[Block]) -> None:
        for block in blocks:
            if self.limiter.allow(self.service):
                self.sink(block)

    def flush_stale(self) -> None:
        self._emit(self.parser.flush_stale())

    def run(self) -> None:
        since = self._since()
        log.info("[%s] Folge Log-Stream ab %s", self.service, since.isoformat())
        resume = parse_iso(self.resume_ts) if self.resume_ts else None
        buf = ""
        n_lines = 0
        try:
            stream = self.container.logs(stream=True, follow=True, timestamps=True,
                                         stdout=True, stderr=True, since=since)
            for chunk in stream:
                # Chunks are not guaranteed to be line-aligned — buffer until newline.
                buf += chunk.decode("utf-8", errors="replace")
                *lines, buf = buf.split("\n")
                for raw in lines:
                    if not raw.strip():
                        continue
                    ts, text = _split_ts(raw.rstrip("\r"))
                    if resume:
                        line_ts = parse_iso(ts)
                        if line_ts and line_ts <= resume:
                            continue
                    self.last_seen = ts
                    n_lines += 1
                    self._emit(self.parser.feed(ts, text))
        except Exception as e:
            log.warning("[%s] Log-Stream abgebrochen: %s", self.service, e)
        finally:
            self._emit(self.parser.flush_stale(force=True))
            log.info("[%s] Log-Stream beendet nach %d Zeile(n)", self.service, n_lines)
