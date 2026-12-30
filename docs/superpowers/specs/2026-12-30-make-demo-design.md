# `make demo`: start the whole demo with one command

Status: approved on 2026-12-30. Size: a small change.

**Why:** today the reader starts Docker Desktop, runs `make up`, runs `make ports`, and opens the pages. One command should do all of it, also when Docker is off.

**`make demo`** (`scripts/demo.sh`):

1. Refuse a wrong kube context or namespace, like every target.
2. Stop early when the port of the app is taken, or when the models run on this machine and Ollama does not answer.
3. Start Docker Desktop when Docker is off, and wait for Docker and for Kubernetes. Each wait has a limit and a clear message.
4. Run `make up`.
5. When the port of Aspire, Postgres or Ollama is taken, use another one and say so. This comes late, because containers of other projects start with Docker. (Added after the approval: the first live run showed the need.)
6. Run `make ports` until Ctrl-C. When the app and Aspire answer, open Aspire and `os.agno.com` in the browser.

**`make demo-down`:** scale all deployments to 0. The data, the models and the Services stay. `make demo` or `make up` brings the pods back, because the files in `deploy/base` say `replicas: 1`.

**Not goals:** `make demo` does not install anything, does not run an evaluation, and does not keep settings that `make up` resets.

## Approaches

- **A script that calls the existing targets (chosen).** `make up` and `make ports` stay the only place that knows how to deploy and forward.
- **Put the steps into `make up`.** Rejected: the tests and `make model-server` run `make up`, and they must not start Docker or open a browser.
