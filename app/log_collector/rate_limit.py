"""Per-container cap on stored error blocks — a crash-looping container must not
flood the `logs` table. Suppressed blocks are counted and reported once per
window as a single summary row (see runner._write_suppressed)."""
import logging
import threading
import time

log = logging.getLogger("ili.log_collector.rate_limit")


class RateLimiter:
    def __init__(self, max_per_window: int, window_s: float = 60.0):
        self.max_per_window = max(1, max_per_window)
        self.window_s = window_s
        self._counts: dict[str, tuple[float, int]] = {}
        self._suppressed: dict[str, int] = {}
        self._lock = threading.Lock()

    def allow(self, service: str) -> bool:
        now = time.monotonic()
        with self._lock:
            start, n = self._counts.get(service, (now, 0))
            if now - start >= self.window_s:
                start, n = now, 0
            if n >= self.max_per_window:
                self._suppressed[service] = self._suppressed.get(service, 0) + 1
                self._counts[service] = (start, n)
                return False
            self._counts[service] = (start, n + 1)
            return True

    def take_suppressed(self) -> dict[str, int]:
        """Returns and resets the suppressed counters."""
        with self._lock:
            out, self._suppressed = self._suppressed, {}
        if out:
            log.debug("Unterdrückte Blöcke: %s", out)
        return out
