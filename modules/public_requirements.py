"""Optional public search. Only the user's designated public topic leaves the app."""
import json
import os
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from modules.submission_documents import MAX_REQUIREMENT_CHARS


def search_public_requirements(topic: str) -> list[dict[str, str]]:
    return search_public(topic, suffix=" 提交要求")


def search_public(topic: str, *, suffix: str = "", domain: str = "") -> list[dict[str, str]]:
    if not 1 <= len(topic) <= 180:
        raise ValueError("公开搜索主题须为 1–180 字。")
    return _public_sources("search", {
        "query": topic + suffix, "max_results": 3, "search_depth": "basic", "include_raw_content": "text",
        **({"include_domains": [domain]} if domain else {}),
    })


def read_public_notice(url: str) -> dict[str, str]:
    sources = _public_sources("extract", {"urls": [url], "format": "text"})
    if not sources:
        raise ValueError("暂时无法读取这个公开网页，请打开原文或导入新通知。")
    return sources[0]


def _public_sources(endpoint: str, payload: dict) -> list[dict[str, str]]:
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        raise ValueError("公开搜索尚未配置 Tavily，可以继续使用用户提供的材料。")
    request = Request(
        f"https://api.tavily.com/{endpoint}",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = response.read(1_000_001)
        if len(payload) > 1_000_000:
            raise ValueError("Search response too large")
        data = json.loads(payload)
        results = data["results"]
        if not isinstance(results, list):
            raise ValueError("Invalid search results")
    except (URLError, OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("公开资料服务暂不可用，可以继续使用已提供的材料。") from exc

    sources = []
    for item in results[:3]:
        if not isinstance(item, dict):
            continue
        url, body = item.get("url"), item.get("raw_content")
        if not isinstance(url, str) or len(url) > 1000 or not isinstance(body, str) or not body.strip():
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username is not None:
            continue
        title = item.get("title")
        body = body.strip()
        sources.append({
            "label": title.strip()[:150] if isinstance(title, str) and title.strip() else parsed.hostname,
            "url": url, "text": body[:MAX_REQUIREMENT_CHARS], "kind": "public",
            "notices": ["已带入原文前 6000 字，可打开链接核对全文。"] if len(body) > MAX_REQUIREMENT_CHARS else [],
        })
    return sources
