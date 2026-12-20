"""Check the schemas and Lean kernel layout shipped with this installation."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from semantic_guard.core.envelope import KNOWN_V2_SCHEMA_NAMES, load_v2_schema
from semantic_guard.core.strict_schema import strict_json_loads
from semantic_guard.formal import (
    KERNEL_LIBRARIES,
    kernel_fingerprint,
    kernel_root,
    kernel_sources,
)

_THEOREM_PAT = re.compile(r"^\s*(?:private\s+)?(?:theorem|lemma)\s+", re.MULTILINE)
_EXPECTED_MIN_THEOREMS = {
    "ClaimScope": 94,
    "WorkVocabulary": 87,
    "Chain": 74,
    "Production": 17,
    "Epistemic": 10,
}
# The importer is intentionally absent from installed wheels. Keep the subset
# in sync with scripts/work_vocabulary.py, but take digests from this installation.
_VOCABULARY_MODULES = {
    "Claims.lean",
    "Conditions.lean",
    "Core.lean",
    "Decisions.lean",
    "Origin.lean",
    "Production.lean",
    "Reasoning.lean",
    "Use.lean",
}
_VOCABULARY_LOCK = "work-vocabulary.lock.json"


def verify_v2_schemas() -> dict[str, Any]:
    """Self-validate every closed v2 JSON schema against Draft 2020-12."""
    checked: list[str] = []
    errors: list[str] = []
    for name in sorted(KNOWN_V2_SCHEMA_NAMES):
        try:
            schema = load_v2_schema(name)
            Draft202012Validator.check_schema(schema)
            checked.append(name)
        except (OSError, ValueError, TypeError, RecursionError, SchemaError) as exc:
            errors.append(f"{name}: {exc}")
    return {
        "ok": not errors,
        "schema_count": len(checked),
        "schemas": checked,
        "errors": errors,
    }


def _vocabulary_hashes(root: Path) -> dict[str, str]:
    path = root.parent / _VOCABULARY_LOCK
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular lock file")
    lock = strict_json_loads(path.read_bytes())
    fields = {"repository", "commit", "version", "lean_toolchain", "sha256"}
    if not isinstance(lock, dict) or set(lock) != fields:
        raise ValueError("unexpected or missing lock fields")
    if lock["repository"] != "https://github.com/mait2355n/work-vocabulary":
        raise ValueError("unexpected repository")
    if not isinstance(lock["commit"], str) or not re.fullmatch(r"[a-f0-9]{40}", lock["commit"]):
        raise ValueError("invalid commit")
    if not isinstance(lock["version"], str) or not lock["version"].strip():
        raise ValueError("invalid version")
    toolchain = (root / "lean-toolchain").read_text(encoding="utf-8").strip()
    if not toolchain or lock["lean_toolchain"] != toolchain:
        raise ValueError("lean_toolchain differs from kernel/lean-toolchain")
    hashes = lock["sha256"]
    if not isinstance(hashes, dict) or set(hashes) != _VOCABULARY_MODULES:
        raise ValueError("sha256 must list exactly the required WorkVocabulary modules")
    return hashes


def _verify_work_vocabulary(root: Path) -> dict[str, Any]:
    """Check local consistency only. No upstream lookup or Lean execution."""
    library = root / "WorkVocabulary"
    if root.is_symlink() or library.is_symlink() or not library.is_dir():
        raise ValueError("expected a regular kernel/WorkVocabulary directory")
    files = {p.relative_to(library).as_posix(): p for p in library.rglob("*.lean")}
    for name, path in files.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"expected a regular WorkVocabulary file: {name}")
    errors: list[str] = []
    for name in sorted(files.keys() - _VOCABULARY_MODULES):
        errors.append(f"unexpected WorkVocabulary module: {name}")
    for name in sorted(_VOCABULARY_MODULES - files.keys()):
        errors.append(f"missing WorkVocabulary module: {name}")
    matched = 0
    try:
        hashes = _vocabulary_hashes(root)
        for name in sorted(_VOCABULARY_MODULES & files.keys()):
            if hashlib.sha256(files[name].read_bytes()).hexdigest() != hashes[name]:
                errors.append(f"{_VOCABULARY_LOCK}: SHA-256 mismatch for {name}")
            else:
                matched += 1
    except (ValueError, OSError) as exc:
        errors.append(f"{_VOCABULARY_LOCK}: {exc}")
    return {"ok": not errors, "module_count": matched, "errors": errors}


def verify_kernel_integrity() -> dict[str, Any]:
    """Check kernel libraries, bundled vocabulary, theorem counts, and fingerprint."""
    errors: list[str] = []
    counts: dict[str, int] = {}
    fp = ""
    vocabulary = None
    try:
        root = kernel_root()
        vocabulary = _verify_work_vocabulary(root)
        errors.extend(vocabulary["errors"])
        lakefile = (root / "lakefile.toml").read_text(encoding="utf-8")
        for lib in KERNEL_LIBRARIES:
            if f'name = "{lib}"' not in lakefile:
                errors.append(f"lakefile.toml missing library declaration for {lib}")
            if not (root / lib).is_dir():
                errors.append(f"missing kernel library directory: {lib}")
        for lean_file in sorted(root.rglob("*.lean")):
            lib = lean_file.relative_to(root).parts[0]
            text = lean_file.read_text(encoding="utf-8")
            counts[lib] = counts.get(lib, 0) + len(_THEOREM_PAT.findall(text))
        for lib, minimum in _EXPECTED_MIN_THEOREMS.items():
            actual = counts.get(lib, 0)
            if actual < minimum:
                errors.append(f"{lib} theorem count {actual} < expected minimum {minimum}")
        fp = kernel_fingerprint(kernel_sources(root))
    except (OSError, ValueError, RuntimeError) as exc:
        errors.append(str(exc))
        if vocabulary is None:
            vocabulary = {"ok": False, "module_count": 0, "errors": [str(exc)]}

    return {
        "ok": not errors,
        "fingerprint": fp,
        "work_vocabulary": vocabulary,
        "theorem_counts": counts,
        "total_theorems": sum(counts.values()),
        "errors": errors,
    }


def run_quality_checks(
    *,
    include_fixtures: bool = False,
    include_metamorphic: bool = False,
) -> dict[str, Any]:
    """Report installed resources, or a migration error for the old test options."""
    if include_fixtures or include_metamorphic:
        return {
            "ok": False,
            "code": "regression_suite_moved",
            "error": (
                "No regression tests ran. Use 'semantic-guard verify' to check this installation. "
                "Fixture and metamorphic checks now run in the separate repository-tests suite."
            ),
            "guide": "https://github.com/mait2355n/repository-tests/tree/main/criterion-loom",
        }

    schemas = verify_v2_schemas()
    kernel = verify_kernel_integrity()
    return {
        "schemas": schemas,
        "kernel": kernel,
        "ok": bool(schemas["ok"]) and bool(kernel["ok"]),
    }


__all__ = [
    "run_quality_checks",
    "verify_kernel_integrity",
    "verify_v2_schemas",
]
