"""Measure a release over HTTP and retain the decision for later review."""
import argparse
import json
import math
import sqlite3
import time
from urllib.request import urlopen


def probe(url, expected):
    started = time.monotonic()
    try:
        with urlopen(url, timeout=2) as response:
            body = json.load(response)
        if not isinstance(body, dict) or body.get("status") != "ok":
            result = "unhealthy"
        elif body.get("release") != expected:
            result = "revision_mismatch"
        else:
            result = "ok"
    except (OSError, ValueError):
        result = "unreachable"
    return result, round(1000 * (time.monotonic() - started), 2)


def evaluate(samples, budget):
    if not samples or budget <= 0 or not math.isfinite(budget):
        raise ValueError("Expected measurements and a positive finite latency budget")
    if any(not math.isfinite(ms) or ms < 0 for _, ms in samples):
        raise ValueError("Invalid measurement duration")
    elapsed = sorted(ms for _, ms in samples)
    p95 = elapsed[math.ceil(len(samples) * .95) - 1]
    failures = sum(status != "ok" for status, _ in samples)
    return {"count": len(samples), "errors": failures, "p95_ms": p95,
            "budget_ms": budget, "pass": failures == 0 and p95 <= budget}


def audit(db, revision, action, evidence):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS releases (
            id INTEGER PRIMARY KEY, recorded TEXT DEFAULT CURRENT_TIMESTAMP,
            revision TEXT, action TEXT, evidence TEXT)""")
        db.execute("INSERT INTO releases(revision,action,evidence) VALUES(?,?,?)",
                   (revision, action, json.dumps(evidence)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["verify", "history", "rollout_failed",
                                          "rollback_failed", "rolled_back", "no_baseline"])
    parser.add_argument("--revision")
    parser.add_argument("--database", default="releases.sqlite")
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--budget", type=float, default=500)
    args = parser.parse_args()
    db = sqlite3.connect(args.database)
    try:
        if args.action == "history":
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='releases'").fetchone():
                print("No release history")
                return 0
            for ts, rev, action, data in db.execute(
                    "SELECT recorded,revision,action,evidence FROM releases ORDER BY id DESC LIMIT 20"):
                print(ts, rev, action, json.loads(data).get("summary", {}))
            return 0
        if not args.revision:
            parser.error("Supply --revision")
        if args.action != "verify":
            audit(db, args.revision, args.action, {})
            return 0
        url = f"http://127.0.0.1:{args.port}/health"
        samples = [probe(url, args.revision) for _ in range(20)]
        summary = evaluate(samples, args.budget)
        audit(db, args.revision, "accepted" if summary["pass"] else "rejected",
              {"summary": summary, "samples": samples})
        print(json.dumps(summary))
        return 0 if summary["pass"] else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
