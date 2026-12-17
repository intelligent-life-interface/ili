# Operational logs — the `logs` table

`bugs.html` shows errors and warnings from ili's own `api` container and —
with an engine overlay — from every other container of the stack and its
projects (see "All containers" below). Two
older sources were home-server-specific and stay empty on any other install:
a hardcoded Kanban board (`home-stack-bugs`) that only exists on the original
author's server, and a scan of the systemd journal / podman socket that a
portable container simply cannot reach. This is the third, generic source: a
`logs` table in the PostgreSQL service (`db`) that ships with the stack.

## How it works

`api` attaches a `logging.Handler` to its root logger
(`app/services/log_db_service.py`) that mirrors every **WARNING and ERROR**
record into `logs`, in addition to the normal stdout output you already see
with `docker compose logs api`. `bugs.html` reads them through
`GET /db-logs` (`level`, `since` in hours, `q` full-text, `limit`).

```sql
CREATE TABLE logs (
    id BIGSERIAL PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL DEFAULT now(),
    level TEXT NOT NULL,      -- WARNING | ERROR
    service TEXT NOT NULL,    -- Python logger name, e.g. "dashboard.api"
    message TEXT NOT NULL,
    context TEXT              -- formatted record incl. traceback, if any
);
```

## Retention

Rows older than `LOG_RETENTION_DAYS` (default **30**, set in `.env`) are
deleted once an hour — without a limit `db-data` would grow without bound.
Change it any time, no restart needed beyond the next hourly run picking up
the new value.

## Works without a database, on purpose

Nothing here requires `db` to exist:

- **No `db` service at all** (removed from `docker-compose.yml`, see
  `docs/PROJECT-TERMINAL.md`): `api` cannot resolve the hostname, logs that
  once and keeps working — logging just stays stdout-only, `GET /db-logs`
  answers `{"available": false, "bugs": []}`.
- **`db` not up yet** (a fresh `docker compose up -d` starts services in
  parallel, Postgres' own init takes a few seconds): `api` retries a few
  times at startup, then hourly, and starts writing as soon as it connects —
  no restart needed.
- **`db` was reachable and drops** (restart, network hiccup): the next
  write just fails silently and stdout keeps going; the hourly retry brings
  DB logging back once `db` is reachable again.

None of this ever raises into the code that triggered the log line — a
database problem must never turn into an application problem.

## All containers: the `log-collector` service (0.2.3)

With one of the overlays that give ili access to a container engine
(`docker-compose.hostdocker.yml` or `docker-compose.sandbox.yml`), an extra
service `log-collector` starts. It runs the same image as `api` with a
different command (`python -m app.log_collector`) and:

- follows the stdout/stderr of **every running container** through the Docker
  API (`DOCKER_HOST`; Podman's Docker-compatible socket works the same way),
- subscribes to Docker `start` events, so **containers started later** — a new
  project container, a restarted service — are picked up within a second,
  without any change to that container (no logging driver, no sidecar),
- re-checks the container list every 60 s as a safety net for missed events,
- keeps only error blocks: the same patterns as the on-demand log scanner
  (`log_scanner.py`), multi-line Python tracebacks become one row whose
  headline is the final `XyzError: …` line,
- writes them into `logs` with `source = 'container'`, `service` = container
  name and `ts` = **the time the container printed the line**, not the
  ingest time — so `bugs.html` can put bugs of different containers on one
  timeline.

In `bugs.html`, **Ansicht → 🕒 Zeitachse** shows every entry of all sources
individually, newest first, instead of grouped by frequency — the view for
"what failed right before this".

### Which containers are covered

| Overlay | Sees |
|---|---|
| `docker-compose.hostdocker.yml` | every container on the host engine — ili's own (`web`, `db`, `terminal`, `automat`) and all project containers |
| `docker-compose.sandbox.yml` | the project containers **inside** the sandbox. ili's own services run on the outer engine and are not visible from there (inherent to Docker-in-Docker) |
| base stack only | no collector (no engine access) — `api`'s own handler as before |

`api` is skipped on purpose: its WARNING/ERROR records already arrive through
the logging handler above and would otherwise show twice. The collector does
not read itself either. More names can be skipped with `LOG_COLLECTOR_SKIP`.

### Restart without duplicates

The collector remembers, per container, the timestamp of the last log line it
**read** (table `log_collector_cursor`, saved every 10 s). After a restart it
continues from there. Podman prints whole seconds only, which is why the
cursor is the last line read and not `max(ts)` of the stored errors — the
latter would re-read the tail of a traceback.

On the very first contact with a container it reads back
`LOG_COLLECTOR_BACKFILL_HOURS` (default 24) so existing bugs show up
immediately.

### Settings (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `LOG_COLLECTOR_BACKFILL_HOURS` | 24 | hours read back on first contact with a container |
| `LOG_COLLECTOR_MAX_PER_MINUTE` | 30 | stored error blocks per container and minute; the rest is counted and stored as one summary row (a crash loop must not flood the table) |
| `LOG_COLLECTOR_SKIP` | — | extra container/service names to ignore, comma-separated |

Retention (`LOG_RETENTION_DAYS`) applies to collector rows as well; `api`
runs the cleanup.

### Health and failures

Same rule as for the handler: nothing here may crash-loop. An unreachable
engine or database is logged, retried with back-off, and the collector carries
on. A heartbeat file is touched every 10 s; the compose `healthcheck` fails
when it is older than 2 minutes, so a stuck collector shows as `unhealthy`
instead of a misleading "Up".

All follower threads hand their rows to one queue with a single database
writer, so the first-start backfill of many containers needs one connection,
not one per container. While the database is unreachable the queue buffers up
to 5000 rows; beyond that rows are dropped and the count is logged — the same
best-effort rule as the handler: a database outage costs log rows, never the
stack.

```bash
docker compose logs -f log-collector     # what it follows, what it stores
```

## What is not (yet) covered

- Containers that exit **and are removed** within about a second
  (`docker run --rm` one-shots) can be gone before their log is read.
- Without an engine overlay only `api`'s own logging feeds the table.
- `GET /db-logs` supports a full-text/time-range query already (`q`, `since`)
  for scripting; `bugs.html` uses it for the list and the timeline view.
