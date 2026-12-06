"""Public tool exports for the general chat entry point."""
from agent.executor import execute_tool
from agent.schemas import GENERAL, VISION, tool_registry


def __getattr__(name: str):
    # Preserve the public imports without building the catalogue during package initialization.
    if name == "TOOL_SCHEMAS":
        return [definition.openai() for definition in tool_registry().select(GENERAL, VISION)]
    if name == "TOOL_DISPLAY_NAMES":
        return {definition.name: definition.title for definition in tool_registry().select(GENERAL, VISION)}
    raise AttributeError(name)

__all__ = ["TOOL_SCHEMAS", "TOOL_DISPLAY_NAMES", "execute_tool"]
