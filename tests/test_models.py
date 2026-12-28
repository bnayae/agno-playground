import pytest
from agno.models.ollama import Ollama

from agno_demo.config import Settings
from agno_demo.models import system1_model, system2_model


@pytest.mark.parametrize(
    "model",
    [
        system1_model(Settings.from_env({})),
        system2_model(Settings.from_env({}), think=False),
        system2_model(Settings.from_env({}), think=True),
    ],
    ids=["system1", "system2", "leader"],
)
def test_every_model_sends_the_context_length(model: Ollama) -> None:
    assert model.get_request_params()["options"] == {"num_ctx": 8192}


def test_think_off_is_still_sent() -> None:
    params = system2_model(Settings.from_env({}), think=False).get_request_params()
    assert params["think"] is False
