"""Cross-platform runner and cache manager for the unified Lean 4 kernel."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PINNED_LEAN_VERSION = "4.36.0"
TOOLCHAIN_DIR_NAME = f"leanprover--lean4---v{PINNED_LEAN_VERSION}"
EXECUTABLE_BASENAME = "semantic-guard-kernel"
KERNEL_LIBRARIES = ("ClaimScope", "WorkVocabulary", "Chain", "Production", "Epistemic")
KERNEL_ROOT_FILES = ("lakefile.toml", "lake-manifest.json", "lean-toolchain", "Main.lean")
SUPPORTED_OPERATIONS = frozenset(
    {
        "claim_scope",
        "production",
        "epistemic_evidence",
        "epistemic_invalidation",
    }
)


class KernelError(RuntimeError):
    """Base error for Lean kernel failures without leaking user documents."""


class KernelUnavailableError(KernelError):
    """Raised when Lean 4.36.0 toolchain or a valid cached binary is unavailable."""


class KernelExecutionError(KernelError):
    """Raised when kernel execution fails or returns malformed output."""


@dataclass(frozen=True)
class LeanToolchain:
    """Resolved paths to pinned ``lean`` and ``lake`` binaries."""

    bin_dir: Path
    lean: Path
    lake: Path
    version: str


@dataclass(frozen=True)
class KernelResult:
    """Validated result envelope returned by the unified Lean kernel."""

    operation: str
    output: dict[str, Any]
    mode: str  # "native" or "source"
    fingerprint: str


def _exe_suffix() -> str:
    return ".exe" if os.name == "nt" else ""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def kernel_root() -> Path:
    """Locate the unified ``kernel/`` directory in source or installed layouts."""
    # src/semantic_guard/formal/runner.py -> repo root is 3 levels up
    repo_candidate = Path(__file__).resolve().parents[3] / "kernel"
    if repo_candidate.is_dir():
        return repo_candidate
    pkg_candidate = Path(__file__).resolve().parents[1] / "kernel"
    if pkg_candidate.is_dir():
        return pkg_candidate
    raise FileNotFoundError("Could not locate unified Lean kernel directory")


def kernel_sources(root: Path | None = None) -> dict[str, bytes]:
    """Deterministically collect Lean kernel source files (excluding ``.lake``)."""
    base = root if root is not None else kernel_root()
    files: list[Path] = [base / name for name in KERNEL_ROOT_FILES]
    for lib in KERNEL_LIBRARIES:
        lib_dir = base / lib
        if lib_dir.is_dir():
            files.extend(sorted(lib_dir.glob("*.lean")))
    missing = [path.relative_to(base).as_posix() for path in files if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing kernel source files: {missing}")
    return {path.relative_to(base).as_posix(): path.read_bytes() for path in files}


def kernel_fingerprint(files: Mapping[str, bytes] | None = None) -> str:
    """Compute a stable SHA-256 fingerprint over all kernel source files."""
    source_map = files if files is not None else kernel_sources()
    manifest = {rel: _sha256_bytes(blob) for rel, blob in sorted(source_map.items())}
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(encoded)


def default_cache_root(*, os_name: str | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Return the platform-appropriate native kernel cache directory."""
    effective_os = os_name if os_name is not None else os.name
    effective_env = env if env is not None else os.environ
    if effective_os == "nt":
        local_app = effective_env.get("LOCALAPPDATA")
        if local_app:
            return Path(local_app) / "semantic-guard" / "kernel-v2"
        return Path.home() / "AppData" / "Local" / "semantic-guard" / "kernel-v2"
    return Path.home() / ".local" / "share" / "semantic-guard" / "kernel-v2"


def cache_destination(fingerprint: str, *, cache_root: Path | None = None) -> Path:
    """Return the fingerprint-addressed directory for a cached native binary."""
    root = cache_root if cache_root is not None else default_cache_root()
    tag = f"{platform.system()}-{platform.machine()}-{fingerprint}"
    return root / tag


def _minimal_subprocess_env(toolchain_bin: Path | None = None) -> dict[str, str]:
    """Pass only non-secret OS variables required by Lean/Lake subprocesses."""
    if os.name == "nt":
        keep = ("SYSTEMROOT", "COMSPEC", "PATHEXT", "USERPROFILE", "TEMP", "TMP", "LANG")
    else:
        keep = ("HOME", "TMPDIR", "LANG", "SDKROOT")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    if toolchain_bin is not None:
        base_path = os.environ.get("PATH", os.defpath)
        env["PATH"] = str(toolchain_bin) + os.pathsep + base_path
    elif "PATH" in os.environ:
        env["PATH"] = os.environ["PATH"]
    return env


def _probe_lean_version(lean_binary: Path) -> str | None:
    try:
        proc = subprocess.run(
            [str(lean_binary), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            env=_minimal_subprocess_env(lean_binary.parent),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def find_lean_toolchain(
    elan_home: Path | None = None,
    *,
    os_name: str | None = None,
    env: Mapping[str, str] | None = None,
) -> LeanToolchain | None:
    """Locate the pinned Lean 4.36.0 toolchain across Windows, macOS, and Linux."""
    effective_os = os_name if os_name is not None else os.name
    effective_env = env if env is not None else os.environ
    suffix = ".exe" if effective_os == "nt" else ""
    lean_name = f"lean{suffix}"
    lake_name = f"lake{suffix}"

    candidates: list[Path] = []
    if elan_home is not None:
        candidates.append(elan_home / "toolchains" / TOOLCHAIN_DIR_NAME / "bin")
    else:
        env_elan = effective_env.get("ELAN_HOME")
        if env_elan:
            candidates.append(Path(env_elan) / "toolchains" / TOOLCHAIN_DIR_NAME / "bin")
        candidates.append(Path.home() / ".elan" / "toolchains" / TOOLCHAIN_DIR_NAME / "bin")

    # A missing PATH in an explicitly supplied environment means no PATH search.
    # shutil.which(path=None) would consult the host process instead.
    search_path = effective_env.get("PATH", "") if env is not None else None
    path_lean = shutil.which(lean_name, path=search_path)
    if path_lean:
        candidates.append(Path(path_lean).resolve().parent)

    seen: set[Path] = set()
    for bin_dir in candidates:
        resolved = bin_dir
        if resolved in seen:
            continue
        seen.add(resolved)
        lean_path = resolved / lean_name
        lake_path = resolved / lake_name
        if not lean_path.is_file() or not lake_path.is_file():
            continue
        version = _probe_lean_version(lean_path)
        if version and f"version {PINNED_LEAN_VERSION}," in version:
            return LeanToolchain(
                bin_dir=resolved,
                lean=lean_path,
                lake=lake_path,
                version=PINNED_LEAN_VERSION,
            )
    return None


def _verify_cached_executable(site: Path) -> Path:
    """Validate that a cached native binary is not a symlink and matches its sha256."""
    exe = site / f"{EXECUTABLE_BASENAME}{_exe_suffix()}"
    receipt = site / "sha256"
    if (
        site.is_symlink()
        or exe.is_symlink()
        or receipt.is_symlink()
        or not exe.is_file()
        or not receipt.is_file()
    ):
        raise KernelUnavailableError("Cached Lean kernel binary is incomplete or unsafe")
    expected = receipt.read_text(encoding="ascii").strip()
    actual = _sha256_bytes(exe.read_bytes())
    if actual != expected:
        raise KernelUnavailableError("Cached Lean kernel binary digest mismatch")
    return exe


def _materialize_sources(work_dir: Path, files: Mapping[str, bytes]) -> None:
    for rel, blob in files.items():
        dest = work_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)


def _execute_process(
    argv: list[str],
    *,
    cwd: Path,
    stdin_bytes: bytes,
    timeout_seconds: float,
    env: Mapping[str, str],
) -> bytes:
    try:
        proc = subprocess.run(
            argv,
            input=stdin_bytes,
            cwd=cwd,
            env=dict(env),
            capture_output=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise KernelExecutionError("Lean kernel execution timed out") from exc
    except OSError as exc:
        raise KernelUnavailableError("Lean 4.36.0 toolchain not available") from exc
    if proc.returncode != 0:
        raise KernelExecutionError("Lean kernel execution failed")
    return proc.stdout


def build_native_kernel(
    *,
    cache_root: Path | None = None,
    elan_home: Path | None = None,
    timeout_seconds: float = 300.0,
) -> Path:
    """Compile the unified Lean kernel into the fingerprint-addressed native cache."""
    toolchain = find_lean_toolchain(elan_home)
    if toolchain is None:
        raise KernelUnavailableError(f"Lean {PINNED_LEAN_VERSION} toolchain not available")

    files = kernel_sources()
    fp = kernel_fingerprint(files)
    site = cache_destination(fp, cache_root=cache_root)
    if site.exists():
        return _verify_cached_executable(site)

    env = _minimal_subprocess_env(toolchain.bin_dir)
    with tempfile.TemporaryDirectory(prefix="sg-kernel-build-") as tmp:
        work = Path(tmp)
        _materialize_sources(work, files)
        _execute_process(
            [str(toolchain.lake), "build"],
            cwd=work,
            stdin_bytes=b"",
            timeout_seconds=timeout_seconds,
            env=env,
        )
        built_exe = work / ".lake" / "build" / "bin" / f"{EXECUTABLE_BASENAME}{_exe_suffix()}"
        if not built_exe.is_file():
            raise KernelExecutionError("Lean kernel build did not produce expected binary")

        site.parent.mkdir(parents=True, exist_ok=True)
        staged = site.parent / f".staging-{fp}-{os.getpid()}"
        if staged.exists():
            shutil.rmtree(staged)
        staged.mkdir(parents=True)
        target_exe = staged / f"{EXECUTABLE_BASENAME}{_exe_suffix()}"
        shutil.copy2(built_exe, target_exe)
        (staged / "sha256").write_text(
            _sha256_bytes(target_exe.read_bytes()) + "\n", encoding="ascii"
        )
        if site.exists():
            shutil.rmtree(staged)
        else:
            staged.replace(site)
    return _verify_cached_executable(site)


def run_kernel(
    operation: str,
    payload: Mapping[str, Any],
    *,
    force_source: bool = False,
    timeout_seconds: float = 30.0,
    cache_root: Path | None = None,
    elan_home: Path | None = None,
) -> KernelResult:
    """Run one typed operation on the unified Lean 4 kernel and return parsed JSON."""
    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(
            f"Unsupported kernel operation {operation!r}; expected one of {sorted(SUPPORTED_OPERATIONS)}"
        )

    files = kernel_sources()
    fp = kernel_fingerprint(files)
    site = cache_destination(fp, cache_root=cache_root)
    request_bytes = json.dumps(
        {"operation": operation, "payload": dict(payload)},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")

    if not force_source and (site.exists() or site.is_symlink()):
        exe = _verify_cached_executable(site)
        raw_out = _execute_process(
            [str(exe)],
            cwd=site,
            stdin_bytes=request_bytes,
            timeout_seconds=timeout_seconds,
            env=_minimal_subprocess_env(),
        )
        mode = "native"
    else:
        toolchain = find_lean_toolchain(elan_home)
        if toolchain is None:
            raise KernelUnavailableError(f"Lean {PINNED_LEAN_VERSION} toolchain not available")
        env = _minimal_subprocess_env(toolchain.bin_dir)
        with tempfile.TemporaryDirectory(prefix="sg-kernel-run-") as tmp:
            work = Path(tmp)
            _materialize_sources(work, files)
            # Build the entry module's imports. The library directories do
            # not have matching root modules such as ClaimScope.lean.
            _execute_process(
                [str(toolchain.lake), "build", "+Main"],
                cwd=work,
                stdin_bytes=b"",
                timeout_seconds=max(timeout_seconds, 120.0),
                env=env,
            )
            raw_out = _execute_process(
                [
                    str(toolchain.lake),
                    "env",
                    str(toolchain.lean),
                    "-DwarningAsError=true",
                    "--run",
                    "Main.lean",
                ],
                cwd=work,
                stdin_bytes=request_bytes,
                timeout_seconds=timeout_seconds,
                env=env,
            )
        mode = "source"

    try:
        parsed = json.loads(raw_out.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise KernelExecutionError("Lean kernel produced invalid JSON output") from exc
    if not isinstance(parsed, dict):
        raise KernelExecutionError("Lean kernel output must be a JSON object")
    return KernelResult(operation=operation, output=parsed, mode=mode, fingerprint=fp)


__all__ = [
    "EXECUTABLE_BASENAME",
    "KERNEL_LIBRARIES",
    "KERNEL_ROOT_FILES",
    "PINNED_LEAN_VERSION",
    "SUPPORTED_OPERATIONS",
    "TOOLCHAIN_DIR_NAME",
    "KernelError",
    "KernelExecutionError",
    "KernelResult",
    "KernelUnavailableError",
    "LeanToolchain",
    "build_native_kernel",
    "cache_destination",
    "default_cache_root",
    "find_lean_toolchain",
    "kernel_fingerprint",
    "kernel_root",
    "kernel_sources",
    "run_kernel",
]
