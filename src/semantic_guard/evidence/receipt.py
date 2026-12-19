"""Tamper-evident execution receipt capture and verification."""

from __future__ import annotations

import copy
import hashlib
import os
import platform
import signal
import subprocess
import threading
import time
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from semantic_guard.core.envelope import validate_against_v2_schema
from semantic_guard.core.models import ContentDigest, EvidenceItem, EvidenceTier
from semantic_guard.core.strict_schema import StrictSchemaError, sha256_canonical

EXECUTION_RECEIPT_SCHEMA_VERSION = "semantic-guard-execution-receipt/v2"
DEFAULT_MAX_CAPTURE_BYTES = 4 * 1024 * 1024
DEFAULT_EXCERPT_CHARS = 4000
_READ_CHUNK_SIZE = 65_536


class ReceiptValidationError(ValueError):
    """Raised when an execution receipt fails schema or digest verification."""


def _utc_rfc3339() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _drain_stream(
    stream: BinaryIO,
    *,
    max_capture_bytes: int,
    result_box: dict[str, Any],
) -> None:
    """Hash the full stream while bounding buffered bytes in memory."""
    hasher = hashlib.sha256()
    total_bytes = 0
    captured = bytearray()
    truncated = False
    try:
        while True:
            chunk = stream.read(_READ_CHUNK_SIZE)
            if not chunk:
                break
            total_bytes += len(chunk)
            hasher.update(chunk)
            remaining = max_capture_bytes - len(captured)
            if remaining > 0:
                if len(chunk) <= remaining:
                    captured.extend(chunk)
                else:
                    captured.extend(chunk[:remaining])
                    truncated = True
            else:
                truncated = True
    finally:
        try:
            stream.close()
        except OSError:
            pass
    result_box["sha256"] = hasher.hexdigest()
    result_box["bytes"] = total_bytes
    result_box["truncated"] = truncated
    result_box["captured"] = bytes(captured)


def _terminate_process_tree(proc: subprocess.Popen[bytes]) -> None:
    """Best-effort termination of a timed-out subprocess and its descendants."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            proc.kill()


def _probe_git_state(cwd: Path) -> tuple[str | None, bool | None]:
    """Return ``(head_sha, is_dirty)`` if ``cwd`` is inside a Git working tree."""
    try:
        head_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if head_proc.returncode != 0:
            return (None, None)
        head_sha = head_proc.stdout.strip().lower()
        if len(head_sha) != 40 or not all(ch in "0123456789abcdef" for ch in head_sha):
            return (None, None)
        status_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if status_proc.returncode != 0:
            return (head_sha, None)
        return (head_sha, bool(status_proc.stdout.strip()))
    except (OSError, subprocess.SubprocessError):
        return (None, None)


def _safe_environment_info() -> dict[str, str]:
    """Capture minimal non-secret runtime metadata only."""
    return {
        "os_name": os.name,
        "platform": platform.platform(),
        "machine": platform.machine() or "unknown",
        "python_version": platform.python_version(),
    }


def _excerpt_text(data: bytes, excerpt_chars: int) -> str:
    if excerpt_chars <= 0 or not data:
        return ""
    return data.decode("utf-8", errors="replace")[:excerpt_chars]


def capture_command_receipt(
    command: Sequence[str],
    *,
    cwd: Path | str | None = None,
    timeout_seconds: float = 120.0,
    max_capture_bytes: int = DEFAULT_MAX_CAPTURE_BYTES,
    excerpt_chars: int = DEFAULT_EXCERPT_CHARS,
    env: Mapping[str, str] | None = None,
    receipt_id: str | None = None,
) -> dict[str, Any]:
    """Execute ``command`` directly (``shell=False``) and emit a sealed receipt."""
    if not command or not all(isinstance(part, str) for part in command):
        raise ValueError("command must be a non-empty sequence of strings")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    if max_capture_bytes < 0:
        raise ValueError("max_capture_bytes must be non-negative")

    work_dir = Path(cwd).resolve() if cwd is not None else Path.cwd().resolve()
    if not work_dir.is_dir():
        raise ValueError(f"cwd does not exist or is not a directory: {work_dir}")

    started_at = _utc_rfc3339()
    start_mono = time.monotonic()

    popen_kwargs: dict[str, Any] = {
        "cwd": work_dir,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "shell": False,
    }
    if env is not None:
        popen_kwargs["env"] = dict(env)
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(list(command), **popen_kwargs)

    stdout_box: dict[str, Any] = {}
    stderr_box: dict[str, Any] = {}
    stdout_thread = threading.Thread(
        target=_drain_stream,
        args=(proc.stdout,),
        kwargs={"max_capture_bytes": max_capture_bytes, "result_box": stdout_box},
        daemon=True,
    )
    stderr_thread = threading.Thread(
        target=_drain_stream,
        args=(proc.stderr,),
        kwargs={"max_capture_bytes": max_capture_bytes, "result_box": stderr_box},
        daemon=True,
    )
    stdout_thread.start()
    stderr_thread.start()

    timed_out = False
    try:
        exit_code: int | None = proc.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        exit_code = None
        _terminate_process_tree(proc)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    finally:
        stdout_thread.join(timeout=5)
        stderr_thread.join(timeout=5)

    duration_ms = max(0, int((time.monotonic() - start_mono) * 1000))
    finished_at = _utc_rfc3339()
    git_head_sha, git_dirty = _probe_git_state(work_dir)

    empty_sha = hashlib.sha256(b"").hexdigest()
    material: dict[str, Any] = {
        "schema_version": EXECUTION_RECEIPT_SCHEMA_VERSION,
        "receipt_id": receipt_id or f"receipt.{uuid.uuid4().hex[:24]}",
        "command": list(command),
        "cwd": str(work_dir),
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": duration_ms,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "stdout_sha256": str(stdout_box.get("sha256", empty_sha)),
        "stderr_sha256": str(stderr_box.get("sha256", empty_sha)),
        "stdout_bytes": int(stdout_box.get("bytes", 0)),
        "stderr_bytes": int(stderr_box.get("bytes", 0)),
        "stdout_truncated": bool(stdout_box.get("truncated", False)),
        "stderr_truncated": bool(stderr_box.get("truncated", False)),
        "stdout_excerpt": _excerpt_text(stdout_box.get("captured", b""), excerpt_chars),
        "stderr_excerpt": _excerpt_text(stderr_box.get("captured", b""), excerpt_chars),
        "git_head_sha": git_head_sha,
        "git_dirty": git_dirty,
        "environment": _safe_environment_info(),
    }
    sealed = {
        **material,
        "receipt_digest": {"algorithm": "sha256", "value": sha256_canonical(material)},
    }
    return verify_execution_receipt(sealed)


def verify_execution_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an execution receipt against its schema and recompute ``receipt_digest``."""
    if not isinstance(receipt, Mapping):
        raise ReceiptValidationError("Execution receipt must be a JSON object")
    try:
        validate_against_v2_schema("execution-receipt", receipt)
    except StrictSchemaError as exc:
        raise ReceiptValidationError(str(exc)) from exc

    material = copy.deepcopy(dict(receipt))
    recorded = material.pop("receipt_digest", None)
    expected = sha256_canonical(material)
    if not isinstance(recorded, Mapping) or recorded.get("value") != expected:
        raise ReceiptValidationError(
            "receipt_digest mismatch: execution receipt appears tampered"
        )
    return copy.deepcopy(dict(receipt))


def receipt_to_evidence_item(
    receipt: Mapping[str, Any],
    *,
    evidence_id: str | None = None,
) -> EvidenceItem:
    """Convert a verified execution receipt into an ``observed_tool`` EvidenceItem."""
    verified = verify_execution_receipt(receipt)
    receipt_id = str(verified["receipt_id"])
    digest_value = str(verified["receipt_digest"]["value"])
    cmd_display = " ".join(str(part) for part in verified["command"][:5])
    if verified["timed_out"]:
        outcome = "timed_out"
    else:
        outcome = f"exit_code={verified['exit_code']}"
    summary = f"Executed `{cmd_display}` ({outcome}, {verified['duration_ms']}ms)"
    return EvidenceItem(
        evidence_id=evidence_id or f"ev.{receipt_id}",
        tier=EvidenceTier.OBSERVED_TOOL,
        summary=summary,
        source_ref=f"receipt:{receipt_id}",
        digest=ContentDigest(value=digest_value),
        metadata={
            "exit_code": verified["exit_code"],
            "timed_out": verified["timed_out"],
            "git_head_sha": verified["git_head_sha"],
            "git_dirty": verified["git_dirty"],
            "stdout_sha256": verified["stdout_sha256"],
            "stderr_sha256": verified["stderr_sha256"],
            "stdout_truncated": verified["stdout_truncated"],
            "stderr_truncated": verified["stderr_truncated"],
        },
    )


__all__ = [
    "DEFAULT_EXCERPT_CHARS",
    "DEFAULT_MAX_CAPTURE_BYTES",
    "EXECUTION_RECEIPT_SCHEMA_VERSION",
    "ReceiptValidationError",
    "capture_command_receipt",
    "receipt_to_evidence_item",
    "verify_execution_receipt",
]
