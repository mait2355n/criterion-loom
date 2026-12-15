"""Explicit offline build. It is never performed by the MCP or a normal audit."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .engine import (
    BIN,
    EMPTY,
    Unavailable,
    command,
    executable,
    fingerprint,
    prepare,
    run,
    sha,
    sources,
    target,
)


def build() -> dict:
    files = sources()
    rev = fingerprint(files)
    site = target(rev)
    if not site.exists():
        site.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".building-", dir=site.parent) as tmp:
            folder = Path(tmp)
            prepare(folder, files)
            command([BIN / "lake", "build", "checkpoint"], folder, timeout=180)
            lib = command([BIN / "lean", "--print-libdir"], folder).decode().strip()
            objects = sorted((folder / ".lake/build/ir").rglob("*.c.o.export"))
            if not objects:
                raise Unavailable
            draft = folder / "install"
            draft.mkdir(mode=0o700)
            exe = draft / "checkpoint"
            command(
                # -leanshared disables static linkage. Lean 4.36.0 on Linux also needs
                # an explicit runtime dependency after the objects that reference it.
                [
                    BIN / "leanc",
                    "-leanshared",
                    "-Xlinker", "-rpath", "-Xlinker", lib,
                    "-O1", "-o", exe, *objects, "-lleanshared",
                ],
                folder,
                timeout=90,
            )
            check = json.loads(command([exe], draft, json.dumps(EMPTY).encode()))
            if check["claims"] or check["usage"]["review"] or check["chain"] is not None:
                raise Unavailable
            (draft / "sha256").write_text(sha(exe.read_bytes()) + "\n", encoding="ascii")
            os.rename(draft, site)
    value, method, version = run(EMPTY)
    if method != "native" or version != rev or value["origins"]:
        raise Unavailable
    path = executable(site)
    return {
        "schema_version": "production-build/v1",
        "status": "ok",
        "engine": method,
        "program_sha256": rev,
        "executable_sha256": sha(path.read_bytes()),
        "bytes": path.stat().st_size,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(build()))
    except (Unavailable, OSError, ValueError, KeyError):
        print(
            json.dumps(
                {
                    "schema_version": "production-build/v1",
                    "status": "error",
                    "error": {"code": "build_failed"},
                }
            )
        )
        raise SystemExit(1)
