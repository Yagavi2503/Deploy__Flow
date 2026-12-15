#!/usr/bin/env bash
set -euo pipefail
# Only target a dedicated local kind cluster.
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
if ! "${k[@]}" rollout status deployment/deployflow --timeout=90s; then
  if [[ -n "$previous" ]]; then
    "${k[@]}" rollout undo deployment/deployflow
    "${k[@]}" rollout status deployment/deployflow --timeout=90s
  fi
  exit 1
fi
