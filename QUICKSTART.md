# ili Dashboard — Quickstart

**Migrating from an older installation?** See [MIGRATION-v0.2.md](MIGRATION-v0.2.md) — the repository moved to `intelligent-life-interface/ili` on 25 Sep 2026. Your boards and login are safe; only the code changes location.

Welcome! **ili** is a lightweight, self-hosted Kanban dashboard for organizing projects, tasks, and ideas. This container gets you up and running in minutes.

## Prerequisites

- **Docker Compose** or **podman-compose** (`podman compose` also works on recent Podman)
- A couple of minutes

**Where to run it — ideally on a machine of its own.** ili is not a passive web
app: the project terminal is full shell access, and Claude acts inside it
autonomously (the Kanban automat works on cards while you are away). Upcoming
features let projects start their own containers. Everything ili can do, it can
do to the machine it runs on — so give it a dedicated one: an old laptop, a
mini PC, a Raspberry Pi 4/5 (arm64 images are provided), a small VM or a cheap
VPS. Your daily workstation works for a first look, but is not where ili should
live long-term.

**Very old `podman-compose` (seen: a Debian package reporting `0.0.1`) does not
substitute `${VAR}` placeholders in `docker-compose.yml` at all — it passes the
literal text through.** Terminal login (`TERMINAL_USER`/`TERMINAL_PASSWORD`) is
unaffected: it is read from `.env` directly via `env_file`, not `${}` syntax. But
anything that still relies on substitution — most notably pinning a registry
image with `ILI_VERSION` in `.env` (see below) — breaks: the tool tries to pull
an image whose tag is the literal text `${ILI_VERSION:-latest}` and fails. If
`docker compose pull` or `up` reports an image tag that literally contains `${`,
upgrade to `podman-compose >= 1.0` / `podman compose`, or edit the `image:`
lines in `docker-compose.yml` by hand.

**Podman users, one extra package:** the frontend reaches the backend by its
service name, which needs container DNS. Docker has that built in; Podman needs
`netavark` + `aardvark-dns`. On Debian 12 they are *not* pulled in by
`apt install podman` — without them the dashboard stays empty:

```bash
sudo apt install netavark aardvark-dns    # plus iptables, if your system lacks it
```

Symptom when it is missing: `docker compose logs web | grep ili-setup` reports
`api:8798 did not answer`.

## Why two containers?

The FastAPI backend (`api`) only serves the JSON API. The static frontend
(`html/`) is served by a small nginx (`web`) that also proxies API calls to
`api`. **Running only the `api` container gives you a working JSON backend
but no browser UI** — always use `docker compose up`, not a bare `docker run`.

A third container, `db`, runs PostgreSQL. It is mainly a building block for
the projects you build in the project terminal, reachable there as host `db`,
port 5432 — ili's own boards stay JSON files either way. `api` does use it for
one thing: mirroring its own WARNING/ERROR log lines into a `logs` table so
`bugs.html` has real data (see [docs/LOGGING.md](docs/LOGGING.md)); without
`db` that just falls back to stdout-only logging. Credentials live in `.env`
(`POSTGRES_*`); change the password before storing anything real. If you do
not want it, delete the `db` service and the `db-data` volume from
`docker-compose.yml`. Details:
[docs/PROJECT-TERMINAL.md](docs/PROJECT-TERMINAL.md#a-database-for-your-projects).

## Quick Start

### 1. Prepare a Config File

```bash
cp .env.example .env
# Edit .env if you want to change DASHBOARD_DOMAIN or other settings
# (Optional: all defaults work out of the box)
```

### 2. Start the Stack

```bash
docker compose -f docker-compose.yml -f docker-compose.terminal.yml up -d --build
# or: podman-compose -f docker-compose.yml -f docker-compose.terminal.yml up -d
# (the terminal overlay is part of the standard start: it carries the Claude
#  bridge and the Kanban automat — without it new projects stay empty templates)
```

This builds the `api` image (`Containerfile`) and the `web` image
(`Containerfile.web`, nginx with the frontend baked in) and starts both. First
build takes a minute; subsequent starts are instant.

### Alternative: install from the registry (no clone, no build)

Prebuilt images for `linux/amd64` and `linux/arm64` (Apple Silicon, Raspberry Pi)
live on GitHub Container Registry — `ghcr.io/intelligent-life-interface/ili` (api), `ghcr.io/intelligent-life-interface/ili-web`
(web), `ghcr.io/intelligent-life-interface/ili-terminal` (optional terminal) — and as a mirror on Docker Hub
(`toa1984/ili`, `toa1984/ili-web`, `toa1984/ili-terminal`). Both are public, no login
needed; the commands below use ghcr.io, swap in `toa1984/ili` if you prefer Docker Hub.

The api image carries its own compose files — let it write them (`init`), then start.

**macOS / Linux (Docker Desktop, Docker Engine, OrbStack) — bash/zsh:**

```bash
mkdir -p ~/ili && cd ~/ili
docker run --rm --pull always -v "$PWD":/out ghcr.io/intelligent-life-interface/ili init
printf 'TERMINAL_USER=me\nTERMINAL_PASSWORD=change-me\n' >> .env      # optional, see step 4
docker compose -f docker-compose.yml -f docker-compose.terminal.yml up -d   # no --build
```

**Windows (Docker Desktop) — PowerShell:**

```powershell
New-Item -ItemType Directory -Force ~/ili | Out-Null; cd ~/ili
docker run --rm --pull always -v "${PWD}:/out" ghcr.io/intelligent-life-interface/ili init
Add-Content -Path .env -Value "TERMINAL_USER=me`nTERMINAL_PASSWORD=change-me" -Encoding utf8   # optional
docker compose -f docker-compose.yml -f docker-compose.terminal.yml up -d
```

Two PowerShell traps: the mount must be quoted as `"${PWD}:/out"` — `"$PWD":/out`
splits the argument and Docker answers `invalid reference format`; and always append
to `.env` with `Add-Content -Encoding utf8` — `echo >> .env` writes UTF-16 in
Windows PowerShell 5 and Compose then cannot read the file.

**Linux with Podman (rootless):**

```bash
mkdir -p ~/ili && cd ~/ili
podman run --rm --pull always -v "$PWD":/out:Z ghcr.io/intelligent-life-interface/ili init
podman-compose -f docker-compose.yml -f docker-compose.terminal.yml up -d
```

`:Z` relabels the folder on SELinux hosts; harmless elsewhere. Podman needs
`netavark` + `aardvark-dns` for container DNS (see Prerequisites).

**All platforms:** open <http://localhost:8080> after ~30 s. Leave the terminal file
out (`docker compose up -d` with only `docker-compose.yml`) if you do not want the
browser terminal. `--pull always` matters: without it an older `latest` already on
your machine is used silently (its entrypoint then fails with `exec: init: not found`).

`init` writes `docker-compose.yml`, `docker-compose.terminal.yml`,
`docker-compose.lan.yml`, `docker-compose.sandbox.yml`, `docker-compose.hostdocker.yml`,
`deploy/gateway/nginx.conf`, `deploy/gateway/10-generate-streams.sh` and `.env` (from
`.env.example`; an existing `.env` is never touched). Other subcommands print a single
file instead: `... compose`, `... compose-terminal`, `... compose-lan`,
`... compose-sandbox`, `... compose-hostdocker`, `... env`, `... help`.

Pin a version with `ILI_VERSION=0.2.0` in `.env` (default `latest`).
Only published versions can be pinned — the 0.1 line was removed from both
registries on 21.09.2026, so a `.env` still pinning a `0.1.x` fails on pull. Updates:
`docker compose pull && docker compose up -d` — rerun `init` after a release to pick
up compose changes (your `.env` stays).

### 3. Access the Dashboard

Open your browser and go to:
- **http://localhost:8080**

Port 8080 is the default because a rootless Docker or Podman user cannot bind
ports below 1024. Change it with `ILI_PORT` in `.env`.

That's it! You're running ili.

### 4. Optional: the project terminal

Each board can open a real shell in the browser, with its own persistent tmux
session and Claude Code inside. It is **not started by default**, because a
browser terminal is full shell access:

```bash
docker compose -f docker-compose.yml -f docker-compose.terminal.yml up -d --build
docker compose logs web | grep ili-setup   # prints the terminal password
```

**Already had the stack running?** `web` picks up the new `terminal` container on
its own within a few seconds — no restart needed (details:
[Troubleshooting](#project-terminal-projterm-returns-503)).

Tired of typing both files? Remember the file list once, then plain `up`/`down`/
`logs` commands include the terminal:

```bash
# Docker Compose: put it in .env (the separator line makes it work on Windows too,
# where Compose expects `;` between files by default)
echo 'COMPOSE_PATH_SEPARATOR=:' >> .env
echo 'COMPOSE_FILE=docker-compose.yml:docker-compose.terminal.yml' >> .env

# podman-compose: it does not read COMPOSE_FILE from .env — export it in your shell
export COMPOSE_FILE=docker-compose.yml:docker-compose.terminal.yml
```

Signing in to Claude takes one extra step, because the container has no browser:
open a board terminal, copy the URL it prints, sign in with your own browser and
paste the code back. Prefer not to log in interactively? Put `ANTHROPIC_API_KEY`
or `CLAUDE_CODE_OAUTH_TOKEN` into `.env` instead.

Full details, including where your project code lives: **[docs/PROJECT-TERMINAL.md](docs/PROJECT-TERMINAL.md)**.

## What You Get

- **Kanban Boards** — organize projects and tasks
- **A guided setup** — a fresh install ships a `Einrichtung` project whose cards
  walk you through data, address, backups, AI and git; the options are decision
  cards with answer buttons, so you pick and your AI implements
- **Project Terminal** (optional) — browser shell with Claude Code per board
- **Responsive Design** — works on desktop, tablet, mobile
- **Zero External Dependencies** — runs locally, no cloud sync
- **Browser-based** — no installation needed for end users

## Configuration

All settings are in `.env` (see `.env.example` for the full, commented list):

| Variable | Default | Purpose |
|---|---|---|
| `DASHBOARD_PORT` | 8798 | Container-internal API port |
| `DASHBOARD_DOMAIN` | `home.arpa` | Domain used for generated links (nav, terminal, …) |
| `ANTHROPIC_API_KEY` | unset | Optional — enables Claude-based AI features |
| `CLAUDE_CODE_OAUTH_TOKEN` | unset | Optional — subscription token from `claude setup-token` |
| `OLLAMA_URL` | unset | Optional — enables local Ollama AI features |
| `TERMINAL_USER` / `TERMINAL_PASSWORD` | `ili` / generated | Login for the project terminal route |
| `ILI_PROJECTS_DIR` | `./projects` | Where the terminal keeps project code |

Without any AI key/URL set, all core Kanban functionality works normally —
only the AI-assisted features stay disabled.

## Troubleshooting

### Which version is installed?

Three ways, from the easiest to the one that still works when nothing else does:

1. **In ili:** the version sits next to the logo in the navigation, on every page.
   Hover over it for the commit and the build date. A small `↑` means a newer
   release is out; clicking it opens the release notes of exactly your version.
2. **From a shell, with the stack running:**
   ```bash
   curl -s http://localhost:8080/api/version
   ```
3. **Without the web interface** — for when the page does not load at all. Every
   ili image carries its version as a label, so this answers even while `web` or
   `api` is down, as long as the container exists:
   ```bash
   docker inspect ili-web --format '{{index .Config.Labels "org.opencontainers.image.version"}}'
   ```
   The same works for `ili-api` and `ili-terminal`; `org.opencontainers.image.revision`
   gives the commit, `org.opencontainers.image.created` the build time.

   `docker compose images` does **not** answer the question: it shows the tag you
   pulled, and for a normal install that is `latest`, not a version number.

   The api container also names its version on start (0.1.19 and later):
   `docker compose logs api | grep "starting"`.

   All methods, including self-built images and the update check:
   [docs/VERSION.md](docs/VERSION.md).

### Containers Won't Start
```bash
docker compose logs api
docker compose logs web
```

### Port Already in Use
Set `ILI_PORT` in `.env` to a free port, then `docker compose up -d` again. The
`api` service publishes no host port at all — the frontend reaches it inside the
compose network.

### `/` shows raw JSON instead of the dashboard
You started only the `api` container. Run `docker compose up -d` (both
services), not `docker run` against the API image alone.

### Project terminal (`/projterm/`) returns 503

`web`'s reverse proxy re-resolves the terminal upstream on every request (a
`resolver` directive + variable, not a static `proxy_pass`), so it self-heals
within about 10 seconds of the `terminal` container existing — no restart of
`web` needed, even if `web` was already running when you added the terminal
overlay (fixed 27.09.2026; before that a restart was required). If it is still
503 after that:

- The terminal overlay was never started at all:
  `docker compose -f docker-compose.yml -f docker-compose.terminal.yml up -d`
- `web` itself has no route to any resolver (rare — check
  `docker compose logs web | grep ili-setup` for a `WARN: no resolver` line).
  Restarting `web` after fixing the DNS/network setup is required in that case.

### Reset Everything
```bash
docker compose down -v   # removes containers AND the boards/data volumes
docker compose up -d     # start fresh
```

## Optional: SSH access to the project terminal

Off by default. For scripted access, `scp`/`rsync` or an SSH-capable editor —
instead of the browser terminal, whose password is regenerated on every start.

**Short way — one command** (run it in the folder with your `docker-compose.yml`; it
creates `ssh/authorized_keys`, extends `COMPOSE_FILE` in `.env` and sets
`SSH_BIND`/`SSH_PORT`, and can safely be run twice):

```bash
docker run --rm -v "$PWD":/out ghcr.io/intelligent-life-interface/ili ssh-setup "$(cat ~/.ssh/id_ed25519.pub)"
docker compose up -d
ssh -p 2222 ili@127.0.0.1
```

```powershell
# Windows PowerShell — the script cleans the BOM/UTF-16 that PowerShell adds
Get-Content $HOME\.ssh\id_ed25519.pub | docker run --rm -i -v "${PWD}:/out" ghcr.io/intelligent-life-interface/ili ssh-setup
docker compose up -d
```

Only the **public** key (`.pub`) is accepted — a private key is refused. Add
`--bind lan` for LAN access (see the warning below), `--port N` for another port,
`ssh-setup --help` for the rest. Podman: `-v "$PWD":/out:Z`, and start with the three
`-f` files (podman-compose ignores `COMPOSE_FILE`).

**By hand** (what the command above does):

```bash
mkdir -p ssh
cat ~/.ssh/id_ed25519.pub >> ssh/authorized_keys      # PUBLIC key; ssh-keygen -t ed25519 if you have none
docker compose -f docker-compose.yml -f docker-compose.terminal.yml \
               -f docker-compose.ssh.yml up -d
ssh -p 2222 ili@127.0.0.1
```

You land as the user `ili`; the project folders belong to the container's root,
so writing to them goes through `sudo` (passwordless):

```bash
ssh -p 2222 -t ili@127.0.0.1 sudo -i          # interactive work, incl. `claude`
rsync -a --no-owner --no-group -e 'ssh -p 2222' --rsync-path='sudo rsync' \
      ./my-project/ ili@127.0.0.1:/projects/my-project/
```

Key login only — no password, no root login — and the port listens on
`127.0.0.1`, i.e. on the ili machine itself. **This is a shell with your project
files and passwordless sudo; together with the socket-mount overlay it is root on
the host.** Guard the private key accordingly, and read
[docs/PROJECT-TERMINAL.md](docs/PROJECT-TERMINAL.md) before putting the port on
your LAN with `SSH_BIND=0.0.0.0`.

## Advanced: Project Containers on Windows/Docker Desktop

If you want to run Docker containers from within project terminals on Windows/Docker Desktop, a few extra settings are needed:

**Check first, then configure:** the settings page (⚙️ KI-Settings → 🐳 Docker) shows
whether the AI can reach a container engine, which overlay is active and the exact
commands for the two overlays below. It also offers a third way that needs **no
restart**: point ili at a remote daemon over TCP — on Docker Desktop enable
*Settings → General → "Expose daemon on tcp://localhost:2375 without TLS"* and enter
`tcp://host.docker.internal:2375`. Only for a daemon on the same machine; anything
reachable from the LAN must use TLS (2376). Once an engine is reachable, the AI gets
its container instructions automatically (`/projects/CLAUDE.md`).

### Socket Mount (Recommended for Windows)

Socket mount gives project terminals direct access to the host Docker daemon via `/var/run/docker.sock` (which Docker Desktop maps from WSL2).

**Ports:** each board gets a fixed host port from the range 8100–8119 (stable across restarts). ili shows it under ⚙️ KI-Settings → 🐳 Docker → „🔌 Reservierte Ports für Projekte“ and in `/projects/CLAUDE.md`; use that number on the left side of `ports:` (e.g. `"<your port>:80"`).

**1. Set up .env:**
```bash
DOCKER_SOCKET=/var/run/docker.sock
PROJECTS_HOST_DIR=C:\Users\your_username\ili
```

**2. Start the stack with the socket mount overlay:**
```powershell
docker compose -f docker-compose.yml -f docker-compose.terminal.yml `
  -f docker-compose.hostdocker.yml up -d
```

**3. Open a project terminal and build your container:**
```bash
# In the project terminal (http://<your-host>:8080 → Terminal)
cd /projects/myrouter
mkdir -p config
cat > docker-compose.yml << 'EOF'
version: '3.8'
services:
  myservice:
    image: my-image:latest
    ports:
      - "8100:80"
EOF
docker compose up -d
```

### Limitations on Docker Desktop

- **No ipvlan/macvlan:** Containers cannot have their own LAN IP; use port mappings instead
- **Port 53 (DNS) often taken:** Hyper-V DNS may reserve it; use a different port (e.g., 5353) if you need DNS services
- **Active user required:** Containers stop when Windows sleeps, logs out, or updates
- **WireGuard doesn't work:** Only standard networking (ports) is available

### Troubleshooting Project Containers

```bash
# Check if socket mount is working:
docker ps   # should list host containers, not empty

# View project container logs:
docker logs myservice-name

# If `docker` command is not found in the terminal:
# → make sure -f docker-compose.hostdocker.yml is included in the up command

# "stat .../docker-compose.terminal.yml: no such file or directory" when running
# `docker compose up` inside your own project folder:
# → the terminal already unsets the inherited COMPOSE_FILE for you on newer
#   versions; on older ones run `unset COMPOSE_FILE` first, then use your own
#   `-f docker-compose.yml` explicitly.
```

More details: see **[docs/PROJECT-TERMINAL.md](docs/PROJECT-TERMINAL.md)**.

## Updating to a Newer Version

```bash
git pull
docker compose build          # rebuild the api image with the new code
docker compose down           # existing containers would keep the old image
docker compose up -d
```

With the project terminal, add both files to every command (or set `COMPOSE_FILE`
as shown above):

```bash
CF="-f docker-compose.yml -f docker-compose.terminal.yml"
git pull && docker compose $CF build && docker compose $CF down && docker compose $CF up -d
```

Docker Compose users can shorten this to `up -d --build`. **podman-compose cannot**:
it ignores `--build` on `up` and keeps existing containers on the old image, so
`git pull` would appear to change nothing. The four steps above work on both.

**If you installed from the registry** (without cloning the source), update with:

```bash
docker compose pull
docker compose up -d
```

This pulls the new images and restarts the containers. Your boards, data, and
settings in `.env` stay untouched — only the images are replaced.

### Automatic Updates (Dashboard Button)

If you cloned the source (not the registry install), the dashboard footer shows
a "⚡ Jetzt updaten" button once a newer version is available. Clicking it writes
a marker file that a host-side systemd timer picks up to run the four steps
above automatically — no need to SSH in and type `git pull` yourself.

One-time setup on the host:

```bash
bash ./install-update-timer.sh
```

This installs and enables `ili-update.path` + `ili-update.service` as systemd
user units. Check status with `systemctl --user status ili-update.path` and
watch logs with `journalctl --user -u ili-update -f`. Uninstall instructions are
printed at the end of the install script.

That is the whole update. Afterwards the footer of the start page shows the new
version; `curl http://localhost:8080/api/version` prints it as JSON (version,
commit, build date, channel). Set `ILI_UPDATE_CHANNEL=beta` in `.env` to follow
pre-releases (`vX.Y.Z-beta.N`) instead of tagged releases only.

Everything of yours stays where it is:

| Yours | Where it lives | Survives an update |
|---|---|---|
| Boards and cards | volume `ili_dashboard-boards` | yes |
| App data | volume `ili_dashboard-data` | yes |
| Claude login of the terminal | volume `ili_terminal-home` | yes |
| Your settings | `.env` (git-ignored) | yes — `git pull` never touches it |
| Project code | `./projects`, or wherever `ILI_PROJECTS_DIR` points | yes — git-ignored |

Two things worth knowing:

- **Keep real project code outside the clone.** `./projects` works, but it lives
  inside the git working tree. Set `ILI_PROJECTS_DIR=/somewhere/else` in `.env` and
  a `git clean` or a fresh clone can never touch your code.
- **New settings appear in `.env.example`, not in your `.env`.** After an update,
  compare the two (`diff .env .env.example`) to see what is new.

## Reaching ili by its own address

Three ways, from simple to special. The first one is what we recommend.

### A. The machine's address is ili's address (recommended)

Run ili on a machine of its own (see Prerequisites) and that machine already
has an IP from your router's DHCP — you only need ili to answer on the normal
web port and to have a name:

1. `ILI_PORT=80` in `.env`, then `docker compose up -d`. Rootless Docker/Podman
   cannot bind ports below 1024 by default; allow it once on the host:
   ```bash
   echo 'net.ipv4.ip_unprivileged_port_start=80' | sudo tee /etc/sysctl.d/80-ili.conf
   sudo sysctl --system
   ```
2. A name instead of an IP: name the machine and install mDNS on the host
   (`sudo apt install avahi-daemon` on Debian/Ubuntu/Raspberry Pi OS; macOS and
   Windows resolve `.local` names out of the box). Then `http://<hostname>.local/`
   works from every device in your LAN — no DNS, no router config.

Works with Docker and Podman, wired or Wi-Fi, on every OS.

### B. A separate IP for the web container (macvlan, static)

⚠️ **EXPERIMENTAL** — Partly tested on a Linux VM (Hyper-V, rootful Podman 4.9.3, `eth0` as parent):

- ✅ The macvlan network is created on `eth0`; the web container gets the static `LAN_IP`.
- ✅ Web on the macvlan address answers (HTTP 200, index page), and the `/api` proxy works
  (`/api/health` and `/api/version` return 200) — tested from a second container on the same macvlan network.
- ✅ The host itself cannot reach the macvlan address (expected kernel restriction).
- ❌ `eth1` as parent fails: `Device or resource busy` (kernel refuses the macvlan on that vmbus NIC; cause not found).
- ❌ Outbound traffic from the container does not leave the VM: ping to the gateway gets no reply and no ARP
  frames from the macvlan MAC appear on the parent NIC. This points to the Hyper-V vSwitch dropping the extra MAC
  (usual fix: enable *MAC address spoofing* on the VM's network adapter). Not verified yet.
- ⏳ Not tested: reachability from a real second device (phone/computer) and real DHCP (section C).

Use at your own discretion and report any issues you encounter.

For a shared Linux box where ili should appear as its own device in the LAN.
Docker has **no DHCP client for containers** — the address is static; pick one
outside the router's DHCP range (or reserve it there).

1. In `.env`: `LAN_PARENT` (wired interface, e.g. `eth0`), `LAN_SUBNET`,
   `LAN_GATEWAY`, `LAN_IP`.
2. Add the overlay: `COMPOSE_FILE=docker-compose.yml:docker-compose.terminal.yml:docker-compose.lan.yml`
   (or pass all three `-f`), then `docker compose up -d`.

Limits (Docker / Linux kernel, not ili): Linux only — Docker Desktop on macOS
and Windows does not support macvlan. **The ili machine itself cannot reach
the macvlan address** — every other device can, so test from a phone or a
second computer. Wi-Fi as parent interface usually fails (one MAC per
association). The web container stays on the default network as well; that is
how it reaches the api container — keep both.

### C. Real DHCP with Podman (root)

Podman can let the container ask your DHCP server itself — with `netavark` ≥ 1.6
/ Podman ≥ 4.5, and **only as root** (rootless Podman has no access to the host
interfaces, with or without DHCP):

```bash
sudo systemctl enable --now netavark-dhcp-proxy.socket
sudo podman network create -d macvlan -o parent=eth0 --ipam-driver=dhcp ili-lan
```

Then use an overlay that attaches `web` to that external network **without** a
fixed address (the DHCP server assigns it):

```yaml
services:
  web:
    networks:
      default: {}
      lan: {}
networks:
  lan:
    external: true
    name: ili-lan
```

Because the network is root-owned, the whole stack runs as root then
(`sudo podman-compose …`). The kernel restriction from B applies here too.

## Data Persistence

Data lives in named volumes, prefixed with the compose project name `ili`
(fixed in `docker-compose.yml`, so renaming the folder does not orphan your
boards):

```bash
docker volume ls | grep ili_
```

To back up your boards:
```bash
docker run --rm -v ili_dashboard-boards:/data -v $(pwd):/backup \
  alpine tar czf /backup/ili-boards-backup.tar.gz -C /data .
```

`docker compose down` keeps the volumes; only `down -v` deletes them.

## Next Steps

A fresh installation starts with three projects — nothing is empty:

1. **👋 Willkommen** — the method in a handful of cards (a board is a project,
   who does what, decisions as cards)
2. **🔧 Einrichtung** — five sub-projects that configure your instance: data and
   database, address and external access, backups/updates/logs, AI connection,
   git and contributions. Cards marked 🟡 ENTSCHEIDUNG carry answer buttons —
   choose the variant you want, then let your AI implement it in that
   sub-project's terminal. Skip whatever you do not need.
3. **💡 Ideen** — tools that ship as ideas rather than code, ready to be built

Then: **➕ Neues Projekt** for your own work, and delete the starter boards once
they have served their purpose.

**To understand the methodology** — how boards work, adoption paths (use as-is vs.
custom structure), decision cards, and ownership roles — see **[docs/METHODIK.md](docs/METHODIK.md)**
(German, practical guide with examples).

## More Information

- **Privacy**: No tracking, all data stored locally
- **License**: AGPL-3.0

---

**Enjoy ili!** 🚀
