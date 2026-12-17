## ili 0.2.3

All bugs in one place: the errors of every container now land in the same
`logs` table, and the bug view can show them on one timeline.

### Bugs of all containers, collected automatically

Until now `bugs.html` only knew the errors of ili's own `api` service. A new
service, `log-collector`, starts with the engine overlays
(`docker-compose.hostdocker.yml`, `docker-compose.sandbox.yml`). It follows
the output of every running container through the Docker API and stores
error blocks — a Python traceback becomes one entry — with the container name
and the time the container printed them.

Nothing has to be configured per container. Containers that already run are
picked up when the collector starts (the last 24 hours are read back once),
and every container started later — a new project container, a restarted
service — is followed within a second via Docker events. Works with Podman's
Docker-compatible socket as well.

With the host-socket overlay that covers ili's own services and all project
containers. In the sandbox overlay the collector sees the project containers
inside the sandbox; ili's own services run outside of it.

A restart of the collector does not store anything twice: it remembers per
container the last line it read. A container stuck in a crash loop is capped
at 30 stored errors per minute, the rest is counted in one summary entry.

Settings: `LOG_COLLECTOR_BACKFILL_HOURS`, `LOG_COLLECTOR_MAX_PER_MINUTE`,
`LOG_COLLECTOR_SKIP` in `.env`. Details: `docs/LOGGING.md`.

### Timeline view in the bug list

`bugs.html` has a new switch **Ansicht: Häufigkeit / 🕒 Zeitachse**. The
timeline lists every entry from all sources individually, newest first —
useful to see what failed in another container right before an error.

### Also in this release

- **GitHub project sync:** `/api/projects/github/sync` is no longer a 501 stub.
  It clones on first sync and updates with fast-forward pulls only — no merge
  conflicts, nothing local is overwritten.
- **Project goals:** a project head can carry a goal with success criteria and
  an obstacle, with an AI suggestion in the inline editor.
- **Theme colours for sub-projects:** one theme→colour scheme for tabs, the
  sub-project list, roll-up and sub-cards (`GET /themes`).
- **Automat panel "parked cards":** `automat.html` lists the cards the automat
  has parked (`GET /api/automat/blocked-cards`).
- **Questions page:** stale questions get an age badge and can be discarded;
  long question texts fold in and out.
- **Project terminal:** a terminal could attach to another project's tmux
  session whose name started the same way (prefix match) — every tmux target
  now matches the session name exactly. The inherited `COMPOSE_FILE` of the
  ili stack no longer leaks into project terminals and breaks
  `docker compose up` in a project folder.
- **AI search** is off by default (`KI_SEARCH_ENABLED`) and then answers with
  a clear "disabled" message plus the tag search, instead of error logs.
- **Image fixes:** `jobs/` is part of the image again (the sync endpoint would
  have failed with 500), and `git` stays in the runtime image.
- **Releases** now wait for a required reviewer in the `release` environment.

### Update from the dashboard

The update banner has a new button **⚡ Jetzt updaten**. It writes a request
marker (`POST /api/update/request`); a systemd user path unit on the host sees
it and runs `ili-update.sh`. Install the host side once with
`install-update-timer.sh` — details in `QUICKSTART.md` under
"Automatic Updates (Dashboard Button)". Without the host units the button
changes nothing.

### Automatic bug reports carry less

Automatic issue reports go to a public repository without a preview, so they
now only carry what is needed to locate a bug: the route template instead of
the concrete path (no board names or ids), masked literals, paths, URL slugs
and long numbers in messages, and the source line of each frame instead.
Manually exported titles pass the same filter. Test instances can send
reports to another repository with `ILI_GITHUB_ISSUES_REPO` (default stays
`intelligent-life-interface/ili`).

### Security

- **Terminal image:** docker compose plugin 5.5.1 → 5.8.1 (containerd, compress, Go stdlib and
  `x/net` CVEs).
- **Package pages** on ghcr now show the image description (set as an index
  annotation for the multi-arch images).

### Upgrade notes

- The `logs` table gets a `source` column and a new table
  `log_collector_cursor`; both are created automatically on start, existing
  rows stay (`source = 'api'`).
- New Python dependency `docker` (Docker SDK) in the image.
- `docker-compose.yml` mounts `./updates` into the api (`ILI_UPDATES_DIR`)
  for the update button.
- To get the collector, start with one of the engine overlays, e.g.
  `docker compose -f docker-compose.yml -f docker-compose.terminal.yml -f docker-compose.hostdocker.yml up -d`.
