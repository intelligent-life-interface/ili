# Migration: Umzug von Toa1984/ili-public zu intelligent-life-interface/ili

**Betrifft:** Nutzer, die ili vor Mitte September 2026 installiert haben und noch auf dem alten Repository `Toa1984/ili-public` laufen.

**Status:** Das neue Repository [`intelligent-life-interface/ili`](https://github.com/intelligent-life-interface/ili) ist seit 25.09.2026 die Heimat von ili. Der Umzug ist vollständig — alle neuen Versionen ab 0.2.1 gibt es nur dort.

---

## Schnellstart: In 2 Schritten auf die neue Version

Wenn du einfach updaten willst, ohne Details zu lesen:

```bash
cd ~/containers/ili     # oder wo deine Installation ist
git remote set-url origin https://github.com/intelligent-life-interface/ili.git
git pull && docker compose pull && docker compose down && docker compose up -d
```

Fertig. Deine Boards und Claude-Login bleiben erhalten (die sind in Volumes), nur der Code kommt von der neuen Adresse.

---

## Was hat sich geändert?

| Was | Alt | Neu |
|---|---|---|
| **GitHub-Repo** | `Toa1984/ili-public` | **`intelligent-life-interface/ili`** |
| **Container-Registry (ghcr)** | `ghcr.io/toa1984/ili{,-web,-terminal}` | **`ghcr.io/intelligent-life-interface/ili{,-web,-terminal}`** |
| **Docker Hub** | `toa1984/ili{,-web,-terminal}` (Mirror) | noch `toa1984/…` (Spiegelung wird geprüft) |
| **Update-Checker** | zeigt auf `Toa1984/ili-public/releases` | zeigt auf `intelligent-life-interface/ili/releases` |
| **Deine lokalen Daten** | (Boards, Terminal-Logins, Projekte) | **Alle bleiben erhalten** ✓ |

**Das Alte Repo:** `Toa1984/ili-public` ist archiviert (schreibgeschützt) — dort entstehen keine neuen Versionen mehr. Es bleibt als Referenz online.

---

## Warum diese Migration?

Das ili-Dashboard wird als Open-Source-Projekt unter einer eigenen GitHub-Organisation `intelligent-life-interface` etabliert — separiert von privaten Entwickler-Konten. Das ist besser für Credibility, Auffindbarkeit und langfristige Wartung.

Nutzer-Daten (Boards, Login-Sessions, Projekte) sind NICHT vom Umzug betroffen — die liegen in Docker-Volumes und Dateien auf deinem System, nicht im Repo.

---

## Schritt-für-Schritt-Anleitung

### 1. Remote neu zeigen (bestehende Installation)

Wenn du schon eine laufende Installation hast:

```bash
cd ~/containers/ili   # oder dein ili-Ordner
git remote -v         # prüfe, wo du aktuell bist
```

Wenn `origin` auf `Toa1984/ili-public` zeigt:

```bash
git remote set-url origin https://github.com/intelligent-life-interface/ili.git
git fetch
```

### 2. Code aktualisieren

```bash
git pull
docker compose pull  # neueste Images ziehen
```

Wenn du aus dem Quelltext baust (`--build`):

```bash
docker compose down
docker compose up -d --build
```

Falls du nur Registry-Images nutzt:

```bash
docker compose down
docker compose up -d
```

### 3. Fertig

Öffne `http://localhost:8080` (oder dein konfigurierter Port). Deine Boards sollten da sein.

---

## Häufige Szenarien

### Szenario 1: Ich installiere ili zum ersten Mal

```bash
git clone https://github.com/intelligent-life-interface/ili.git
cd ili
cp .env.example .env
# Dann: CLAUDE_CODE_OAUTH_TOKEN oder ANTHROPIC_API_KEY eintragen
docker compose pull
docker compose up -d
```

Die Compose-Dateien zeigen bereits auf die richtigen neuen Images.

### Szenario 2: Ich habe eine alte `.env` mit pinned Versionen

Falls deine `.env` ein altes `ILI_VERSION=0.1.x` hat:

```bash
# Das wird fehlen, weil die 0.1-Reihe gelöscht wurde.
ILI_VERSION=0.2.2    # auf eine verfügbare Version setzen
```

Verfügbare Versionen findest du auf GitHub: [`intelligent-life-interface/ili/releases`](https://github.com/intelligent-life-interface/ili/releases)

Die aktuellste ist `latest` oder ein Tag wie `v0.2.2`.

### Szenario 3: Meine alte Installation zeigt auf `ghcr.io/toa1984/…`

Die alten Images existieren noch und können laufen. Aber neue Versionen darfst du nicht erwarten — sie werden dort nicht mehr gepusht.

Um auf die neuen umzuschalten:

```bash
cd dein-ili-ordner
git remote set-url origin https://github.com/intelligent-life-interface/ili.git
git pull
docker compose pull  # zieht die neuen Images
docker compose down && docker compose up -d
```

---

## Was bleibt erhalten?

✅ **Boards (alle als JSON-Dateien)**  
✅ **Terminal-Sessions und Claude-Login** (falls Terminal aktiviert)  
✅ **Projekt-Ordner** (die `projects/`-Struktur)  
✅ **Konfiguration** (`.env`, Projekte)  
✅ **Anhänge** (lokal oder OneDrive)

Nichts davon ist im Git-Repository — es liegt alles in Docker-Volumes oder lokalen Dateien.

---

## Wenn etwas schiefgeht

**Problem: `docker compose pull` findet die neuen Images nicht**

Prüfe:

```bash
cd dein-ili-ordner
cat docker-compose.yml | grep -i image
```

Die `image:` Zeile sollte auf `ghcr.io/intelligent-life-interface/ili` zeigen (nicht `toa1984`).

Falls nicht, `git pull` ausführen:

```bash
git pull  # aktualisiert die Dateien
```

**Problem: Alte Images werden noch gezogen**

Docker/Podman-Cache leeren:

```bash
docker system prune -a
docker compose pull --force
docker compose up -d
```

(Mit Podman: `podman system prune -a` und `podman-compose pull` statt `docker`.)

**Problem: Boards sind weg**

Das sollte nicht sein — Boards sind in Volumes, nicht im Repo. Prüfe:

```bash
docker volume ls | grep ili
docker inspect ili_ili-boards  # Inhalt ansehen
```

Falls das Volume leer ist, hat ein früherer `docker compose down -v` die Daten gelöscht. Deine lokale Git-Kopie könnte noch ein Backup haben: `git log --oneline -- boards/` könnte Vorgänger zeigen.

---

## Fragen?

- **Auf GitHub:** [intelligent-life-interface/ili/issues](https://github.com/intelligent-life-interface/ili/issues)
- **Weitere Doku:** [QUICKSTART.md](QUICKSTART.md), [SECURITY.md](SECURITY.md), [docs/PROJECT-TERMINAL.md](docs/PROJECT-TERMINAL.md)

Viel Erfolg mit ili! 🙌
