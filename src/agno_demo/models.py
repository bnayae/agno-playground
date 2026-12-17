"""Ollama model factories."""

from agno.models.ollama import Ollama

from agno_demo.config import Settings

# A CPU tool loop on qwen3:1.7b takes 1-2 min; give the client room.
OLLAMA_TIMEOUT_S = 300


def system2_model(settings: Settings, *, think: bool) -> Ollama:
    """System 2 model. Analysts pass think=False to save CPU; the Leader keeps thinking."""
    return Ollama(
        id=settings.system2_model,
        host=settings.ollama_host,
        timeout=OLLAMA_TIMEOUT_S,
        request_params=None if think else {"think": False},
    )
