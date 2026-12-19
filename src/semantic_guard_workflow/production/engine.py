"""Thin adapter delegating production checks to the unified Lean 4 kernel runner."""

from __future__ import annotations

import hashlib

from semantic_guard.formal import KernelError, run_kernel


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()

EMPTY = {
    "ids": [],
    "parents": [],
    "roots": [],
    "unknown": [],
    "claims": [],
    "changed": [],
    "outputs": [],
    "declared": [],
    "observed": [],
    "probes": [],
    "chain": None,
    "reading": [],
}


class Unavailable(Exception):
    """Raised without forwarding user documents, paths, or compiler diagnostics."""


def run(payload: dict, *, source: bool = False) -> tuple[dict, str, str]:
    try:
        res = run_kernel("production", payload, force_source=source)
    except KernelError as exc:
        raise Unavailable from exc
    value = res.output
    if type(value) is not dict or set(value) != {"claims", "origins", "usage", "chain", "changed_axes"}:
        raise Unavailable
    return value, res.mode, res.fingerprint
