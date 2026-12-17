---
name: github-konventionen
description: Regeln für GitHub/Git im Home-Stack — kanonische <GITHUB_USER>-Remote-URL (<alter-Account>/ = 403 beim Push), kein Token in origin, Push-Token GH_ADMIN_TOKEN/GH_PUSH_TOKEN aus config.env, Autor immer die E3-Pseudonym-Adresse <ID>+<GITHUB_USER>@users.noreply.github.com (nie Klarname, nie die generische noreply-Adresse), `gh pr merge` IMMER mit `-A/--author-email` (sonst Account-Primär-E-Mail als Commit-Autor), Repos privat, LINKS.md nie getrackt, Secret-Gate vor jedem Push. Enthält repo-check.sh (OK/WARN/FAIL wie architektur-review). Nutze bei allem, was git remote/origin, gh repo, Push/Pull, Commit-Autor, GitHub-Repo-Sichtbarkeit, `gh pr merge`/Selbst-Merge oder Token-Handling betrifft — BEVOR du ein Repo pushst, einen Remote setzt, einen PR mergst oder einen Commit als "Claude" oder mit einer neuen Identität erstellst.
---

# github-konventionen — Regeln für GitHub/Git im Home-Stack

Diese Regeln sagen, **wie ein lokales Repo mit GitHub spricht**. Jede Regel ist mit einem
dokumentierten Vorfall belegt (Belege am Ende). Abgrenzung: `security-konventionen` §2 ist
die Kurzfassung dieser Regeln (dort bleibt sie stehen, hier steht die Langfassung + das
Prüfskript); `container-architektur`/`architektur-review` prüfen Projekt-Architektur, nicht
Git/GitHub.

## 0. Zuerst prüfen, dann pushen

```bash
~/.claude/skills/github-konventionen/repo-check.sh <repo-pfad>
~/.claude/skills/github-konventionen/repo-check.sh --all [--json]   # ganzer Bestand + Home-Repo
```

Identität kommt aus der **globalen** git-Config, nicht aus dem Skript: `github.user` (Fallback
`user.name`) = Owner, `user.email` = Autoren-Pseudonym, optional `github.legacy-owner` = alter
Alias mit 403-Push-Falle. Fehlt ein Wert, wird die Prüfung als INFO übersprungen (nicht FAIL).
`CHECK_DEBUG=1` zeigt die eingelesenen Werte.

FAIL = nachweislich falsch/gefährlich (Push schlägt fehl, Token exponiert, Klarname landet
öffentlich auf GitHub) · WARN = ungeklärt oder kein akutes GitHub-Risiko · INFO = Hinweis.
Ein FAIL wird vor dem nächsten Push behoben.

## 1. Remote-URL (verbindlich)

- **Push nur auf `https://github.com/<GITHUB_USER>/<repo>.git`.** `<alter-Account>/...` ist nur eine
  Lese-Umleitung — Pushen quittiert GitHub mit `403 Write access to repository not granted`,
  auch mit gültigem Token. Am 07.08.2026 auf allen 95 lokalen Repos umgestellt.
- **Kein Token in der `origin`-URL** (`https://<token>@github.com/...`). Landet in
  `.git/config` und in jeder `git remote -v`-Ausgabe. Stattdessen Authentifizierung über
  `GH_TOKEN=`-Env-Override:
  ```bash
  GH_TOKEN="$GH_ADMIN_TOKEN" git push origin main     # oder GH_PUSH_TOKEN
  ```
  Manueller Push ohne `gh`: host-spezifischen Credential-Helper leeren
  (`-c "credential.https://github.com.helper="` — ein generisches `-c credential.helper=`
  reicht NICHT) + `GIT_ASKPASS`-Skript mit dem Token. Details/Fehlerbilder (403 trotz
  gültigem Token, „Invalid username or token"): `~/containers/open-webui/CLAUDE.md`,
  Abschnitt „Git-Repo".

## 2. Commit-Identität (verbindlich)

- Global in `~/.gitconfig` gesetzt: `<GITHUB_USER> <<ID>+<GITHUB_USER>@users.noreply.github.com>`
  (Pseudonym „E3"). **Nie lokal überschreiben** (`git config user.name`/`user.email` in
  einem einzelnen Repo) — das hebelt E3 wieder aus. Bei einem neuen Klon nichts lokal
  setzen, die globale Identität greift automatisch.
  - **Why:** Genau das passierte am 03.09.2026 in 13 Repos (u.a. dashboard, agenda,
    camtimport mit Klarname; log-server, metabase-2, nas-wartung mit einer falschen
    `<GITHUB_USER>@github.com`-Adresse) — jeder neue Commit trug wieder den Klarnamen, der
    Privacy-Scanner meldete Findings, der Secret-Gate blockte den Push.
- **Nie die generische `noreply@users.noreply.github.com`** als Autor verwenden — sie
  gehört einem realen fremden GitHub-Account (seit 2011), nicht <GITHUB_USER>. Passiert
  21.08.2026 in `<GITHUB_USER>/ili-dashboard`, Commits erschienen als von diesem Fremden.
  **Immer** `<ID>+<GITHUB_USER>@users.noreply.github.com` (die ID-Form).
- Vor einem manuellen Commit in einem fremden/neuen Kontext prüfen:
  `git var GIT_AUTHOR_IDENT`. Schon gepushte Commits mit Klarname in **privaten** Repos
  bleiben stehen — kein History-Rewrite (Entscheid 29.09.2026, siehe §3).

### Identitäts-Guard (seit 04.10.2026)

`~/bin/git-auto/identity_guard.py` setzt §2 automatisch durch — läuft nachts vor dem
Auto-Sync (`sync_all.sh`) und in `sync.sh` direkt vor jedem Push:
- entfernt **repo-lokale** `user.name`/`user.email`-Overrides (nur Config, nie History;
  Ausnahmen: `identity_exceptions.txt`)
- **ungepushte** Commits mit gesperrter privater Adresse (Liste in `~/config.env`
  `GIT_IDENTITY_BLOCKED_EMAILS`, GitHub-Schutz GH007 würde ablehnen) → Push wird
  übersprungen (`sync.sh` Exit 3), das Repo landet auf **einer** geparkten Sammelkarte
  „🪪 Git-Identität“ (`home-stack`, id `git-identity-guard`) mit fertigem Befehl
  `/usr/bin/git -C <repo> commit --amend --no-edit --reset-author` — statt einer
  Fehlerkarte/Frage pro Repo. Leer ⇒ Karte geht von selbst nach Erledigt.
- Andere Fremdadressen (z.B. `claude@local`) akzeptiert GitHub → nur Info, Push läuft
  weiter (sonst stünde das nächtliche Backup still).
- **Bewusst keine Autor-Umschreibung durch Automaten** — das ist Betreiber-Sache.
`python3 ~/bin/git-auto/identity_guard.py --dry-run` zeigt den Stand ohne Änderung.

## 2a. Selbst-Merge (`gh pr merge`) — Autor-E-Mail explizit setzen

- **`gh pr merge --squash` (und `--merge`/`--rebase`) erzeugen den Merge-/Squash-Commit
  serverseitig über die GitHub-API** — dabei zählt NICHT die lokale Git-Identität
  (`~/.gitconfig`) und NICHT die einzelnen Original-Commits auf dem Branch, sondern die
  **primäre Account-E-Mail** des ausführenden GitHub-Accounts. Ist diese als öffentlich
  sichtbare, echte private Adresse hinterlegt (`primary: true`, `visibility: public` —
  bei <GITHUB_USER> der Fall), landet genau diese echte Adresse als Autor des neuen Commits auf
  `main` — obwohl jeder Einzel-Commit auf dem Feature-Branch korrekt die E3-Adresse trug.
  - **Beleg:** PR #108 (`<GITHUB_USER>/ili-private`, 17.09.2026) → Squash-Commit `638c46b`:
    `gh api repos/.../commits/638c46b --jq '{author,committer}'` zeigt die echte private
    Adresse als `author.email`, `committer: GitHub <noreply@github.com>` (= serverseitig
    erzeugt). `gh api user/emails` bestätigt die echte Adresse als `primary`+`public`.
  - **Fix:** `gh pr merge` hat dafür den Parameter `-A/--author-email` — **immer mitgeben**:
    ```bash
    gh pr merge <PR> --squash --delete-branch -A "<ID>+<GITHUB_USER>@users.noreply.github.com"
    ```
    Gilt für `--squash`, `--merge` und `--rebase` gleichermassen (genereller Flag, kein
    Squash-Sonderfall). Ohne diesen Flag ist JEDER `gh pr merge`-Selbst-Merge betroffen,
    unabhängig vom Repo. `gh pr merge` nutzt dafür GraphQL (`mergePullRequest`-Mutation,
    nicht REST) — mit `GH_ADMIN_TOKEN`/`GH_PUSH_TOKEN` funktioniert ein einfacher
    `gh api graphql`-Testquery (17.09.2026 geprüft). **Der `-A`-Flag ist live verifiziert
    (20.09.2026):** 6 Squash-Merges in `ili-private` (u.a. `d43c3b56`, PR #124) tragen
    `author.email = <ID>+<GITHUB_USER>@users.noreply.github.com`, `committer = noreply@github.com`.
  - **Bereits betroffene History** (z.B. `638c46b`) NICHT selbstständig per Autor-Amend +
    Force-Push auf `main` korrigieren — das ist eine Entscheidungskarte wert (Force-Push auf
    `main` ist grundsätzlich rückfrage-pflichtig), kein Automatismus.
  - **Zweite Absicherung seit 17.09.2026:** GitHub-Account-Einstellung „Keep my email
    addresses private" aktiv (`PATCH /user/email/visibility {"visibility":"private"}`) —
    greift laut GitHub-Doku für alle web-/API-seitig erzeugten Commits (also auch den
    `mergePullRequest`-Pfad von `gh pr merge`), noch nicht live an einem echten Squash-Merge
    verifiziert. Ersetzt den `-A`-Flag NICHT (der bleibt Pflicht), ist nur ein zweites Netz
    falls er mal vergessen geht.

## 3. Sichtbarkeit (verbindlich)

- **Repos immer privat anlegen** (`gh repo create ... --private`). Öffentliche Ausnahmen
  (z.B. `<GITHUB_USER>/ili-public`) sind bewusste Entscheide — Marker-Datei `.repo-public-ok`
  im Repo-Root setzen, sonst meldet `repo-check.sh` einen WARN.
- **Klarname nie öffentlich.** Kein echter Vor-/Nachname, kein Alias, keine private
  E-Mail in öffentlich sichtbaren Repos/Commits/Issues.
- **Private Repos nie auf public umstellen (Entscheid 29.09.2026).** Veröffentlichen = **neues
  Repo** aus dem aktuellen, bereinigten Stand **ohne History** (Vorbild `ili-release/public` →
  `intelligent-life-interface/ili`). Die History privater Repos wird deshalb nicht bereinigt:
  kein `git filter-repo`, kein Force-Push, keine Entscheidungskarte dazu.

## 4. Was nie getrackt wird

- **`LINKS.md` / interne IPs/Ports nie auf GitHub.** LAN-Interna gehören nicht in
  getrackten Code — auch nicht in einem privaten Repo (Backup-Redundanz vermeiden).
- **Secrets** — siehe `security-konventionen` §1: alles in `~/config.env`, nie im Repo.

## 5. Home-Repo-Sonderfall (`~/`)

`~/` ist selbst ein Git-Repo **ohne Remote** (nichts kann von dort zu GitHub gelangen) und
enthält ~350 Projekte ohne eigenes `.git`. Schutz ist die **Allowlist-`.gitignore`**
(seit 17.08.2026): `/*` ignoriert zuerst alles, `!/Projekte/`, `!/CLAUDE.md`, `!/MCP.md`
geben gezielt frei — ein `git add -A` kann so nie versehentlich `config.env`, `.ssh/`,
Transcripts oder generierte DBs aufnehmen. `repo-check.sh` prüft das Muster mit.
**Home-Repo nie committen mit Absicht, GitHub zu erreichen** — es hat keinen Remote, das
ist by design.

## 6. Vor jedem Push (Reihenfolge)

1. `repo-check.sh <repo>` — FAIL beheben.
2. Secret-Gate läuft ohnehin automatisch (globale Git-Hooks, `core.hooksPath` =
   `~/bin/git-auto/hooks`, seit 24.08.2026 in allen Repos) — `pre-commit` scannt Staged-
   Changes, `pre-push` den vollen Bestand + die zu pushenden Commits. Notausgang nur mit
   gutem Grund: `SECRET_GATE_SKIP=1` / `--no-verify`.
3. Push auf die kanonische URL mit `GH_TOKEN=`-Override.

## Werkzeuge (nicht neu bauen)

| Zweck | Werkzeug |
|---|---|
| Push-Blocker vor jedem Commit/Push | `~/bin/git-auto/secret_gate.sh` (+ globale Hooks) |
| GitHub-Repos regelmässig nach Leaks scannen | Projekt `privacy-scanner` |
| History mit Klarname bereinigen | `~/Projekte/privacy-scanner/rewrite/rewrite_repo.sh` |
| Tokens rotieren/überfällig? | Token-Rotation-Reminder-Timer |
| Diese Datei prüfen | `repo-check.sh` (hier im Skill) |
| Lokale Identitäts-Overrides / gesperrte Autor-Adressen | `~/bin/git-auto/identity_guard.py` (nachts automatisch) |
