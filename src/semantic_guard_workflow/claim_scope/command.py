"""CLI input is either a text argument or one UTF-8 JSON object."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import audit_claim_scope, error
from .validation import MAX_BYTES, Invalid, parse


def cli(text: str | None, filename: str | None) -> int:
    try:
        if text is not None:
            payload = {"text": text}
        elif filename is None or filename == "-":
            raw = getattr(sys.stdin, "buffer", sys.stdin).read(MAX_BYTES + 1)
            payload = parse(raw.encode() if isinstance(raw, str) else raw)
        else:
            with Path(filename).open("rb") as source:
                payload = parse(source.read(MAX_BYTES + 1))
        result = audit_claim_scope(payload)
    except Invalid as ex:
        result = error(str(ex))
    except OSError:
        result = error("read_failed")
    reply = json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n"
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(reply.encode("utf8"))
    else:
        sys.stdout.write(reply)
    if result["status"] == "ok":
        return 0
    return 1 if result["error"]["code"] in {"engine_unavailable", "read_failed"} else 2
