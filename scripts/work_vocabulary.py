"""Check or update the Lean sources vendored from Work Vocabulary. No network I/O."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "kernel" / "WorkVocabulary"
LOCK = ROOT / "work-vocabulary.lock.json"
ORIGIN = "https://github.com/mait2355n/work-vocabulary"
NAMES = tuple(
    f"{name}.lean"
    for name in (
        "Claims",
        "Conditions",
        "Core",
        "Decisions",
        "Origin",
        "Production",
        "Reasoning",
        "Use",
    )
)


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "-C", str(root), *args],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"},
    )


def revision(source: Path, ref: str) -> str:
    return (
        git(source, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
        .decode()
        .strip()
    )


def toolchain() -> str:
    return (ROOT / "kernel" / "lean-toolchain").read_text(encoding="utf-8").strip()


def manifest(commit: str, version: str, files: dict[str, bytes]) -> dict:
    if (
        not re.fullmatch(r"[a-f0-9]{40}", commit)
        or not isinstance(version, str)
        or not version.strip()
    ):
        raise ValueError("Invalid source commit or version")
    return {
        "repository": ORIGIN,
        "commit": commit,
        "version": version,
        "lean_toolchain": toolchain(),
        "sha256": {name: hashlib.sha256(files[name]).hexdigest() for name in NAMES},
    }


def read_source(source: Path, ref: str) -> tuple[dict, dict[str, bytes]]:
    commit = revision(source, ref)

    def read(path: str) -> bytes:
        if not git(source, "ls-tree", commit, "--", path).startswith(b"100644 blob "):
            raise ValueError(f"Expected a regular file in {commit}: {path}")
        return git(source, "cat-file", "blob", f"{commit}:{path}")

    package = tomllib.loads(read("lakefile.toml").decode())
    if package["name"] != "work_vocabulary":
        raise ValueError("Expected the work_vocabulary Lake package")
    if read("lean-toolchain").decode().strip() != toolchain():
        raise ValueError("Lean toolchains differ")
    files = {name: read("WorkVocabulary/" + name) for name in NAMES}
    # A new import must not silently make the bundled subset incomplete.
    modules = {"WorkVocabulary." + Path(name).stem for name in NAMES}
    for name, data in files.items():
        for module in re.findall(
            r"^\s*(?:public\s+)?import\s+(WorkVocabulary(?:\.\w+)*)",
            data.decode(),
            re.MULTILINE,
        ):
            if module not in modules:
                raise ValueError(
                    f"{name} imports a module outside the bundled subset: {module}"
                )
    return manifest(commit, package["version"], files), files


def local() -> dict:
    if any(p.is_symlink() for p in (LOCK, LIBRARY, LIBRARY.parent)):
        raise ValueError("Expected regular local paths")
    lock = json.loads(LOCK.read_bytes())
    if {p.name for p in LIBRARY.glob("*.lean")} != set(NAMES):
        raise ValueError("Unexpected or missing WorkVocabulary modules")
    files = {}
    for name in NAMES:
        path = LIBRARY / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular file: {name}")
        files[name] = path.read_bytes()
    current = manifest(lock["commit"], lock["version"], files)
    if current != lock:
        changed = [
            name
            for name in NAMES
            if current["sha256"][name] != lock["sha256"].get(name)
        ]
        raise ValueError(
            "Local sources differ from the lock: " + (", ".join(changed) or LOCK.name)
        )
    return current


def replace(path: Path, contents: bytes) -> None:
    """Replace a single tracked file via the same filesystem."""
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        new = Path(folder) / path.name
        new.write_bytes(contents)
        os.replace(new, path)


def update(source: Path, ref: str) -> dict:
    previous = local()
    if git(
        ROOT,
        "status",
        "--porcelain",
        "--",
        LOCK.name,
        "kernel/WorkVocabulary",
        "kernel/lean-toolchain",
    ):
        raise ValueError("Commit or restore local vocabulary changes before updating")
    target, files = read_source(source, ref)
    if previous == target:
        return previous
    pending = {LIBRARY / name: files[name] for name in NAMES}
    pending[LOCK] = (json.dumps(target, indent=2) + "\n").encode()
    originals = {path: path.read_bytes() for path in pending}
    if local() != previous:
        raise ValueError("Local vocabulary changed during update")
    written = []
    try:
        for path, data in pending.items():
            if data == originals[path]:
                continue
            if path.read_bytes() != originals[path]:
                raise ValueError(f"Concurrent edit: {path.name}")
            replace(path, data)
            written.append(path)
        if local() != target:
            raise ValueError("Updated source verification failed")
    except BaseException:
        for path in reversed(written):
            if path.read_bytes() == pending[path]:
                replace(path, originals[path])
        raise
    print(
        "Review the changes to kernel/WorkVocabulary and work-vocabulary.lock.json together."
    )
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser(
        "check", help="Check the local lock and optionally its recorded source"
    )
    check.add_argument("--source", type=Path, help="Local work-vocabulary clone")
    change = sub.add_parser("update", help="Copy a selected commit from a local clone")
    change.add_argument("--source", type=Path, required=True)
    change.add_argument(
        "--ref", required=True, help="Explicit source commit, tag or branch"
    )
    args = parser.parse_args()
    try:
        if args.action == "update":
            lock = update(args.source, args.ref)
        else:
            lock = local()
            if args.source:
                remote, _ = read_source(args.source, lock["commit"])
                if remote != lock:
                    raise ValueError("Pinned source differs from the local lock")
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        subprocess.CalledProcessError,
    ) as exc:
        parser.exit(1, f"work-vocabulary: {exc}\n")
    print(
        f"Work Vocabulary {lock['version']} @ {lock['commit']} ({len(NAMES)} modules)"
    )


if __name__ == "__main__":
    main()
