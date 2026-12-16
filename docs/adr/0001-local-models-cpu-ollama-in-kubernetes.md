# Local models only, on CPU Ollama inside Kubernetes

All models run in an Ollama pod in Docker Desktop Kubernetes. We chose this over a cloud model for the Leader and over native Ollama on the host, because the goal is a self-contained cluster. Docker Desktop for Mac cannot give containers the Metal GPU, so inference is CPU-only and slow (a few tokens per second for a 4B model). We accept that for a demo.

## Considered Options

- Cloud Leader (Claude) plus local Analysts: better delegation, but needs a key and leaves the cluster.
- Native Ollama on the host: GPU-fast, but outside Kubernetes. It stays available through the `OLLAMA_HOST` setting for when speed matters.

## Consequences

- Small models (`qwen3:4b`, `gemma3:1b`) make delegation and tool calls less reliable. Traces will show this, which is part of the lesson.
- Docker Desktop needs about 16 GB RAM.
