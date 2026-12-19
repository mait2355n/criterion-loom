"""Observed evidence collection: execution receipts and git diff analysis."""

from .git_diff import (
    DiffFileChange,
    ParsedDiff,
    ScopeComplianceReport,
    TestWeakeningSignal,
    check_scope_compliance,
    collect_git_diff,
    is_test_path,
    parse_unified_diff,
)
from .receipt import (
    DEFAULT_EXCERPT_CHARS,
    DEFAULT_MAX_CAPTURE_BYTES,
    EXECUTION_RECEIPT_SCHEMA_VERSION,
    ReceiptValidationError,
    capture_command_receipt,
    receipt_to_evidence_item,
    verify_execution_receipt,
)

__all__ = [
    "DEFAULT_EXCERPT_CHARS",
    "DEFAULT_MAX_CAPTURE_BYTES",
    "DiffFileChange",
    "EXECUTION_RECEIPT_SCHEMA_VERSION",
    "ParsedDiff",
    "ReceiptValidationError",
    "ScopeComplianceReport",
    "TestWeakeningSignal",
    "capture_command_receipt",
    "check_scope_compliance",
    "collect_git_diff",
    "is_test_path",
    "parse_unified_diff",
    "receipt_to_evidence_item",
    "verify_execution_receipt",
]
