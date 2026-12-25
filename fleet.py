"""Verify each ready replica of the dedicated local DeployFlow deployment."""
import argparse
import json
import math
import re
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing, contextmanager

from gate import audit, evaluate, probe

KUBE = ("kubectl", "--context", "kind-deployflow")
SELECTOR = "app=deployflow"


def ready_pods(document, replicas):
    """Fail closed if any active replica is missing, unready or ambiguous."""
    items = document["items"]
    if not isinstance(items, list):
        raise ValueError("Invalid replica listing")
    pods = {}
    for item in items:
        meta, status = item["metadata"], item["status"]
        if meta.get("deletionTimestamp"):
            continue
        name, uid = meta["name"], meta["uid"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", name) or not uid or name in pods:
            raise ValueError("Invalid or duplicate pod identity")
        if status.get("phase") != "Running" or not any(
            c.get("type") == "Ready" and c.get("status") == "True"
            for c in status.get("conditions", [])
        ):
            raise ValueError("Active replica not ready")
        pods[name] = uid
    if len(pods) != replicas or len(set(pods.values())) != replicas:
        raise ValueError("Unexpected active replica count")
    return pods


def list_pods(replicas):
    output = subprocess.run([*KUBE, "get", "pods", "-l", SELECTOR, "-o", "json"],
                            capture_output=True, text=True, timeout=15, check=True)
    return ready_pods(json.loads(output.stdout), replicas)


@contextmanager
def forwarded(pod):
    """Let kubectl allocate a loopback port; clean up even on failure."""
    with tempfile.NamedTemporaryFile() as log, open(log.name, "rb") as reader:
        proc = subprocess.Popen([*KUBE, "port-forward", "pod/" + pod,
                                 "--address", "127.0.0.1", ":8080"],
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and proc.poll() is None:
                reader.seek(0)
                match = re.search(rb"Forwarding from 127\.0\.0\.1:(\d+) ", reader.read(65536))
                if match:
                    yield int(match[1])
                    return
                time.sleep(.1)
            raise RuntimeError("Port forward failed")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def verify_fleet(revision, budget, replicas=2, count=20):
    """Check every replica independently. Re-list to detect churn during checks."""
    if not revision or not math.isfinite(budget) or budget <= 0 or not 1 <= replicas <= 10 or not 1 <= count <= 100:
        raise ValueError("Invalid gate parameters")
    evidence = {}
    reason = None
    try:
        original = list_pods(replicas)
        for pod in sorted(original):
            with forwarded(pod) as port:
                samples = [probe(f"http://127.0.0.1:{port}/health", revision) for _ in range(count)]
            evidence[pod] = {"summary": evaluate(samples, budget), "samples": samples}
        if original != list_pods(replicas):
            reason = "replica_set_changed"
        elif not all(x["summary"]["pass"] for x in evidence.values()):
            reason = "replica_gate_failed"
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError, TypeError):
        reason = "replica_verification_unavailable"
    return {"summary": {"pass": reason is None, "reason": reason, "expected_replicas": replicas,
                        "checked_replicas": len(evidence), "budget_ms": budget},
            "replicas": evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--budget", type=float, default=500)
    parser.add_argument("--database", default="releases.sqlite")
    args = parser.parse_args()
    if not math.isfinite(args.budget) or args.budget <= 0:
        parser.error("Budget must be positive and finite")
    result = verify_fleet(args.revision, args.budget)
    passed = result["summary"]["pass"]
    with closing(sqlite3.connect(args.database)) as db:
        audit(db, args.revision, "accepted" if passed else "rejected", result)
    print(json.dumps(result["summary"]))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
