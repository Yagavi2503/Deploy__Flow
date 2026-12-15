# DeployFlow

A release pipeline that tests a Python API, tags an image with the Git revision, loads it into a local Kubernetes cluster and waits for two ready replicas. GitHub Actions runs the pipeline on a temporary runner. No registry credentials or production cluster required.

## Try it

Use a clean Git checkout, Python 3.10+, Bash, Docker, kind and kubectl. Start Docker first.

```sh
python3 -m unittest -v
kind create cluster --name deployflow
bash deploy.sh
kubectl --context kind-deployflow port-forward deployment/deployflow 8080:8080
```

In another terminal run `curl http://localhost:8080/health`. Compare the release field with `git rev-parse --short=12 HEAD`. Stop forwarding with Ctrl+C. Delete the disposable cluster with `kind delete cluster --name deployflow` when finished.

## Failure exercise

After a successful release, change the readiness path in deploy.sh to /missing on a local practice branch, commit and rerun. The rollout should time out and attempt to restore the previous revision. Inspect it with `kubectl --context kind-deployflow rollout history deployment/deployflow`.

The script exits unsuccessfully even after recovery so the failed release remains visible. A fresh CI cluster has no prior revision. The script targets the dedicated kind-deployflow context only. Avoid running concurrent deployments to the same cluster.
