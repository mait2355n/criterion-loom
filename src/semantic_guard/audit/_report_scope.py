"""Opt-in comparison for a quoted archive summary. No edits to finish_check.

Only an exact bounded counter from an observed, complete archived-checks
summary may be treated as belonging to the dataset. Keep the original audit.
"""

import hashlib
import re

from semantic_guard.audit.completion import audit_completion_v2
from semantic_guard.evidence.receipt import verify_execution_receipt

_ARCHIVE = re.compile(
    r"verified (?P<total>[0-9]+) archived checks \| misses [0-9]+ -> [0-9]+ "
    r"\| correct rejected [0-9]+ \| (?P<label>acquisition failures (?P<count>[0-9]+))"
    r"(?=[。\r\n]|$)"
)


def compare_report(
    summary: str,
    *,
    receipt: dict,
    expected_command: list[str],
    archived: int,
    unavailable: int,
) -> dict:
    """Compare two readings, with expected counts supplied by the verified reader."""
    record = verify_execution_receipt(receipt)
    if (
        type(archived) is not int
        or type(unavailable) is not int
        or not 0 <= unavailable <= archived
        or archived == 0
    ):
        raise ValueError("invalid archived counts")
    raw = record["stdout_excerpt"].encode()
    if (
        record["command"] != expected_command
        or record["stdout_truncated"]
        or len(raw) != record["stdout_bytes"]
        or hashlib.sha256(raw).hexdigest() != record["stdout_sha256"]
    ):
        raise ValueError("incomplete or unrelated execution")
    original = audit_completion_v2(summary, receipts=[record], require_receipt=True)
    matches = list(_ARCHIVE.finditer(summary))
    scoped = original
    span = None
    if len(matches) == 1 and not record["timed_out"] and record["exit_code"] == 0:
        match = matches[0]
        observed = record["stdout_excerpt"].rstrip().splitlines()
        if (
            len(observed) == 1
            and observed[0].endswith(match.group())
            and int(match["total"]) == archived
            and int(match["count"]) == unavailable
            and f"過去の未取得{unavailable}件" in summary[: match.start()]
        ):
            start, end = match.span("label")
            scoped = audit_completion_v2(
                summary[:start] + f"{unavailable} archived submissions without output" + summary[end:],
                receipts=[record],
                require_receipt=True,
            )
            span = [start, end]
    return {
        "original": original,
        "parallel": scoped,
        "summary": summary,
        "archive_span": span,
        "receipt": record["receipt_digest"]["value"],
        "acceptance": "pending",
    }
