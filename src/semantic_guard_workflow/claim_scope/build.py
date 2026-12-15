"""Optional offline native build. Never called from the MCP tool or an audit."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .engine import (
    LEAN,
    TOOLCHAIN,
    EngineError,
    destination,
    digest,
    execute,
    program,
    run,
)


def build() -> dict:
    code = program()
    site = destination(code)
    empty = {"events": [], "through_end": True}
    if not LEAN.is_file():
        raise EngineError("Install the pinned Lean 4.36.0 toolchain first")
    if not site.exists():
        site.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".assemble-", dir=site.parent) as tmp:
            p = Path(tmp)
            (p / "Claims.lean").write_bytes(code)
            execute([LEAN, "-DwarningAsError=true", "-c", "Claims.c", "Claims.lean"], p, b"", 90)
            out = p / "dist"
            out.mkdir(mode=0o700)
            exe = out / "claim-scope"
            lib = execute([LEAN, "--print-libdir"], p, b"", 10).decode().strip()
            execute(
                # -leanshared disables static linkage. Lean 4.36.0 on Linux also needs
                # an explicit runtime dependency after the objects that reference it.
                [
                    TOOLCHAIN / "bin/leanc",
                    "-leanshared",
                    "-Xlinker", "-rpath", "-Xlinker", lib,
                    "-O1", "-o", exe, "Claims.c", "-lleanshared",
                ],
                p,
                b"",
                120,
            )
            actual = json.loads(execute([exe], p, json.dumps(empty).encode(), 10))
            if actual != {"claims": [], "changes": []}:
                raise EngineError("Native smoke check failed")
            (out / "sha256").write_text(digest(exe.read_bytes()) + "\n", encoding="ascii")
            os.rename(out, site)
    result, mode, used = run(empty)
    if result != {"claims": [], "changes": []} or mode != "native" or used != digest(code):
        raise EngineError("Native build inactive")
    return {
        "schema_version": "claim-scope-build/v1",
        "status": "ok",
        "engine": mode,
        "program_sha256": digest(code),
        "directory": str(site),
        "size": (site / "claim-scope").stat().st_size,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(build(), ensure_ascii=False))
    except (ValueError, EngineError, OSError) as exc:
        print(
            json.dumps({"schema_version": "claim-scope-build/v1", "status": "error", "error": type(exc).__name__})
        )
        raise SystemExit(1) from None
