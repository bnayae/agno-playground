# Agno Playground

A place to learn [Agno](https://docs.agno.com) by building one demo step by step: agents that evaluate a company from its stock ticker, on a local Kubernetes cluster, with full tracing.

Design: [docs/design.md](docs/design.md). Terms: [docs/GLOSSARY.md](docs/GLOSSARY.md). Decisions: [docs/adr/](docs/adr/).

## Prerequisites

- Docker Desktop with Kubernetes turned on (context `docker-desktop`).
- 8 GB RAM or more for Docker. Ollama uses about 2.5 GB with both models loaded.
- `kubectl`, `make`.

Every `make` target and every script in `scripts/` refuses any kube context except `docker-desktop`, and any namespace except `agno-demo`.

## Quickstart

```bash
make up       # deploy Postgres, Ollama (+ models), Aspire; wait until ready
make verify   # run the M0 checks: all lines should say PASS
make ports    # port-forward to localhost; Ctrl-C stops
```

The first `make up` downloads container images (Ollama's is 2.5 GB) and about 1.4 GB of models. On a slow network this takes 20+ minutes. Follow it with `make status` and `make logs C=ollama-pull`.

## Endpoints (after `make ports`)

| Service | URL | Notes |
| --- | --- | --- |
| Aspire dashboard | <http://localhost:18888> | Traces UI. No login. |
| Postgres | `localhost:5432` | user `agno`, password `agno`, db `agno`. pgvector on. |
| Ollama | <http://localhost:11434> | Models `qwen3:1.7b`, `gemma3:270m`. |

If port 18888 is taken (for example by another Aspire container), `make ports` warns you. Then run `make ports ASPIRE_UI_PORT=18898`.

Inside the cluster: `http://ollama:11434`, `postgres:5432`, OTLP gRPC `aspire-dashboard:18889`, OTLP HTTP `aspire-dashboard:18890`.

## Targets

| Target | What it does |
| --- | --- |
| `make up` | Deploy everything and wait. Safe to run again. |
| `make verify` | M0 checks. |
| `make status` | Pods, PVCs, services. |
| `make logs C=<name>` | Follow logs of a deployment or job. |
| `make pull-models` | Re-pull after editing `deploy/base/models.env`. |
| `make down` | Remove workloads. **Keeps** models and database data. |
| `make nuke` | Delete the namespace and **all** data. Asks first. |

## Models

`registry.ollama.ai` is blocked on this network, so models come from Hugging Face GGUF builds and get short aliases. Edit `deploy/base/models.env` (`<alias>=<source>`), then run `make pull-models`.
