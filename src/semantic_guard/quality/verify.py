"""Unified quality verification for schemas, Lean kernel layout, fixtures, and metamorphic checks."""

from __future__ import annotations

import re
from typing import Any

from jsonschema import Draft202012Validator

from semantic_guard.core.envelope import KNOWN_V2_SCHEMA_NAMES, load_v2_schema
from semantic_guard.formal import KERNEL_LIBRARIES, kernel_fingerprint, kernel_root

_THEOREM_PAT = re.compile(r"^\s*(?:private\s+)?(?:theorem|lemma)\s+", re.M)
_EXPECTED_MIN_THEOREMS = {
    "ClaimScope": 94,
    "WorkVocabulary": 87,
    "Chain": 74,
    "Production": 17,
    "Epistemic": 10,
}


def verify_v2_schemas() -> dict[str, Any]:
    """Self-validate every closed v2 JSON schema against Draft 2020-12."""
    checked: list[str] = []
    errors: list[str] = []
    for name in sorted(KNOWN_V2_SCHEMA_NAMES):
        try:
            schema = load_v2_schema(name)
            Draft202012Validator.check_schema(schema)
            checked.append(name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    return {
        "ok": not errors,
        "schema_count": len(checked),
        "schemas": checked,
        "errors": errors,
    }


def verify_kernel_integrity() -> dict[str, Any]:
    """Check unified Lean 4 kernel libraries, theorem floor counts, and fingerprint."""
    errors: list[str] = []
    counts: dict[str, int] = {}
    fp = ""
    try:
        root = kernel_root()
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
        fp = kernel_fingerprint()
    except Exception as exc:
        errors.append(str(exc))

    return {
        "ok": not errors,
        "fingerprint": fp,
        "theorem_counts": counts,
        "total_theorems": sum(counts.values()),
        "errors": errors,
    }


def run_quality_checks(
    *,
    include_fixtures: bool = False,
    include_metamorphic: bool = False,
) -> dict[str, Any]:
    """Execute v2 quality checks and return a structured summary."""
    schemas = verify_v2_schemas()
    kernel = verify_kernel_integrity()
    report: dict[str, Any] = {
        "schemas": schemas,
        "kernel": kernel,
    }
    ok = bool(schemas["ok"]) and bool(kernel["ok"])

    if include_fixtures:
        from semantic_guard_workflow.evaluation import evaluate_fixture_tree

        fixtures = evaluate_fixture_tree(include_passed=False)
        fixtures_ok = fixtures.get("failed", 1) == 0
        report["fixtures"] = fixtures
        ok = ok and fixtures_ok

    if include_metamorphic:
        from semantic_guard_workflow.metamorphic import evaluate_metamorphic

        meta = evaluate_metamorphic()
        meta_ok = bool(meta.get("passed", meta.get("ok", False)))
        report["metamorphic"] = meta
        ok = ok and meta_ok

    report["ok"] = ok
    return report


__all__ = [
    "run_quality_checks",
    "verify_kernel_integrity",
    "verify_v2_schemas",
]
