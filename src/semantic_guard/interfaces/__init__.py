"""Unified v2 CLI and 8-tool MCP server interfaces (lazy-loaded to isolate MCP deps)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "EXPECTED_TOOL_NAMES": ("semantic_guard.interfaces.mcp_v2", "EXPECTED_TOOL_NAMES"),
    "EXIT_DISPOSITION_FAIL": ("semantic_guard.interfaces.cli_v2", "EXIT_DISPOSITION_FAIL"),
    "EXIT_OK": ("semantic_guard.interfaces.cli_v2", "EXIT_OK"),
    "EXIT_RUNTIME_ERROR": ("semantic_guard.interfaces.cli_v2", "EXIT_RUNTIME_ERROR"),
    "EXIT_USAGE_ERROR": ("semantic_guard.interfaces.cli_v2", "EXIT_USAGE_ERROR"),
    "build_parser": ("semantic_guard.interfaces.cli_v2", "build_parser"),
    "cli_main": ("semantic_guard.interfaces.cli_v2", "main"),
    "mcp": ("semantic_guard.interfaces.mcp_v2", "mcp"),
    "mcp_main": ("semantic_guard.interfaces.mcp_v2", "main"),
}

__all__ = sorted(_LAZY_EXPORTS)


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    value = getattr(import_module(module_name), attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
