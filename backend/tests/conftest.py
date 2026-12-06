import pytest
from pydantic_ai import models


@pytest.fixture(autouse=True)
def disable_paid_requests(monkeypatch):
    monkeypatch.setattr(models, "ALLOW_MODEL_REQUESTS", False)


@pytest.fixture
def anyio_backend():
    return "asyncio"
