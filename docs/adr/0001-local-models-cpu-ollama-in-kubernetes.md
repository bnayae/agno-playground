# Local models only, on CPU Ollama inside Kubernetes

All models run in an Ollama pod in Docker Desktop Kubernetes. We chose this over a cloud model for the Leader and over native Ollama on the host, because the goal is a self-contained cluster. Docker Desktop for Mac cannot give containers the Metal GPU, so inference is CPU-only and slow (still slow on CPU, so we use the smallest models that keep the features: tool calls, thinking and structured output). We accept that for a demo.

## Considered Options

- Cloud Leader (Claude) plus local Analysts: better delegation, but needs a key and leaves the cluster.
- Native Ollama on the host: GPU-fast, but outside Kubernetes. It stays available through the `OLLAMA_HOST` setting for when speed matters.

## Consequences

- Small models (`qwen3:1.7b`, `gemma3:270m`) make delegation and tool calls less reliable. Traces will show this, which is part of the lesson.
- Ollama needs about 2.5 GB RAM with both models loaded. Docker Desktop at about 11.7 GB is enough.
- `registry.ollama.ai` is blocked on this network (connections are cut; observed 2026-12-16). Models come from Hugging Face GGUF builds (`hf.co/unsloth/...`) and get short aliases with `ollama cp`. Agents only use the aliases. The list lives in `deploy/base/models.env`.
