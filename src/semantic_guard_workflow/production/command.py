"""Read one JSON event. Do not print the raw document on failure."""

from __future__ import annotations

import sys
from pathlib import Path

from . import audit_production, error
from .validation import MAX_BYTES, canonical, parse


def cli(path: str | None) -> int:
    try:
        if path in ("-", None):
            raw = getattr(sys.stdin, "buffer", sys.stdin).read(MAX_BYTES + 1)
            raw = raw.encode() if isinstance(raw, str) else raw
        else:
            with Path(path).open("rb") as f:
                raw = f.read(MAX_BYTES + 1)
        result = audit_production(parse(raw))
    except (ValueError, RecursionError, OverflowError):
        result = error("invalid_input")
    except OSError:
        result = error("read_failed")
    blob = canonical(result) + b"\n"
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(blob)
    else:
        sys.stdout.write(blob.decode())
    if result["status"] == "ok":
        return 0
    return 2 if result["error"]["code"] == "invalid_input" else 1
