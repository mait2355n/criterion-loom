"""A pinned Lean program. Documents only ever enter it via standard input."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLCHAIN = Path(os.environ.get("ELAN_HOME", Path.home() / ".elan")) / "toolchains/leanprover--lean4---v4.36.0"
LEAN = TOOLCHAIN / "bin/lean"
CACHE = Path.home() / ".local/share/semantic-guard/claim-scope-v1"
SCOPES = ("Resolve", "Impact", "Timeline", "Scope", "Discourse", "Narrative")


class EngineError(RuntimeError):
    """Raised without including the user's document or compiler output."""


def program() -> bytes:
    # Compose the same definitions for interpreter and native builds. No downloaded files.
    parts = ["import Std\nimport Lean.Data.Json\n"]
    for name in SCOPES:
        text = (HERE / f"{name}.lean").read_text(encoding="utf8")
        if name == "Scope":
            # Only the old CLI entry point is superseded. Its definitions stay intact.
            text, sep, _ = text.partition("\ndef main : IO Unit :=")
            if not sep:
                raise EngineError("Unexpected scope source")
        parts.append("\n".join(s for s in text.splitlines() if not s.startswith("import ")) + "\n")
    parts.append("def main : IO Unit := discourseMain\n")
    return "\n".join(parts).encode("utf8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def destination(code: bytes) -> Path:
    return CACHE / f"{platform.system()}-{platform.machine()}-{digest(code)}"


def execute(argv: list[str | Path], cwd: Path, data: bytes, timeout: int) -> bytes:
    env = {key: os.environ[key] for key in ("HOME", "PATH", "TMPDIR", "LANG", "SDKROOT") if key in os.environ}
    env.update(LEAN_PATH=str(cwd))
    try:
        proc = subprocess.run(
            [str(arg) for arg in argv],
            input=data,
            cwd=cwd,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise EngineError("Lean execution unavailable") from exc
    if proc.returncode != 0:
        raise EngineError("Lean command failed")
    return proc.stdout


def run(payload: dict, *, force_source: bool = False) -> tuple[dict, str, str]:
    code = program()
    site = destination(code)
    doc = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if not force_source and site.is_dir():
        exe = site / "claim-scope"
        receipt = site / "sha256"
        if (
            site.is_symlink()
            or exe.is_symlink()
            or receipt.is_symlink()
            or not exe.is_file()
            or not receipt.is_file()
        ):
            raise EngineError("Incomplete local build")
        if digest(exe.read_bytes()) != receipt.read_text(encoding="ascii").strip():
            raise EngineError("Local build mismatch")
        blob = execute([exe], site, doc, 10)
        method = "native"
    else:
        if not LEAN.is_file():
            raise EngineError("Lean 4.36.0 required")
        with tempfile.TemporaryDirectory(prefix="scope-lean-") as temp:
            here = Path(temp)
            (here / "Claims.lean").write_bytes(code)
            blob = execute([LEAN, "-DwarningAsError=true", "--run", "Claims.lean"], here, doc, 30)
        method = "source"
    try:
        result = json.loads(blob)
    except (UnicodeError, ValueError) as exc:
        raise EngineError("Unexpected Lean result") from exc
    required = (
        {"consistent", "anchors", "order", "edits", "rows", "broken_links"}
        if "text" in payload
        else {"claims", "changes"}
    )
    if "reviews" in payload:
        required = {"reviews"}
    if not isinstance(result, dict) or set(result) != required:
        raise EngineError("Invalid result envelope")
    return result, method, digest(code)
