"""Prüft die Ziele aus targets.json, führt status.json fort und meldet Störungen als GitHub-Issue.

Läuft in GitHub Actions alle 5 Minuten. Ohne Fremdpakete (nur Python-Standardbibliothek).
Eine Störung gilt erst, wenn drei Versuche im Abstand von 10 Sekunden scheitern.
"""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

STATUS_FILE = "status.json"
KEEP_DAYS = 90
KEEP_INCIDENTS = 30
ATTEMPTS = 3


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def probe(url):
    """(ok, ms, detail) nach bis zu drei Versuchen."""
    detail = ""
    for attempt in range(ATTEMPTS):
        started = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "tourenpilot-status"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                ms = int((time.monotonic() - started) * 1000)
                if resp.status == 200:
                    return True, ms, f"HTTP {resp.status}"
                detail = f"HTTP {resp.status}"
        except urllib.error.HTTPError as e:
            detail = f"HTTP {e.code}"
        except Exception as e:  # Zeitüberschreitung, DNS, TLS …
            detail = type(e).__name__ + (f": {e.reason}" if hasattr(e, "reason") else "")
        if attempt < ATTEMPTS - 1:
            time.sleep(10)
    return False, None, detail


def github(method, path, body=None):
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print(f"(kein GitHub-Token, übersprungen: {method} {path})")
        return None
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or "null")


def readable(ts):
    """Zeitangabe für Meldungstexte; UTC, damit sie eindeutig ist."""
    return ts.replace("T", " ").replace("Z", " UTC")


def main():
    targets = json.load(open("targets.json", encoding="utf-8"))
    try:
        state = json.load(open(STATUS_FILE, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        state = {}
    previous = {t["id"]: t for t in state.get("targets", [])}

    stamp = now()
    today = stamp.date().isoformat()
    cutoff = (stamp.date() - timedelta(days=KEEP_DAYS)).isoformat()
    result = []

    for target in targets:
        old = previous.get(target["id"], {})
        ok, ms, detail = probe(target["url"])
        status = "up" if ok else "down"
        entry = {
            "id": target["id"],
            "name": target["name"],
            "url": target["url"],
            "status": status,
            "since": old.get("since") if old.get("status") == status else iso(stamp),
            "lastCheck": iso(stamp),
            "lastMs": ms,
            "detail": detail,
            "issue": old.get("issue"),
            "days": {d: v for d, v in old.get("days", {}).items() if d >= cutoff},
            "incidents": old.get("incidents", [])[-KEEP_INCIDENTS:],
        }
        day = entry["days"].setdefault(today, {"checks": 0, "ok": 0})
        day["checks"] += 1
        day["ok"] += 1 if ok else 0

        went_down = status == "down" and old.get("status") != "down"
        came_back = status == "up" and old.get("status") == "down"

        if went_down:
            entry["incidents"].append({"start": iso(stamp), "end": None, "detail": detail})
            issue = github("POST", "/issues", {
                "title": f"Störung: {target['name']}",
                "body": f"**{target['name']}** ist nicht erreichbar.\n\n- Adresse: {target['url']}\n"
                        f"- Seit: {readable(iso(stamp))}\n- Fehler: {detail}\n\n"
                        "Diese Meldung schließt sich von selbst, sobald die Adresse wieder antwortet.",
                "labels": ["störung"],
            })
            entry["issue"] = issue["number"] if issue else None
            print(f"STÖRUNG {target['id']}: {detail}")

        if came_back:
            if entry["incidents"] and entry["incidents"][-1]["end"] is None:
                entry["incidents"][-1]["end"] = iso(stamp)
            if entry["issue"]:
                started = datetime.fromisoformat(old["since"].replace("Z", "+00:00"))
                minutes = max(1, round((stamp - started).total_seconds() / 60))
                github("POST", f"/issues/{entry['issue']}/comments", {
                    "body": f"Wieder erreichbar seit {readable(iso(stamp))} (Antwort in {ms} ms). Dauer der Störung: etwa {minutes} Minuten."
                })
                github("PATCH", f"/issues/{entry['issue']}", {"state": "closed"})
            entry["issue"] = None
            print(f"WIEDER DA {target['id']}")

        print(f"{target['id']}: {status} {detail} {ms} ms")
        result.append(entry)

    json.dump({"updated": iso(stamp), "targets": result}, open(STATUS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
