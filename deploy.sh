#!/usr/bin/env bash
set -euo pipefail
# Only target a dedicated local kind cluster.
if [[ -n "$(git status --porcelain --untracked-files=normal)" ]]; then
  echo "Commit your changes before building a revision-tagged image." >&2
  exit 2
fi
rev=$(git rev-parse --short=12 HEAD)
image="deployflow:$rev"
k=(kubectl --context kind-deployflow)
python3 -m unittest -v
docker build --build-arg "REVISION=$rev" -t "$image" .
kind load docker-image "$image" --name deployflow
previous=$("${k[@]}" get deployment deployflow --ignore-not-found -o name)
cat <<YAML | "${k[@]}" apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: deployflow}
spec:
  replicas: 2
  selector:
    matchLabels: {app: deployflow}
  template:
    metadata:
      labels: {app: deployflow}
    spec:
      containers:
        - name: api
          image: $image
          imagePullPolicy: Never
          readinessProbe:
            httpGet: {path: /health, port: 8080}
            periodSeconds: 2
YAML

record() {
  python3 gate.py "$1" --revision "$rev"
}

rollback() {
  if [[ -z "$previous" ]]; then
    record no_baseline
  elif "${k[@]}" rollout undo deployment/deployflow &&
       "${k[@]}" rollout status deployment/deployflow --timeout=90s; then
    record rolled_back
  else
    record rollback_failed
  fi
  exit 1
}

if ! "${k[@]}" rollout status deployment/deployflow --timeout=90s; then
  record rollout_failed
  rollback
fi

# Let kubectl reserve a free port and wait for its own readiness message.
log=$(mktemp)
"${k[@]}" port-forward deployment/deployflow --address 127.0.0.1 :8080 >"$log" 2>&1 &
forward=$!
cleanup() {
  kill "$forward" 2>/dev/null || true
  wait "$forward" 2>/dev/null || true
  rm -f "$log"
}
trap cleanup EXIT

port=""
for attempt in {1..50}; do
  port=$(sed -nE 's/^Forwarding from 127[.]0[.]0[.]1:([0-9]+) .*/\1/p' "$log" | head -1)
  [[ -n "$port" ]] && break
  sleep 0.2
done
if [[ -z "$port" ]]; then
  cat "$log" >&2
  record rollout_failed
  rollback
fi
if ! python3 gate.py verify --revision "$rev" --port "$port"; then
  rollback
fi
