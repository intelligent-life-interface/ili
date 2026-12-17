# Dashboard — Timer-Jobs: Worklog \& Web-Adressen-Generator (Detail-Modul)

> **Tags:** worklog, worklog.md, worklog.timer, git-commits, ai_dev_log, web-adressen, web_adressen_generator, caddyfile, services.html, update-web-adressen.timer, boards-backup, board-archiver, boards_backup, board_archiver
> Ausgelagert aus `~/containers/dashboard/CLAUDE.md` (1:1, unverändert). Kern-Doku + Trigger-Tabelle: `../CLAUDE.md`.

### Boards-Backup (`jobs/boards_backup.py`, 2026-07-24)
Schutz gegen Datenverlust bei `boards/` (233 Boards + `manifest.json`, per `.gitignore` vom Repo ausgeschlossen, bisher nur punktuelle Snapshots via `~/bin/kanban-split/backup.py` vor Split-Läufen). Reines Lesen aus `boards/` — verletzt nicht die "boards/ nie direkt schreiben"-Regel.
- tar.gz-Snapshot der kompletten `boards/` nach `~/backups/dashboard-boards/boards-<timestamp>.tar.gz`.
- Rotation: löscht Archive älter als `BOARDS_BACKUP_ROTATE_DAYS` (Default 14), deckelt danach hart auf `BOARDS_BACKUP_ROTATE_MAX` Stück (Default 30, älteste zuerst).
- Timer `dashboard-boards-backup.timer` (täglich **02:30** nachts, vor `db-snapshot` 03:00 und `bug-fixer` 03:30) → `dashboard-boards-backup.service`.
- Verifiziert: manueller Lauf erzeugt Archiv, `tar -tzf <archiv> | grep manifest.json` trifft.

### Board-Archivierung (`jobs/board_archiver.py`, 2026-07-24)
Log-lastige Boards (`home-stack-bugs`, `auto-entwicklung-log`, `dev-log`, `dashboard`, …) wachsen monoton — jede Board-Operation schleppt alle erledigten Karten mit. Lagert Karten aus "Erledigt"-Spalten (Erkennung über Titel/ID, deckt alle im Bestand genutzten Varianten ab: `done`/`col_done`/`erledigt`/"Erledigt…"/"…Done") mit einem Datumsfeld älter als `ARCHIVE_DAYS` (Default 90) nach `boards/_archive/<board_id>-done.json` aus (wachsende JSON-Liste, gleiche Konvention wie das bereits bestehende manuelle `boards/_archive/dev-log-erledigt-*.json`).
- Erkannte Datumsfelder (Priorität in dieser Reihenfolge): `done_at`, `done_date`, `updated`, `updatedAt`, `created`, `createdAt` — Unix-Sekunden, Unix-Millisekunden oder ISO-String. **Karten ohne eines dieser Felder bleiben unangetastet** (Grossteil der ~3700 Karten hat keins — bewusst konservativ, kein Fuzzy-Parsing aus Titel/ID).
- Schreibreihenfolge: Karten werden ERST ins Archiv-JSON geschrieben, DANN erst per `repo.update(mutator)` aus dem Live-Board entfernt (via app/storage-Regel) — nichts geht verloren.
- `--dry-run` liefert nur einen Report (Anzahl + älteste Karte je Board), schreibt nichts.
- `ARCHIVE_BLACKLIST` (Env, kommagetrennt) schliesst Boards aus; Default leer.
- Timer `dashboard-board-archiver.timer` (wöchentlich **So 04:15**, zwischen `kanban-split` 04:00 und `kanban-dedup` 04:30, `After=dashboard-boards-backup.service`) → `dashboard-board-archiver.service`.
- Tests: `tests/test_board_archiver.py` (Datumserkennung, Spalten-Erkennung, Archivierung inkl. Read-Modify-Write-Verhalten gegen `tmp_path`-Fixtures — nie gegen Produktiv-`boards/`).
- Verifiziert live gegen Produktivdaten (Board `fotoanalyseideenerstellung`, `--days 10`): 6 Karten korrekt archiviert, Board-JSON kleiner, Karte im Archiv-JSON auffindbar, Dashboard-API liefert das Board danach weiterhin konsistent aus.

### Autodev-Log-Trim (`jobs/autodev_log_trim.py`, 2026-08-06)
Board-Archivierung greift bei `auto-entwicklung-log` nicht (Karten haben kein Datumsfeld, liegen nie in einer "Erledigt"-Spalte) — `automat_lib.autodev_update()` hängt bei jedem Worker-Start/-Ende eine zeitgestempelte Zeile (`— 🤖 <ISO-UTC>: <text>`) an die Kartenbeschreibung, EINE Karte pro Projekt (`autodev-<slug>`), unbegrenzt wachsend. `autodev.html` zeigte bisher den kompletten Verlauf aller Karten.
- Parst die `— 🤖 …`-Zeilen pro Karte, behält nur Einträge der letzten `AUTODEV_TRIM_DAYS` Tage (Default 7) live, hängt den Rest an `boards/_archive/auto-entwicklung-log-lines.json` an (append, gleiche Konvention wie `board_archiver.py`) — nichts geht verloren.
- Schreibreihenfolge: ERST archivieren, DANN Live-Board kürzen (`repo.update(mutator)`).
- `autodev.html` filtert zusätzlich clientseitig auf `MAX_LOG_AGE_DAYS = 7` (Sicherheitsnetz, falls der Trim-Job mal ausfällt).
- Timer `dashboard-autodev-log-trim.timer` (täglich **03:10**, nach `dashboard-boards-backup` 02:30) → `dashboard-autodev-log-trim.service`.
- Verifiziert live: Erstlauf hat 1640 Einträge in 26 Karten archiviert, Board-JSON deutlich kleiner, `autodev.html` zeigt danach nur noch die letzten 7 Tage.

### Worklog-Generator (`worklog.py`, 2026-06-15)
Faktenbasierter Arbeits-Worklog — **keine KI/Ollama**, reiner Faktenbericht (bewusst: sofort, gratis, deterministisch). Kombiniert pro Tag/Projekt:
- **Git-Commits** aller Repos unter `~/containers/*` + `~/Projekte/*` (Ordner mit `.git`; `git log --since/--until` lokaler Tag, `--no-merges`).
- **Claude-Sessions** aus `~/ai_dev_log.jsonl` (Modell + berührte Dateien je Projekt; geschrieben vom `kanban_coding_hook.py` Stop-Hook).

**Projekt-Zuordnung im Hook (Fix 2026-07-11):** `get_project_for_path()` in `kanban_coding_hook.py` leitet das Projekt jetzt **dynamisch aus dem Pfad** ab: Ordnername unter `~/containers/<projekt>/` bzw. `~/Projekte/<projekt>/` = Projekt-ID (gleiche Konvention wie `worklog.py find_repos()` und `recent_service._project_key()`). `project_map.json` enthält nur noch **Overrides** (z.B. abweichende Ordner→Board-Namen, `/srv/homeassistant/config`, `~/.config/systemd/user`→`homeserver`) + den generischen Rest-Fallback. Vorher kannte die Map nur 12 fixe Präfixe — alles unter `~/Projekte/` fiel auf `dev-log`, unbekannte Container auf `homeserver`, wodurch `recent.html` kaum echte Projekte des Tages zeigte. Zusätzlich `is_ignored_path()`: Pfade unter `~/.claude/` (Memory) und `/tmp/` (Scratchpad) werden **gar nicht** geloggt (keine Projektarbeit). Historische Fehlzuordnungen 28.06.–11.07. wurden per Backfill aus den Session-Transcripts (`~/.claude/projects/*/*.jsonl`, `tool_use`-Edits mit vollem Pfad) korrigiert (Backups: `~/ai_dev_log.jsonl.bak-*`), danach `worklog.py --days 14`.

**Auto-Commit-Filter (2026-07-10):** `collect_git_commits` blendet automatische Commits per `AUTO_COMMIT_RE` aus (`Auto-Sync …`, `auto-save (Claude …)`, `Auto-Commit`, `Automatischer Sync/Commit/Backup`). Grund: Der nächtliche Auto-Sync (~02:34) und die auto-save-Commits sind keine echte inhaltliche Arbeit und verfälschten die „**Zuletzt aktiv**"-Anzeige — `project_describer._worklog_activity_map()` nimmt den **jüngsten** Commit-Subject je Projekt als `last_activity`, sodass überall „02:34 Auto-Sync" statt echter Arbeit stand. Die echte Claude-Arbeit bleibt über die Sessions erhalten. **Wichtig:** `project_describer` überschreibt `last_activity` nur, wenn das Projekt (noch) im Worklog vorkommt — Projekte, die *ausschließlich* Auto-Commits hatten (z.B. Fremd-Container `open-webui`), behalten sonst ihren alten Auto-Sync-Wert und müssen einmalig geleert werden (`PATCH :8798/boards/<id> {"last_activity":""}`). Nach Filter-Änderungen die letzten Tage neu generieren (`worklog.py --days N`) → schreibt DB + `worklog.md` per DELETE+INSERT sauber neu.

**„Zuletzt aktiv" — Trennung echte Arbeit / KI-Autopilot (2026-07-17):** Der Betreiber sah in `recent.html` Projekte oben, an denen „nichts gemacht wurde" — die Aktivität stammte von autonomen Kanban-Automat-Workern (Timer alle 5 Min, 18 Boards freigegeben) bzw. Nur-Doku-Edits. Jetzt zwei Spuren: `worklog.py collect_sessions` markiert Sessions als `auto=1`, wenn der Erstprompt im Session-Log (`~/ai_session_logs/<sid>.jsonl`) mit dem Automat-Marker „Du bist ein autonomer Entwickler" beginnt (`_is_auto_session`, gecacht); `worklog_db` hat dafür die Spalte `worklog_sessions.auto` (Migration in `connect()`). `recent_service._worklog_activity_map()` klassifiziert: **work** = interaktive Sessions + Commits (Default-Sortierung, `activity_ts`); **auto** = Automat-Sessions, Commits ≤20 Min neben einer Automat-Session desselben Projekts/Tags (Worker committen unter demselben Git-Benutzer!), Auto-Save-Commits, Nur-Doku-Sessions (`_DOC_FILES`) → Felder `activity_auto_ts/_kind/_subject`. Frontend: Toggle „🤖 KI-Autopilot einbeziehen" (localStorage `recent_include_auto`, sortiert dann nach max beider Spuren), violette `🤖`-Zeile wenn Autopilot-Aktivität neuer als echte Arbeit. Nach der Schema-Änderung: `worklog.py --days 21 --no-md` (Backfill, setzt auto-Flags rückwirkend — ältere Tage ohne Backfill gelten als interaktiv).

**„Zuletzt aktiv" — Aktiv-Spanne (2026-07-13):** `recent.html` (Route `/api/projects/recent`, `recent_service._worklog_activity_map()`) zeigt pro Projekt zusätzlich zur letzten Aktivität die **Spanne des jüngsten aktiven Tages** — `⏱ aktiv HH:MM–HH:MM · Dauer`. Backend liefert dazu `activity_first_ts` (früheste Aktivität AM Tag des jüngsten Zeitpunkts, bewusst nur der jüngste Tag — sonst würde die Dauer über mehrere Tage sinnlos aufgeblasen). Frontend `fmtSpan()` rendert nur, wenn beide Zeitpunkte am selben Tag liegen und >1 min auseinander. Wichtig: Dauer = Zeit zwischen erster und letzter Aktion, kein durchgehendes Arbeiten. Backend-Änderung → `systemctl --user restart dashboard-api.service`; Frontend ist nginx-Mount (nur Hardreload).

**Ablage (beides, idempotent):**
- Fortlaufende **eine** Markdown-Datei `~/ai_session_logs/worklog.md` (neuester Tag oben, je Tag ein Block `<!-- worklog:DATE -->…<!-- /worklog:DATE -->` → Mehrfachlauf ersetzt den Block, dupliziert nicht). Pfad via `WORKLOG_MD_PATH` überschreibbar.
- Eine **Karte pro Tag** auf Board `worklog` (stabile id `worklog-YYYY-MM-DD` → idempotent; Board+Manifest+Kategorie `technik` werden bei Bedarf via `BoardRepository`/`ManifestRepository` angelegt). Markdown-Block steht in der Karten-`description`.

**Trigger:** CLI (`worklog.py [--date YYYY-MM-DD] [--days N] [--no-md] [--no-cards] [--debug]`) **und** `worklog.timer` (täglich 23:40 → `worklog.service`, `--days 1`). Beide oneshot, idempotent. Debug auch via `WORKLOG_DEBUG=1`.

**Gotcha:** Repos ohne Commits (frisches `git init`) liefern `git log` rc=128 — wird still übersprungen (nur Debug-Log). „dev-log"/„homeserver" tauchen als Projekte auf, weil der Coding-Hook nicht zuordenbare Dateien dorthin mappt — das ist die Datenquelle, kein Bug.

### Web-Adressen-Liste auto-generiert (intern & extern, 2026-06-17)
Die beiden Link-Seiten **`web-adressen.html`** (Tabelle intern/extern) und **`services.html`** (Karten) sind nicht mehr von Hand gepflegt, sondern rendern beide aus **`html/web-adressen.json`** (eine Quelle). Hintergrund: beide Listen veralteten ständig (neue Container/Hosts fehlten).
- **Generator `web_adressen_generator.py`** (Dashboard-Root): Quelle der Wahrheit = **`~/containers/caddy/Caddyfile`** — parst aktive (nicht auskommentierte) `<sub>.intranet.yourdomain.example`-Hosts + den Backend-Port aus dem zugehörigen `reverse_proxy …:PORT`; extern „live" = aktiver `<sub>.yourdomain.example`-Block (aktuell nur `home.yourdomain.example` → `gb`). `podman ps` ist nur Port-Fallback. `KNOWN`-Mapping liefert schöne Kategorie/Name pro Sub; Unbekanntes landet in „🆕 Neu erkannt". `SKIP_SUBS` = die alten `terminal1..4`-Redirects. Logging geht nach **stderr** (stdout bleibt für `--dry-run` sauber). JSON wird atomar geschrieben (`0644`, sonst kann der nginx-Container sie nicht ausliefern).
- **Merge/idempotent:** Anzeigename/Kategorie/Port aus der bestehenden JSON bleiben erhalten; verschwundene Hosts → Sektion **`stale`** (im Frontend ganz unten, rot); Subs in **`ignored`** kommen NIE wieder (das ist der „von Hand gelöscht"-Mechanismus).
- **Veraltete löschen:** Router **`app/api/web_adressen.py`** (`prefix=/api/web-adressen`, in `main.py` registriert, in nginx-Regex `api/web-adressen` ergänzt): `POST /delete {sub}` setzt den Sub auf `ignored` + generiert neu; `POST /refresh` baut sofort neu. Frontend zeigt bei jedem stale-Eintrag einen 🗑-Button (mit `confirm`).
- **Timer:** `update-web-adressen.timer` (user) täglich **04:10** → `update-web-adressen.service` ruft den Generator. Idempotent, `Persistent=true`.
- **Nach Änderungen:** Python → `systemctl --user restart dashboard-api.service`; nginx → `podman restart dashboard` (inode-Falle). Frontend ist reines nginx-Mount (live, nur Hardreload); fetch nutzt `?ts=`-Cache-Bust.

### GitHub-Projekt-Sync (`jobs/github_project_sync.py`, Endpoint `POST /api/projects/github/sync`)

Festgelegte Betriebsregeln (aus dem Code abgeleitet, Akzeptanzkriterium der Karte „GitHub-Sync entwerfen"):

- **Konfliktstrategie:** nur `git pull --ff-only`. Divergiert der lokale Stand, bricht der Pull ab (Status `pull_failed`), lokale Änderungen bleiben unberührt, es wird nicht gemergt und nicht überschrieben. Test: `test_sync_repo_pull_conflict_aborts_without_local_change`.
- **Push:** nicht implementiert und nicht angeboten. Der Sync ist reiner Lesezugriff (Clone/Pull).
- **Token-Scope:** `ILI_GITHUB_TOKEN` (Lesezugriff), nicht `GH_ADMIN_TOKEN`. Ohne Token wird nicht geklont (Test: `test_sync_repo_missing_token_does_not_attempt_clone`). Empfohlen: Fine-grained-Token mit „Contents: read" nur auf die verknüpften Repos.
- **Fehlerfälle:** Symlinks und Nicht-Git-Ordner werden übersprungen, ungültige Repo-Namen abgewiesen; Ausnahmen erscheinen als HTTP 500 mit klarer Meldung.
- **Änderung dieser Regeln** (z.B. Push oder Merge) ist eine Designentscheidung und braucht einen eigenen Entscheid.
