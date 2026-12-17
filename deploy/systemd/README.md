# deploy/systemd/

Optional systemd-User-Units für zwei Szenarien:

## 1. Dashboard Update Timer (für Docker/Podman Compose + Host Updates)

Diese Units ermöglichen automatische ili-Updates, wenn Nutzer im Dashboard
den Button "Jetzt updaten" drücken:

- `ili-update.path` — Path-Unit, die auf die Update-Request-Datei wartet
- `ili-update.service` — Service, der `ili-update.sh` aufruft

**Installation:**
```bash
cd ~/ili  # Das geklonte ili-Repository
bash ./install-update-timer.sh
```

Das Skript ersetzt die Pfad-Platzhalter automatisch und registriert die Units.
Danach verfügbar: systemctl --user status ili-update.path

Für Details siehe `../../install-update-timer.sh` oder `../../QUICKSTART.md#automatic-updates-dashboard-button`.

---

## 2. Bare-Metal-Betrieb (ohne Compose, FastAPI direkt)

Für wer ili explizit ohne Container betreiben möchte:

- `dashboard-api.service` — startet das FastAPI-Backend direkt via `venv`.
- `dashboard-runner.service` — Webhook-Runner (z.B. für n8n-Trigger).

Beide nutzen `%h` (systemd-Kurzform für das Home-Verzeichnis des Units) statt fest
codierter Pfade — vor dem Kopieren nur `WorkingDirectory`/`ExecStart` an den eigenen
Installationsort anpassen, falls abweichend von `~/containers/dashboard`.

```bash
cp deploy/systemd/<unit> ~/.config/systemd/user/<unit>
systemctl --user daemon-reload
systemctl --user enable --now <unit>
```

Für den Standard-Weg (empfohlen) siehe stattdessen `QUICKSTART.md` (Docker/Podman
Compose) — diese Units sind optional.
