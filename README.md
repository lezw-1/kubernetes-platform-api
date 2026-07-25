# kubernetes-platform-api

FastAPI gateway that authenticates requests via Keycloak and exposes the platform's versioned REST API, backed by MongoDB.

## Contents

- [Usage](#usage)
- [Links](#links)

## Usage

### API

- `GET /health` — readiness probe; returns `{ "status": "ok" }`
- `POST /v1/multiagent` — creates a run; body: `{ "prompt": "string" }`; returns `{ "id": "uuid", "status": "pending" }`
- `GET /v1/multiagent/{id}` — retrieves a run by id

```bash
curl -X POST http://localhost:8000/v1/multiagent \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"prompt": "What is Kubernetes?"}'
```

### Local development

Requires `pyenv`, with the version in `.python-version` installed.

```bash
pyenv virtualenv $(cat .python-version) ai-system-platform-api
pyenv local ai-system-platform-api
cp .env.example .env
pip install -r requirements.txt
python src/main.py
```

### Run tests

No external services required — MongoDB, Keycloak, and the multiagent service are all mocked.

```bash
pip install -r requirements.txt
python -m pytest tests/ -v
```

### Build image locally

```bash
nerdctl build -t platform-api:local \
  --build-arg IAM_SUBPATH=/iam \
  -f Containerfile .
```

### Deployment

Deployment is fully automated via ArgoCD (managed in `kubernetes-gitops`).

- Push to `dev`/`staging`/`prod` → CI builds and pushes the image to the Cloudfleet registry, tagged with the branch name and commit SHA.
- The `kubernetes-gitops` repo's `helm/apps/platform-api` values are **not** auto-updated by this pipeline yet — the image tag is bumped by hand there today.

### Runtime configuration

| Variable             | Default                    | Description                                    |
|----------------------|-----------------------------|------------------------------------------------|
| `MONGO_URL`           | `mongodb://localhost:27017` | MongoDB connection string                       |
| `IAM_API_HOST`        | `http://localhost:8080`     | Keycloak host, overridden by Helm per environment |
| `IAM_SUBPATH`         | `/iam`                      | Keycloak subpath                                |
| `MULTIAGENT_URL`      | `http://localhost:8001`     | Multiagent service URL                          |
| `MULTIAGENT_TIMEOUT`  | `1200`                      | Multiagent request timeout, in seconds          |
| `PORT`                | `8000`                      | HTTP listen port                                |
| `METRICS_PORT`        | `9000`                      | Prometheus metrics listen port                  |

`IAM_SUBPATH` is also injected at **build time** via the `AUTH_IAM_SUBPATH` CI secret (see `Containerfile`'s `IAM_SUBPATH` build arg).

## Links

- ArgoCD: managed in `kubernetes-gitops`
- Frontend: `kubernetes-frontend`
- IAM: `kubernetes-ai-system` (Keycloak)
