#!/usr/bin/env bash
# repo-check.sh — static check of a local git repo against the github-konventionen
# rules (canonical <GITHUB_USER> remote, no token in origin, E3 pseudonym identity,
# visibility, LINKS.md never tracked).
#
# Usage:
#   repo-check.sh <repo-pfad>            ein Repo
#   repo-check.sh --all [--json]         ~/Projekte/*/ und ~/containers/*/ (Tiefe 2) + Home-Repo
#   options:  --json    maschinenlesbare Findings (fuer den Kanban-Automat)
#
# Severity:  FAIL = nachweislich falsch/gefaehrlich (<alter-Account>-Remote, Token in URL,
#                   lokaler Identity-Override, LINKS.md getrackt)   -> exit code 1
#            WARN = kostet Zeit oder ist ungeklaert (kein Remote, Sichtbarkeit unerwartet)
#            INFO = Hinweis (z.B. Home-Repo ohne Remote by design)
# Output style folgt architektur-review/review.sh und container-check.sh. Debug: CHECK_DEBUG=1
set -uo pipefail

# Identität kommt aus der GLOBALEN git-Config (nicht hart kodiert, Entscheid 05.10.2026):
#   GH_OWNER     = github.user, Fallback user.name (GitHub-Login des Betreibers)
#   E3_EMAIL     = user.email (Pseudonym-Adresse für Commit-Autoren)
#   LEGACY_OWNER = github.legacy-owner (optional, alter Alias mit 403-Push-Falle)
# Global statt effektiv, damit ein lokaler Override nicht die Prüfung selbst verfälscht.
GH_OWNER="$(git config --global --get github.user 2>/dev/null || git config --global --get user.name 2>/dev/null || true)"
E3_EMAIL="$(git config --global --get user.email 2>/dev/null || true)"
LEGACY_OWNER="$(git config --global --get github.legacy-owner 2>/dev/null || true)"
GENERIC_NOREPLY="noreply@users.noreply.github.com"

JSON=0
OK=0 WARN=0 FAIL=0 INFO=0
FINDINGS_FILE=""

dbg() { [[ "${CHECK_DEBUG:-0}" == "1" ]] && echo "[repo-check-debug $(date +%H:%M:%S)] $*" >&2; return 0; }
dbg "Identität: owner=${GH_OWNER:-<leer>} email=${E3_EMAIL:-<leer>} legacy=${LEGACY_OWNER:-<leer>}"
init_findings() { FINDINGS_FILE="$(mktemp)"; trap 'rm -f "$FINDINGS_FILE"' EXIT; }

# record <level> <repo> <area> <message>
record() {
    local lvl="$1" name="$2" area="$3" msg="$4"
    printf '%s\t%s\t%s\t%s\n' "$lvl" "$name" "$area" "$msg" >> "$FINDINGS_FILE"
    [[ "$JSON" == "1" ]] || printf '  %-5s %s\n' "$lvl" "$msg"
}
ok()   { record OK   "$1" "$2" "$3"; OK=$((OK+1)); }
warn() { record WARN "$1" "$2" "$3"; WARN=$((WARN+1)); }
fail() { record FAIL "$1" "$2" "$3"; FAIL=$((FAIL+1)); }
info() { record INFO "$1" "$2" "$3"; INFO=$((INFO+1)); }
header() { [[ "$JSON" == "1" ]] || echo "== $1  ($2)"; }

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

TARGET="" ALL=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --all)     ALL=1; shift ;;
        --json)    JSON=1; shift ;;
        -h|--help) usage 0 ;;
        -*)        echo "unbekannte Option: $1" >&2; usage 1 ;;
        *)         TARGET="$1"; shift ;;
    esac
done
[[ $ALL -eq 1 || -n "$TARGET" ]] || { echo "Ziel fehlt (Repo-Pfad oder --all). -h fuer Hilfe." >&2; exit 2; }

# GH_TOKEN fuer Sichtbarkeitspruefung via gh (nur Env-Var, nie ausgeben)
if [[ -z "${GH_TOKEN:-}" && -f "$HOME/config.env" ]]; then
    GH_TOKEN="$(grep -oE '^GH_ADMIN_TOKEN=.*' "$HOME/config.env" | head -1 | cut -d= -f2-)"
    [[ -z "$GH_TOKEN" ]] && GH_TOKEN="$(grep -oE '^GH_PUSH_TOKEN=.*' "$HOME/config.env" | head -1 | cut -d= -f2-)"
fi
export GH_TOKEN
GH_OK=0
command -v gh >/dev/null 2>&1 && [[ -n "${GH_TOKEN:-}" ]] && GH_OK=1

# origin-URL -> "owner/repo" wenn github.com, sonst leer
gh_slug() {
    local url="$1"
    [[ "$url" =~ github\.com ]] || { echo ""; return; }
    sed -E 's#^git@github\.com:##; s#^https://[^@/]*@?github\.com/##; s#^https://github\.com/##; s#\.git$##' <<<"$url"
}

check_repo() {
    local dir="$1" name origin slug local_name local_email author_email has_github=0

    dir="$(readlink -f "$dir")"
    name="$(basename "$dir")"
    header "$name" "$dir"

    if [[ ! -d "$dir/.git" ]]; then
        info "$name" repo "kein .git in $dir (Unterordner eines anderen Repos?)"
        return
    fi

    # 1. Remote-URL
    origin="$(git -C "$dir" remote get-url origin 2>/dev/null || true)"
    if [[ -z "$origin" ]]; then
        if [[ "$dir" == "$HOME" ]]; then
            info "$name" remote "Home-Repo ohne Remote (by design, kein GitHub-Push moeglich)"
            if grep -qE '^/\*$' "$HOME/.gitignore" 2>/dev/null; then
                ok "$name" gitignore "Allowlist-.gitignore vorhanden (/* + !-Freigaben)"
            else
                warn "$name" gitignore "~/.gitignore folgt nicht dem Allowlist-Muster (/* zuerst, dann !/Pfad) — Risiko bei git add -A"
            fi
        else
            warn "$name" remote "kein origin-Remote gesetzt"
        fi
    else
        # 2. Token in der origin-URL
        # Check for embedded credentials in origin URL
        # (GitHub token patterns split to avoid scanner false-positives)
        if [[ "$origin" =~ ghp[_][A-Za-z0-9]+ ]] || [[ "$origin" =~ github[_]pat[_][A-Za-z0-9_]+ ]] || [[ "$origin" =~ ^https://[^/@]+@github\.com ]]; then
            dbg "$name: Credential-Muster in origin erkannt (Wert wird nicht ausgegeben)"
            fail "$name" remote "Token/Credential in origin-URL eingebettet — landet in .git/config und jedem 'git remote -v'. Stattdessen GH_TOKEN=-Env-Override (GH_ADMIN_TOKEN/GH_PUSH_TOKEN)"
        fi
        slug="$(gh_slug "$origin")"
        if [[ -z "$slug" ]]; then
            info "$name" remote "origin ist kein github.com-Remote: $origin"
        elif [[ -n "$LEGACY_OWNER" && "$slug" == "$LEGACY_OWNER"/* ]]; then
            fail "$name" remote "origin zeigt auf $LEGACY_OWNER/... (nur Lese-Umleitung) — Push schlaegt mit 403 fehl. Auf https://github.com/$GH_OWNER/${slug#$LEGACY_OWNER/}.git umstellen"
        elif [[ -z "$GH_OWNER" ]]; then
            info "$name" remote "kein github.user/user.name in der git-Config — Owner-Prüfung übersprungen: origin $slug"
        elif [[ "$slug" == "$GH_OWNER"/* ]]; then
            ok "$name" remote "origin: $slug"
            has_github=1
            if [[ $GH_OK -eq 1 ]]; then
                local vis
                vis="$(gh repo view "$slug" --json isPrivate -q .isPrivate 2>/dev/null || true)"
                if [[ "$vis" == "true" ]]; then
                    ok "$name" visibility "Repo ist privat"
                elif [[ "$vis" == "false" ]]; then
                    if [[ -f "$dir/.repo-public-ok" ]]; then
                        info "$name" visibility "Repo ist oeffentlich, aber .repo-public-ok bestaetigt das bewusst"
                    else
                        warn "$name" visibility "Repo ist OEFFENTLICH auf GitHub, aber kein .repo-public-ok im Repo — Absicht? (Default ist privat)"
                    fi
                else
                    info "$name" visibility "Sichtbarkeit nicht ermittelbar (gh-Antwort leer — Repo existiert (noch) nicht remote?)"
                fi
            else
                info "$name" visibility "gh/GH_TOKEN nicht verfuegbar — Sichtbarkeit nicht geprueft"
            fi
        else
            warn "$name" remote "origin gehoert weder zu $GH_OWNER noch zum alten Alias: $slug — gehoert das Repo wirklich hierher?"
        fi
    fi

    # 3. Lokale Identity-Overrides hebeln die globale E3-Pseudonym-Identitaet aus
    local_name="$(git -C "$dir" config --local --get user.name 2>/dev/null || true)"
    local_email="$(git -C "$dir" config --local --get user.email 2>/dev/null || true)"
    if [[ -n "$local_name" || -n "$local_email" ]]; then
        fail "$name" identity "lokaler user.name/user.email-Override in .git/config hebelt die globale <GITHUB_USER>-Identitaet aus (git config --local --unset user.name user.email)"
    else
        ok "$name" identity "keine lokalen Identity-Overrides"
    fi

    # 4. Autor der letzten Commits — FAIL nur mit echtem GitHub-Remote (reales Leak-Risiko),
    # sonst WARN (Historie ist inkonsistent, wuerde aber erst bei Remote-Add mitgepusht)
    if git -C "$dir" rev-parse HEAD >/dev/null 2>&1; then
        author_email="$(git -C "$dir" log -1 --format='%ae' 2>/dev/null || true)"
        local sev=warn
        [[ $has_github -eq 1 ]] && sev=fail
        if [[ -z "$E3_EMAIL" ]]; then
            info "$name" author "keine user.email in der globalen git-Config — Autor-Prüfung übersprungen"
        elif [[ "$author_email" == "$E3_EMAIL" ]]; then
            ok "$name" author "letzter Commit-Autor: E3-Pseudonym-Adresse"
        elif [[ "$author_email" == "$GENERIC_NOREPLY" ]]; then
            "$sev" "$name" author "letzter Commit traegt die GENERISCHE noreply@users.noreply.github.com — gehoert einem fremden GitHub-Account, nicht $GH_OWNER. Immer $E3_EMAIL verwenden"
        else
            "$sev" "$name" author "letzter Commit-Autor ist nicht die E3-Pseudonym-Adresse ($author_email)$( [[ $has_github -eq 1 ]] && echo ' — Klarname/private Adresse koennte oeffentlich sichtbar sein' || echo ' — kein GitHub-Remote aktuell, aber bei Remote-Add wuerde die Historie mitgepusht')"
        fi
    else
        info "$name" author "keine Commits (leeres Repo)"
    fi

    # 5. LINKS.md nie getrackt
    if git -C "$dir" ls-files 2>/dev/null | grep -qix 'LINKS.md'; then
        fail "$name" tracked "LINKS.md ist getrackt — LAN-Interna gehoeren nicht in ein GitHub-Repo (git rm --cached LINKS.md)"
    else
        ok "$name" tracked "LINKS.md nicht getrackt"
    fi
}

find_repos() {
    local root="$1" d
    [[ -d "$root" ]] || return 0
    while IFS= read -r -d '' d; do
        echo "$(dirname "$d")"
    done < <(find "$root" -maxdepth 3 -type d -name .git -print0 2>/dev/null)
}

summary() {
    if [[ "$JSON" == "1" ]]; then
        python3 - "$FINDINGS_FILE" "$OK" "$WARN" "$FAIL" "$INFO" <<'PY'
import json, sys
rows = [l.rstrip("\n").split("\t", 3) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
print(json.dumps({
    "summary": {"ok": int(sys.argv[2]), "warn": int(sys.argv[3]), "fail": int(sys.argv[4]), "info": int(sys.argv[5])},
    "findings": [{"level": r[0], "repo": r[1], "area": r[2], "message": r[3]} for r in rows if r[0] != "OK"],
}, ensure_ascii=False, indent=1))
PY
    else
        echo; echo "Ergebnis: OK=$OK WARN=$WARN FAIL=$FAIL INFO=$INFO"
        [[ $FAIL -eq 0 ]] || echo "FAIL vor dem naechsten Push beheben (Regeln: ~/.claude/skills/github-konventionen/SKILL.md)"
    fi
    [[ $FAIL -eq 0 ]]
}

init_findings
if [[ $ALL -eq 1 ]]; then
    n=0
    check_repo "$HOME"; n=$((n+1))
    for root in "$HOME/Projekte" "$HOME/containers"; do
        while IFS= read -r d; do
            [[ "$d" == "$HOME" ]] && continue
            check_repo "$d"; n=$((n+1))
        done < <(find_repos "$root")
    done
    dbg "$n Repos geprueft"
else
    [[ -d "$TARGET" ]] || { echo "Ziel nicht gefunden: $TARGET" >&2; exit 2; }
    check_repo "$TARGET"
fi
summary
