"""Local pinned Lean proofs and evaluation. Input is inert JSON on stdin."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

KERNEL = Path(__file__).resolve().parent / "kernel"
BIN = Path(os.environ.get("ELAN_HOME", Path.home() / ".elan")) / "toolchains/leanprover--lean4---v4.36.0/bin"
CACHE = Path.home() / ".local/share/semantic-guard/production-v1"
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
    """Do not forward the document, user paths or compiler diagnostics."""


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def sources() -> dict[str, bytes]:
    # Do not load .lake, build scripts from the working directory, or additional dependencies.
    files = [KERNEL / f for f in ("lakefile.toml", "lake-manifest.json", "lean-toolchain", "Main.lean")]
    for folder in ("WorkVocabulary", "Chain", "Production"):
        files.extend(sorted((KERNEL / folder).glob("*.lean")))
    return {p.relative_to(KERNEL).as_posix(): p.read_bytes() for p in files}


def fingerprint(files: dict[str, bytes]) -> str:
    return sha(json.dumps({k: sha(v) for k, v in files.items()}, sort_keys=True).encode())


def target(revision: str) -> Path:
    return CACHE / f"{platform.system()}-{platform.machine()}-{revision}"


def command(args, folder: Path, data: bytes = b"", timeout=30) -> bytes:
    env = {key: os.environ[key] for key in ("HOME", "TMPDIR", "LANG", "SDKROOT") if key in os.environ}
    env["PATH"] = str(BIN) + os.pathsep + os.defpath
    try:
        run = subprocess.run(
            [str(v) for v in args],
            input=data,
            capture_output=True,
            cwd=folder,
            timeout=timeout,
            env=env,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise Unavailable from exc
    if run.returncode:
        raise Unavailable
    return run.stdout


def prepare(folder: Path, files: dict[str, bytes]) -> None:
    for rel, blob in files.items():
        dest = folder / rel
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(blob)
    if b"version 4.36.0," not in command([BIN / "lean", "--version"], folder):
        raise Unavailable


def executable(site: Path) -> Path:
    path = site / "checkpoint"
    stamp = site / "sha256"
    if (
        site.is_symlink()
        or path.is_symlink()
        or stamp.is_symlink()
        or not path.is_file()
        or not stamp.is_file()
    ):
        raise Unavailable
    if sha(path.read_bytes()) != stamp.read_text(encoding="ascii").strip():
        raise Unavailable
    return path


def run(payload: dict, *, source=False) -> tuple[dict, str, str]:
    files = sources()
    revision = fingerprint(files)
    folder = target(revision)
    raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
    if not source and (folder.exists() or folder.is_symlink()):
        result = command([executable(folder)], folder, raw, 15)
        mode = "native"
    else:
        # Cold fallback builds only module interfaces, entirely under the temporary directory.
        with tempfile.TemporaryDirectory(prefix="production-lean-") as tmp:
            work = Path(tmp)
            prepare(work, files)
            command([BIN / "lake", "build", "Production.Reading", "Chain.Preview"], work, timeout=100)
            result = command(
                [BIN / "lake", "env", "lean", "-DwarningAsError=true", "--run", "Main.lean"], work, raw
            )
        mode = "source"
    try:
        value = json.loads(result)
        if type(value) is not dict or set(value) != {"claims", "origins", "usage", "chain", "changed_axes"}:
            raise Unavailable
    except (ValueError, UnicodeError) as exc:
        raise Unavailable from exc
    return value, mode, revision
