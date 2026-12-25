# DeployFlow

**What if Kubernetes reports a successful rollout but the pod serves the wrong revision?** DeployFlow checks the response body and latency of the running API before accepting a release. A SQLite journal preserves the observations and recovery outcome.

[Local exercise](#local-exercise) · [Release decisions](#release-decisions) · [Cluster exercise](#cluster-exercise)

## Choose a scenario

| What are you trying to understand? | Try this | Evidence to look for |
|---|---|---|
| The health endpoint is green. Is the right version running? | Run `python3 demo.py` | The wrong revision fails despite HTTP 200. |
| A release feels slow. Did it miss the latency target? | Run `python3 gate.py history` after a local deployment | Compare p95_ms and budget_ms on the accepted or rejected event. |
| The deployment timed out. Did it recover? | Follow the cluster exercise below | Look for rolled_back, rollback_failed or no_baseline after the failed candidate. |

## Local exercise

Use Python 3.11+ from the repository root. No dependencies, Docker daemon or cloud account required for this path.

```sh
python3 -m unittest -v
python3 demo.py
```

The demo starts a loopback API, verifies the correct build and intentionally requests a different revision. Both rounds receive HTTP 200. Only the first should pass on a responsive machine. The demo prints its temporary journal before cleanup.

## Release decisions

```mermaid
flowchart TD
    A[Unit tests and image build] --> B[Roll out two replicas]
    B --> C{Ready in 90 seconds?}
    C -->|Yes| D[Probe every ready pod 20 times]
    D --> E{Correct build and latency?}
    E -->|Yes| F[Record acceptance]
    E -->|No| G[Record failure]
    C -->|No| G
    G --> H{Prior deployment?}
    H -->|Yes| I[Attempt rollback and wait]
    H -->|No| J[Record missing baseline]
```

| Check | Decision |
|---|---|
| Identity | Every response must contain the Git revision and an ok status |
| Availability | One timeout, transport error or invalid response fails the gate |
| Tail latency | Each replica's 19th ordered duration out of 20 must be at most 500 ms |
| Recovery | A failed candidate returns a nonzero exit even when undo succeeds |

## Cluster exercise

Use a clean Git checkout on Linux or macOS with Bash, Python 3.11+, Docker, kind and kubectl. Use a disposable cluster dedicated to this project.

```sh
kind create cluster --name deployflow
bash deploy.sh
python3 gate.py history
kubectl --context kind-deployflow rollout history deployment/deployflow
```

For a rollback drill, first establish a good deployment. On a local practice branch change the readiness path in deploy.sh to /missing, commit and rerun. Expect a timeout followed by a rollback attempt. Check history and the pod state. When done, remove only your disposable cluster with `kind delete cluster --name deployflow`.

## Evidence and boundaries

The [CI workflow](.github/workflows/release.yml) creates an ephemeral kind cluster and requests seven-day retention for the SQLite journal. A fresh CI cluster cannot roll back to a previous run. Local runs append to ignored releases.sqlite. Inspect the latest 20 events with `python3 gate.py history`.

The deployment gate measures 20 serial probes through a separate loopback port forward to each of the two ready pods. It rejects incomplete replica listings, unready pods, changed pod identities during verification, and any individual pod's failed identity, availability or latency check. A nonzero fleet result triggers the existing rollback path. The journal records per-replica samples and summaries; the standalone demo still exercises the direct single-endpoint gate. It includes forwarding overhead and does not represent fleet-wide latency or production load. Rollback status confirms Kubernetes readiness only. Build failures occur before any rollout. Serialize deployments to the same cluster.

The fleet selection and failure paths are unit-tested with deterministic Kubernetes command substitutes. Actual cluster execution requires Docker, kind and kubectl; do not interpret the local tests as a live cluster verification.
