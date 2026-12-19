"""Unified v2 CLI entrypoint for ``semantic-guard``."""

from semantic_guard.interfaces.cli_v2 import (
    EXIT_DISPOSITION_FAIL,
    EXIT_OK,
    EXIT_RUNTIME_ERROR,
    EXIT_USAGE_ERROR,
    build_parser,
    main,
)

__all__ = [
    "EXIT_DISPOSITION_FAIL",
    "EXIT_OK",
    "EXIT_RUNTIME_ERROR",
    "EXIT_USAGE_ERROR",
    "build_parser",
    "main",
]
