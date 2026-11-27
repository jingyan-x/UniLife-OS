"""OpenAI-compatible provider configuration and transport."""
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from openai import APIConnectionError, APIStatusError, APITimeoutError, DefaultHttpxClient, OpenAI

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from config import DOUBAO_API_KEY, DOUBAO_BASE_URL, DOUBAO_VISION_MODEL

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_COMPLETION_LIMIT_HOSTS = {"api.openai.com", "api.moonshot.cn", "api.moonshot.ai"}


@dataclass(frozen=True)
class ProviderPreset:
    base_url: str
    chat_model: str
    vision_model: str | None = None


PROVIDER_PRESETS = {
    "OpenAI": ProviderPreset("https://api.openai.com/v1", "gpt-5-mini", "gpt-5-mini"),
    "DeepSeek": ProviderPreset("https://api.deepseek.com", "deepseek-v4-flash"),
    "通义千问 · 阿里云百炼": ProviderPreset("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", "qwen3-vl-plus"),
    "豆包 · 火山方舟": ProviderPreset("https://ark.cn-beijing.volces.com/api/v3", "doubao-seed-2-1-pro-260915",
                                     "doubao-seed-2-1-pro-260915"),
    "Kimi · 月之暗面": ProviderPreset("https://api.moonshot.cn/v1", "kimi-k2.6", "kimi-k2.6"),
    "智谱 GLM": ProviderPreset("https://open.bigmodel.cn/api/paas/v4", "glm-5", ""),
    "硅基流动": ProviderPreset("https://api.siliconflow.cn/v1", "deepseek-ai/DeepSeek-V4-Flash", ""),
    "Ollama · 本机": ProviderPreset("http://localhost:11434/v1", "", ""),
}


@dataclass(frozen=True)
class ModelSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)

    @classmethod
    def parse(cls, base_url: str, model: str, api_key: str) -> "ModelSettings":
        base_url, model, api_key = (value.strip() for value in (base_url, model, api_key))
        try:
            endpoint = urlsplit(base_url)
            endpoint.port
        except ValueError as exc:
            raise ValueError("Base URL 格式无效。") from exc
        local = endpoint.hostname in _LOCAL_HOSTS
        secure = endpoint.scheme == "https" or (local and endpoint.scheme == "http")
        if (not secure or not endpoint.hostname or endpoint.username is not None
                or endpoint.query or endpoint.fragment or any(char.isspace() for char in base_url)):
            raise ValueError("请输入 HTTPS Base URL，本机 localhost 可使用 HTTP。")
        if endpoint.path.rstrip("/").endswith("/chat/completions"):
            raise ValueError("Base URL 请填写接口前缀，例如 https://api.openai.com/v1。")
        if not model or len(model) > 200:
            raise ValueError("请输入模型 ID（最多 200 字符）。")
        if not api_key and not local:
            raise ValueError("请输入 API Key。")
        if any(char.isspace() for char in api_key):
            raise ValueError("API Key 不能包含空白字符。")
        return cls(base_url.rstrip("/"), model, api_key or "local")

    def connect(self) -> OpenAI:
        local = urlsplit(self.base_url).hostname in _LOCAL_HOSTS
        http_client = DefaultHttpxClient(trust_env=False) if local else None
        return OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=25.0, max_retries=0,
                      http_client=http_client)

    def completion_limit(self, tokens: int) -> dict[str, int]:
        field = "max_completion_tokens" if urlsplit(self.base_url).hostname in _COMPLETION_LIMIT_HOSTS else "max_tokens"
        return {field: tokens}


DEFAULT_CHAT = ModelSettings(DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, DEEPSEEK_API_KEY)
DEFAULT_VISION = ModelSettings(DOUBAO_BASE_URL, DOUBAO_VISION_MODEL, DOUBAO_API_KEY)


def provider_error(exc: Exception) -> str:
    if isinstance(exc, APITimeoutError):
        return "模型响应超时，请重试。"
    if isinstance(exc, APIConnectionError):
        return "无法连接模型服务，请检查 Base URL 和网络。"
    if isinstance(exc, APIStatusError):
        status = exc.status_code
        if status in (401, 403):
            return "模型服务拒绝授权，请检查 API Key 和模型权限。"
        if status == 429:
            return "模型服务已限流或额度不足，请稍后重试或切换模型。"
        if status in (400, 404, 422):
            return f"模型服务拒绝了请求（HTTP {status}），请检查模型 ID、接口和能力。"
        return f"模型服务暂不可用（HTTP {status}）。"
    return "模型服务返回了无法处理的响应。"
