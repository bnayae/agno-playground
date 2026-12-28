"""Ollama model factories."""

from agno.models.ollama import Ollama

from agno_demo.config import Settings

# A CPU tool loop on qwen3:1.7b takes 1-2 min; give the client room.
OLLAMA_TIMEOUT_S = 300
# gemma3:270m answers one question in 1-3 s. A profile is 4 questions x up to 2 tries,
# which must fit the 180 s curl limit in `make profile` and verify-m2.sh.
SYSTEM1_TIMEOUT_S = 15
# Sent with every request: an Ollama outside the cluster can pick a default
# that is too small for the tool prompts. Same value as in deploy/base/ollama.yaml.
OLLAMA_CONTEXT = 8192


def system2_model(settings: Settings, *, think: bool) -> Ollama:
    """System 2 model. Analysts pass think=False to save CPU; the Leader keeps thinking."""
    return Ollama(
        id=settings.system2_model,
        host=settings.ollama_host,
        timeout=OLLAMA_TIMEOUT_S,
        options={"num_ctx": OLLAMA_CONTEXT},
        request_params=None if think else {"think": False},
    )


def system1_model(settings: Settings) -> Ollama:
    """System 1 model: no tools, no thinking; typed answers through the output schema."""
    return Ollama(
        id=settings.system1_model,
        host=settings.ollama_host,
        timeout=SYSTEM1_TIMEOUT_S,
        options={"num_ctx": OLLAMA_CONTEXT},
    )
