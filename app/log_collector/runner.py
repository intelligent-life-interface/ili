"""log-collector main loop: one Follower per running container, Docker events
for containers started later, a periodic reconcile as safety net.

Never crashes on Docker or database trouble — it logs, backs off and retries,
so `restart: unless-stopped` does not turn a hiccup into a restart loop.
"""
import logging
import os
import queue
import threading
import time
from pathlib import Path

from app.log_collector.block_parser import Block
from app.log_collector.follower import Follower
from app.log_collector.rate_limit import RateLimiter
from app.services import log_db_service

log = logging.getLogger("ili.log_collector.runner")

SOURCE = "container"
HEARTBEAT_FILE = Path(os.environ.get("LOG_COLLECTOR_HEARTBEAT", "/tmp/log-collector.heartbeat"))
# Compose services whose lines must not be collected: api mirrors its own
# WARNING/ERROR records via PostgresLogHandler already (would appear twice),
# and the collector does not read itself. Container names too, in case a
# compose implementation does not set the com.docker.compose.service label.
_DEFAULT_SKIP_SERVICES = {"api", "log-collector", "ili-api", "ili-log-collector"}
# Buffered rows between the follower threads and the single DB writer. Covers
# the first-start backfill burst and short DB outages; beyond that rows are dropped.
_QUEUE_MAX = 5000


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        log.warning("%s ist keine Zahl — nutze %d", name, default)
        return default


class Collector:
    def __init__(self, client):
        self.client = client
        self.backfill_hours = _env_int("LOG_COLLECTOR_BACKFILL_HOURS", 24)
        self.limiter = RateLimiter(_env_int("LOG_COLLECTOR_MAX_PER_MINUTE", 30))
        extra = {s.strip() for s in os.environ.get("LOG_COLLECTOR_SKIP", "").split(",") if s.strip()}
        self.skip = _DEFAULT_SKIP_SERVICES | extra
        self.followers: dict[str, Follower] = {}
        self._lock = threading.Lock()
        self.queue: queue.Queue[dict] = queue.Queue(maxsize=_QUEUE_MAX)
        self.dropped = 0
        log.info("log-collector: backfill=%dh, max/min=%d, skip=%s",
                 self.backfill_hours, self.limiter.max_per_window, sorted(self.skip))

    # ── sink ──────────────────────────────────────────────────────────────
    def _enqueue(self, row: dict) -> None:
        """Follower threads never touch the DB themselves — one writer thread
        keeps it to a single connection at a time (no storm on first backfill)."""
        try:
            self.queue.put_nowait(row)
        except queue.Full:
            self.dropped += 1
            log.debug("[%s] Warteschlange voll — Zeile verworfen", row["service"])

    def write_block(self, block: Block) -> None:
        log.debug("[%s] → Warteschlange: %s %s", block.service, block.level, block.headline[:100])
        self._enqueue({"level": block.level, "service": block.service, "message": block.headline,
                       "context": block.context, "ts": block.ts, "source": SOURCE})

    def _write_suppressed(self) -> None:
        for service, n in self.limiter.take_suppressed().items():
            msg = f"{n} weitere Fehlermeldung(en) in der letzten Minute nicht gespeichert (Rate-Limit)"
            log.warning("[%s] %s", service, msg)
            self._enqueue({"level": "WARNING", "service": service, "message": msg,
                           "context": msg, "ts": None, "source": SOURCE})
        if self.dropped:
            log.warning("%d Zeile(n) verworfen — Warteschlange war voll (DB zu lange nicht erreichbar?)",
                        self.dropped)
            self.dropped = 0

    def _writer_loop(self) -> None:
        """Single DB writer. While the DB is unreachable the current row waits
        (and the queue buffers the rest) instead of being dropped."""
        while True:
            row = self.queue.get()
            while not log_db_service.is_available() and not log_db_service.ensure_schema():
                log.debug("Writer: DB nicht erreichbar — warte 5s (%d in Warteschlange)", self.queue.qsize())
                time.sleep(5)
            log_db_service.write(**row)
            self.queue.task_done()

    def drain(self, timeout_s: float = 5.0) -> None:
        """On shutdown: give the writer a moment to store what is queued —
        the cursors saved afterwards already point past these lines."""
        deadline = time.monotonic() + timeout_s
        while self.queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.1)
        if self.queue.unfinished_tasks:
            log.warning("Beim Beenden %d Zeile(n) nicht mehr gespeichert", self.queue.unfinished_tasks)

    # ── followers ─────────────────────────────────────────────────────────
    def _skipped(self, container) -> bool:
        labels = container.labels or {}
        service = labels.get("com.docker.compose.service", "")
        return service in self.skip or container.name in self.skip

    def ensure_follower(self, container) -> None:
        if self._skipped(container):
            log.debug("[%s] übersprungen (Skip-Liste)", container.name)
            return
        with self._lock:
            current = self.followers.get(container.id)
            if current and current.is_alive():
                return
            # In-memory position beats the DB (a write may still be in flight);
            # the DB covers a fresh collector start.
            resume = (current.last_seen if current else None) or log_db_service.get_cursor(container.name)
            follower = Follower(container, resume, self.backfill_hours, self.write_block, self.limiter)
            follower.saved_ts = resume
            self.followers[container.id] = follower
            follower.start()
            log.info("[%s] neuer Follower (resume=%s)", container.name, resume)

    def save_cursors(self) -> None:
        """Persist each follower's last read line (only when it moved)."""
        with self._lock:
            followers = list(self.followers.values())
        for f in followers:
            if f.last_seen and f.last_seen != f.saved_ts:
                log_db_service.set_cursor(f.service, f.last_seen)
                f.saved_ts = f.last_seen
                log.debug("[%s] Cursor gespeichert: %s", f.service, f.last_seen)

    def reconcile(self) -> None:
        """Start followers for every running container that has none — covers
        containers that existed before the collector and missed events."""
        try:
            running = self.client.containers.list()
        except Exception as e:
            log.warning("Container-Liste nicht abrufbar: %s", e)
            return
        for c in running:
            self.ensure_follower(c)
        with self._lock:
            dead = [cid for cid, f in self.followers.items() if not f.is_alive()]
        log.debug("Reconcile: %d laufend, %d Follower aktiv, %d beendet",
                  len(running), len(self.followers) - len(dead), len(dead))

    # ── events ────────────────────────────────────────────────────────────
    def _events_loop(self) -> None:
        backoff = 2
        while True:
            try:
                log.info("Abonniere Docker-Events (container start)")
                for ev in self.client.events(decode=True, filters={"type": "container", "event": "start"}):
                    cid = ev.get("id") or ev.get("Actor", {}).get("ID")
                    if not cid:
                        continue
                    try:
                        self.ensure_follower(self.client.containers.get(cid))
                    except Exception as e:
                        log.warning("Container %s nach start-Event nicht greifbar: %s", cid[:12], e)
                backoff = 2
            except Exception as e:
                log.warning("Event-Stream abgebrochen: %s — neuer Versuch in %ds", e, backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)

    # ── main loop ─────────────────────────────────────────────────────────
    def run_forever(self) -> None:
        while not log_db_service.ensure_schema():
            log.warning("logs-Tabelle nicht erreichbar — neuer Versuch in 10s")
            self._heartbeat()
            time.sleep(10)
        threading.Thread(target=self._writer_loop, name="db-writer", daemon=True).start()
        self.reconcile()
        threading.Thread(target=self._events_loop, name="docker-events", daemon=True).start()
        tick = 0
        while True:
            time.sleep(1)
            tick += 1
            with self._lock:
                followers = list(self.followers.values())
            for f in followers:
                f.flush_stale()
            if tick % 60 == 0:
                if not log_db_service.is_available():
                    log_db_service.ensure_schema()
                self._write_suppressed()
                self.reconcile()
            # Retention stays with api (background_tasks) — one cleaner is enough.
            if tick % 10 == 0:
                self.save_cursors()
                self._heartbeat()

    @staticmethod
    def _heartbeat() -> None:
        try:
            HEARTBEAT_FILE.touch()
        except OSError as e:
            log.debug("Heartbeat-Datei nicht schreibbar: %s", e)
