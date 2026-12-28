# The reader chooses where the models run

This extends ADR 0001. The Ollama pod in the cluster stays the default. With `make model-server M=host`, the app uses the Ollama that runs directly on the reader's machine, and the Ollama pod is not deployed. `make model-server M=cluster` goes back.

ADR 0001 accepted slow models on the CPU to keep everything inside the cluster. On a Mac with Apple silicon that is a high price: Docker Desktop cannot give the graphics chip to a container, but Ollama on the Mac uses it. The two evaluations that we measured on an M1 Pro with 32 GB took 47 and 23 seconds with Ollama on the Mac, and 187 and 110 seconds in the pod. All four runs used `qwen3:1.7b`. The machine was busy, so the exact factor is not certain.

## Considered Options

- Only the pod: one path to explain and to test, but slow, and Docker needs 6 GiB more memory.
- Only Ollama on the machine: fast on a Mac, but every reader must install Ollama, and a machine without a supported GPU gains little.
- Change the ConfigMap by hand after `make up`: no new files, but the next `make up` puts the old values back.
- A saved choice with a second kustomize folder: chosen.

## How it works

- `deploy/host/` is a kustomize folder on top of `deploy/base/`. It removes the Deployment, the Service and the pull Job of Ollama. It sets `OLLAMA_HOST` to `http://host.docker.internal:11434` and `SYSTEM2_MODEL` to `qwen3:1.7b`. The volume `ollama-data` stays.
- The choice is in `deploy/.model-server`, which git ignores. The variable `MODEL_SERVER` wins over the file. Without both, the choice is `cluster`. `scripts/model-server.sh show` is the one place with this rule.
- The scripts never install, start or stop the reader's Ollama. They ask before a download, and they never replace a model. A model that already has one of the short names is used as it is.

## Consequences

- With `host`, the demo is no longer only in the cluster. Lesson 0 describes `cluster`.
- Ollama on the machine must keep its default address, `127.0.0.1`, so that only this machine can reach it. Docker Desktop still leads the pod to it.
- We tested `host` only on a Mac with an M1 Pro and Docker Desktop. On Linux without Docker Desktop, the name `host.docker.internal` may not exist.
- `ollama pull` can stop with `http: no Location header in response` for models from Hugging Face (Ollama issue 20912). `scripts/model-server.sh pull` then downloads the small files of the model itself, checks their hash, and sends them to Ollama through its API. So it does not need to know where Ollama keeps its models.
- Nothing proves `host` in `make verify`. `scripts/verify-model-server.sh` does, and it must run when `deploy/` or the model settings change.
