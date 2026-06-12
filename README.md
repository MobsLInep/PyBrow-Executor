# PyBrow Executor

Production-oriented scaffold for secure Python code execution from a browser IDE.

## Components

- FastAPI execution API.
- PostgreSQL SQLAlchemy models.
- NATS queue publisher/worker.
- Sandbox pool manager.
- Local development sandbox with POSIX rlimits.
- Docker/gVisor sandbox runner for production worker mode.
- Kubernetes manifests with restricted pod security, gVisor RuntimeClass, resource limits, and network policies.

## Local Development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest -q
```

Run full local stack:

```bash
docker compose up --build
curl -s -X POST http://localhost:8000/execute \
  -H 'Authorization: Bearer dev-token' \
  -H 'X-Tenant-ID: tenant-a' \
  -H 'Content-Type: application/json' \
  -d '{"code":"print(\"hello\")"}'
```

## Production Notes

Use `PYBROW_SANDBOX_BACKEND=docker` with Docker configured for the `runsc` runtime.
Execution pods must not receive Kubernetes service account tokens, cloud workload identity,
or application secrets. Default network mode is disabled.

Build images:

```bash
docker build -f Dockerfile.api -t registry.example.com/pybrow-api:latest .
docker build -f Dockerfile.runner -t registry.example.com/pybrow-python-runner:latest .
```

Deploy:

```bash
kubectl apply -f k8s/
```

