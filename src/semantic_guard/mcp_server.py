"""Unified v2 MCP server entrypoint for ``semantic-guard-mcp`` (8 tools)."""

from semantic_guard.interfaces.mcp_v2 import EXPECTED_TOOL_NAMES, main, mcp

__all__ = ["EXPECTED_TOOL_NAMES", "main", "mcp"]
