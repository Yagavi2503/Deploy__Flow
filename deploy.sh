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

# Validate every ready pod rather than accidentally sampling only one replica.
if ! python3 fleet.py --revision "$rev"; then
  rollback
fi
