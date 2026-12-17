"""Entry point: `python -m app.log_collector` (service `log-collector` in the
docker-compose.hostdocker.yml / docker-compose.sandbox.yml overlays).

Connects to the Docker API from the standard env (DOCKER_HOST,
DOCKER_TLS_VERIFY, DOCKER_CERT_PATH) and mirrors error blocks of every
container into the `logs` table. See docs/LOGGING.md.
"""
import logging
import os
import signal
import sys
import time

# Line-buffered: without a TTY Python block-buffers stdout and `docker compose logs`
# would show the collector's lines only minutes late.
sys.stdout.reconfigure(line_buffering=True)
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("ili.log_collector")


def _connect():
    import docker  # lazy: the api image must keep starting even if the SDK were missing

    backoff = 2
    while True:
        try:
            client = docker.from_env(timeout=30)
            client.ping()
            log.info("Docker-API erreichbar (%s)", os.environ.get("DOCKER_HOST", "default socket"))
            return client
        except Exception as e:
            log.warning("Docker-API nicht erreichbar (%s) — neuer Versuch in %ds", e, backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)


def main() -> None:
    from app.log_collector.runner import Collector

    # As PID 1 Python ignores SIGTERM by default — `docker stop` would wait 10 s
    # and SIGKILL, losing the cursors of the last few seconds.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    log.info("log-collector startet")
    collector = Collector(_connect())
    try:
        collector.run_forever()
    finally:
        collector.drain()
        collector.save_cursors()
        log.info("log-collector beendet, Cursor gesichert")


if __name__ == "__main__":
    main()
