"""Configure the per-process model clients without storing credentials in SQLite."""

from typing import Literal
from urllib.parse import urlsplit

from anthropic import AsyncAnthropic
from fastapi import APIRouter, Request
from openai import AsyncOpenAI
from pydantic import SecretStr, model_validator
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.openai import OpenAIProvider

from .agents.harness import Models, RequestError
from .models.contracts import Contract, Text

router = APIRouter(prefix="/api/model-settings")


class Connection(Contract):
    base_url: Text
    protocol: Literal["openai", "anthropic"] = "openai"
    key: SecretStr

    @model_validator(mode="after")
    def validate_connection(self):
        endpoint = urlsplit(self.base_url)
        if (
            endpoint.scheme not in ("http", "https")
            or not endpoint.hostname
            or endpoint.username
            or endpoint.password
            or endpoint.query
            or endpoint.fragment
            or not self.key.get_secret_value().strip()
        ):
            raise ValueError("请填写有效的接口地址和密钥。")
        self.base_url = self.base_url.rstrip("/")
        if self.protocol == "anthropic":
            self.base_url = self.base_url.removesuffix("/v1")
        return self


class ModelConfig(Connection):
    fast: Text
    strong: Text


@router.get("")
def current(request: Request):
    return request.app.state.model_info


@router.post("/catalog")
async def catalog(value: Connection):
    client_class = AsyncAnthropic if value.protocol == "anthropic" else AsyncOpenAI
    try:
        async with client_class(
            base_url=value.base_url, api_key=value.key.get_secret_value(), timeout=10, max_retries=0
        ) as client:
            page = await client.models.list()
            return sorted({m.id for m in page.data if m.id})[:500]
    except Exception as exc:
        raise RequestError(
            502,
            "catalog_unavailable",
            "未读到模型列表。请核对密钥及地址，也可以直接填入平台控制台的模型 ID。",
        ) from exc


@router.put("")
def configure(value: ModelConfig, request: Request):
    args = dict(base_url=value.base_url, api_key=value.key.get_secret_value())
    if value.protocol == "anthropic":
        provider = AnthropicProvider(**args)
        models = Models(
            AnthropicModel(value.fast, provider=provider),
            AnthropicModel(value.strong, provider=provider),
        )
    else:
        provider = OpenAIProvider(**args)
        models = Models(
            OpenAIChatModel(value.fast, provider=provider),
            OpenAIChatModel(value.strong, provider=provider),
        )
    request.app.state.harness.models = models
    request.app.state.model_info = value.model_dump(exclude={"key"})
    return request.app.state.model_info


@router.post("/reset")
def reset(request: Request):
    request.app.state.harness.models = request.app.state.initial_models
    request.app.state.model_info = {}
    return {}
