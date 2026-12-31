# Deployment Guide

## Local Development

```bash
# Backend API
PYTHONPATH=src python -m screensense.cli serve --host 127.0.0.1 --port 8765

# Frontend UI
cd frontend
npm ci
npm run dev
```

## Docker Compose

```bash
docker compose -f infra/docker-compose.yml up --build
# With UI profile:
docker compose -f infra/docker-compose.yml --profile ui up --build
```

Verify health:

```bash
curl http://127.0.0.1:8765/health
```

## Kubernetes / Helm

Apply the baseline manifests:

```bash
kubectl apply -f infra/k8s/deployment.yaml
kubectl rollout status deployment/screensense-api
```

Default Helm settings live in `infra/helm/values.yaml` with non-root execution (`runAsUser: 10001`), read-only root filesystem, dropped Linux capabilities, and `/health` probes.
