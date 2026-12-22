"""Opt-in comparisons for Criterion Loom 3. The caller supplies the interpretation.

These helpers never modify an audit, issue a receipt or accept a result.
Check each logical difference against the current text and the real input domain.
"""

from __future__ import annotations

from .audit._claim_evidence import assess_claim, production_view
from .audit._formula import Hold, summarize
from .audit._formula import dnf as compile_formula
from .audit._report_scope import compare_report

__all__ = [
    "Hold",
    "assess_claim",
    "compare_conditions",
    "compare_report",
    "compile_formula",
    "production_view",
]


def compare_conditions(
    *, fields: list[str], request: str | list | None, spec: str | list | None
) -> dict:
    """Compare two Boolean trees in the same field order.

    Pass None for an unwritten stage. A missing comparison stays None. Invalid
    trees and resource limits raise Hold. A word is a logical assignment, not
    necessarily a realizable input.
    """
    rule = {
        "fields": fields,
        "request": None if request is None else compile_formula(request, fields),
        "spec": None if spec is None else compile_formula(spec, fields),
    }
    result = summarize(rule)
    return {
        "fields": list(fields),
        **result,
        "acceptance": "pending",
    }
