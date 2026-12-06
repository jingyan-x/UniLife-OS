"""One tool catalogue with OpenAI and MCP projections and argument validation."""
from __future__ import annotations
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from functools import cache
from math import isfinite
from typing import Any


GENERAL, VISION = "general", "vision"


class Permission(str, Enum):
    READ_ONLY = "READ_ONLY"
    WRITE_REVERSIBLE = "WRITE_REVERSIBLE"
    WRITE_CRITICAL = "WRITE_CRITICAL"


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict
    title: str
    scope: str
    permission: Permission
    handler: Callable[[dict, Any], str | dict]
    external: bool = False

    def openai(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": deepcopy(self.input_schema),
        }}

    def mcp(self) -> dict:
        return {
            "name": self.name, "title": self.title, "description": self.description,
            "inputSchema": deepcopy(self.input_schema),
            "annotations": {
                "readOnlyHint": self.permission is Permission.READ_ONLY,
                "destructiveHint": self.permission is Permission.WRITE_CRITICAL,
                "openWorldHint": self.external,
            },
        }

    def invoke(self, args: dict, context=None):
        return self.handler(args, context)


def tool(name, description, properties=None, required=(), *, title, scope, permission, handler, external=False) -> Tool:
    schema = _closed_schema({"type": "object", "properties": properties or {}, "required": list(required)})
    return Tool(name, description, schema, title, scope, permission, handler, external)


def general_tool(name, description, properties=None, required=(), *, title, permission, handler,
                 scope=GENERAL, external=False) -> Tool:
    # The general executor can persist an alert after any call, including domain queries.
    return tool(name, description, properties, required, title=title, scope=scope, permission=permission,
                handler=lambda args, _: handler(args), external=external)


def _closed_schema(schema: dict) -> dict:
    result = deepcopy(schema)
    if result.get("type") == "object":
        result.setdefault("additionalProperties", False)
        result["properties"] = {key: _closed_schema(value) for key, value in result.get("properties", {}).items()}
    if "items" in result:
        result["items"] = _closed_schema(result["items"])
    return result


class ToolRegistry:
    def __init__(self, tools: Iterable[Tool]):
        self._by_name: dict[str, Tool] = {}
        for definition in tools:
            if definition.name in self._by_name:
                raise ValueError(f"Duplicate tool: {definition.name}")
            self._by_name[definition.name] = definition

    def get(self, name: str) -> Tool | None:
        return self._by_name.get(name)

    def select(self, *scopes: str) -> tuple[Tool, ...]:
        return tuple(definition for definition in self._by_name.values() if definition.scope in scopes)

    def mcp_tools(self) -> list[dict]:
        """Project descriptors for discovery without invoking any tool."""
        return [definition.mcp() for definition in self._by_name.values()]


@cache
def tool_registry() -> ToolRegistry:
    """Assemble the catalogue after the tool modules' imports are complete."""
    from agent import campus_task_tools, opportunity_plan_tools, opportunity_tools, planning_tasks, submission_task
    from agent.tools import course, finance, health, todo, travel, vision

    return ToolRegistry(definition for group in (
        course.TOOLS, finance.TOOLS, health.TOOLS, todo.TOOLS, travel.TOOLS, vision.TOOLS,
        campus_task_tools.TOOLS, planning_tasks.TOOLS, opportunity_plan_tools.TOOLS,
        submission_task.TOOLS, opportunity_tools.TOOLS,
    ) for definition in group)


_JSON_TYPES = {
    "object": (dict,), "array": (list,), "string": (str,), "integer": (int,),
    "number": (int, float), "boolean": (bool,), "null": (type(None),),
}


def validate_arguments(value, schema: dict, path: str = "") -> None:
    """Validate the JSON Schema subset declared by UniLife tools."""
    kind = schema.get("type")
    location = path or "工具参数"
    if kind in _JSON_TYPES and type(value) not in _JSON_TYPES[kind]:
        raise ValueError(f"{location} 的类型必须为 {kind}。")
    if type(value) is float and not isfinite(value):
        raise ValueError(f"{location} 必须是有限数。")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{location} 的取值不在允许范围内。")

    if kind == "object":
        prefix = f"{path}." if path else ""
        for key in schema.get("required", ()):
            if key not in value:
                raise ValueError(f"缺少参数：{prefix}{key}。")
        properties = schema.get("properties", {})
        for key, member in value.items():
            if key in properties:
                validate_arguments(member, properties[key], f"{prefix}{key}")
            elif not schema.get("additionalProperties", False):
                raise ValueError(f"未知参数：{prefix}{key}。")
    elif kind == "array" and "items" in schema:
        for index, item in enumerate(value):
            validate_arguments(item, schema["items"], f"{location}[{index}]")
