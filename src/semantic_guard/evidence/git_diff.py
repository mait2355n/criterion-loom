"""Deterministic unified git-diff parser, test-weakening detector, and scope checker."""

from __future__ import annotations

import fnmatch
import hashlib
import posixpath
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from semantic_guard.core.models import ContentDigest, EvidenceItem, EvidenceTier

_DIFF_GIT_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
_HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")
_TEST_FILE_PATTERNS = (
    re.compile(r"(?:^|/)(?:tests?|__tests__|spec|specs|workflow_tests|candidate_tests|tests_v2)/"),
    re.compile(r"(?:^|/)test_[^/]+\.py$"),
    re.compile(r"_test\.py$"),
    re.compile(r"\.(?:test|spec)\.(?:js|jsx|ts|tsx|mjs|cjs)$"),
    re.compile(r"_test\.go$"),
)
_TEST_CASE_DEF = re.compile(
    r"^\s*(?:(?:async\s+)?def\s+test_[A-Za-z0-9_]*|(?:it|test)\s*\(|func\s+Test[A-Za-z0-9_]*)"
)
_TEST_SKIP_MARKER = re.compile(
    r"@unittest\.skip|@pytest\.mark\.skip|pytest\.skip\s*\(|"
    r"\.skipTest\s*\(|\bxit\s*\(|\bxdescribe\s*\(|\bit\.skip\s*\(|\btest\.skip\s*\("
)
_ASSERTION_EXPR = re.compile(
    r"\bassert\s+|\bself\.assert[A-Z][A-Za-z0-9_]*\s*\(|\bexpect\s*\(|\bassertEqual\s*\("
)


@dataclass(frozen=True)
class DiffFileChange:
    """Structured summary of one file touched by a unified diff."""

    path: str
    old_path: str | None = None
    status: str = "modified"  # added, modified, deleted, renamed
    is_test_file: bool = False
    added_lines: tuple[str, ...] = ()
    removed_lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class TestWeakeningSignal:
    """Deterministic warning that a diff may weaken or delete test coverage."""

    kind: str  # test_file_deleted, test_cases_removed, test_skip_added, assertions_removed
    path: str
    detail: str
    evidence: str = ""


@dataclass(frozen=True)
class ParsedDiff:
    """Parsed unified diff paired with test-weakening signals."""

    raw_sha256: str
    files: tuple[DiffFileChange, ...]
    test_weakening_signals: tuple[TestWeakeningSignal, ...]
    raw_text: str = ""

    @property
    def changed_paths(self) -> tuple[str, ...]:
        return tuple(item.path for item in self.files)

    @property
    def deleted_paths(self) -> tuple[str, ...]:
        return tuple(item.path for item in self.files if item.status == "deleted")


@dataclass(frozen=True)
class ScopeComplianceReport:
    """Comparison between changed files and declared scope patterns."""

    declared_patterns: tuple[str, ...]
    in_scope_files: tuple[str, ...]
    out_of_scope_files: tuple[str, ...]
    untouched_declared_patterns: tuple[str, ...]

    @property
    def compliant(self) -> bool:
        return not self.out_of_scope_files


def _clean_path(raw: str) -> str:
    text = raw.strip().replace("\\", "/")
    if text.startswith(("a/", "b/")):
        text = text[2:]
    normalized = posixpath.normpath(text)
    return "" if normalized == "." else normalized.lstrip("./")


def is_test_path(path: str) -> bool:
    """Return True if ``path`` follows common test file naming conventions."""
    normalized = path.replace("\\", "/")
    return any(pattern.search(normalized) for pattern in _TEST_FILE_PATTERNS)


def _detect_test_weakening(files: Sequence[DiffFileChange]) -> tuple[TestWeakeningSignal, ...]:
    signals: list[TestWeakeningSignal] = []
    for item in files:
        if not item.is_test_file:
            continue
        if item.status == "deleted":
            signals.append(
                TestWeakeningSignal(
                    kind="test_file_deleted",
                    path=item.path,
                    detail=f"Deleted test file: {item.path}",
                    evidence=f"removed {len(item.removed_lines)} lines",
                )
            )
            continue

        removed_tests = [line for line in item.removed_lines if _TEST_CASE_DEF.search(line)]
        added_tests = [line for line in item.added_lines if _TEST_CASE_DEF.search(line)]
        if len(removed_tests) > len(added_tests):
            signals.append(
                TestWeakeningSignal(
                    kind="test_cases_removed",
                    path=item.path,
                    detail=(
                        f"Net reduction in test definitions ({len(removed_tests)} removed, "
                        f"{len(added_tests)} added)"
                    ),
                    evidence=removed_tests[0].strip()[:200],
                )
            )

        added_skips = [line for line in item.added_lines if _TEST_SKIP_MARKER.search(line)]
        if added_skips:
            signals.append(
                TestWeakeningSignal(
                    kind="test_skip_added",
                    path=item.path,
                    detail=f"Added {len(added_skips)} test skip/disable marker(s)",
                    evidence=added_skips[0].strip()[:200],
                )
            )

        removed_asserts = [line for line in item.removed_lines if _ASSERTION_EXPR.search(line)]
        added_asserts = [line for line in item.added_lines if _ASSERTION_EXPR.search(line)]
        if removed_asserts and not added_asserts:
            signals.append(
                TestWeakeningSignal(
                    kind="assertions_removed",
                    path=item.path,
                    detail=(
                        f"Removed {len(removed_asserts)} assertion line(s) without adding any"
                    ),
                    evidence=removed_asserts[0].strip()[:200],
                )
            )
    return tuple(signals)


@dataclass
class _MutableFileBlock:
    path: str = ""
    old_path: str | None = None
    status: str = "modified"
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    in_hunk: bool = False

    def freeze(self) -> DiffFileChange:
        effective_path = self.path or (self.old_path or "")
        return DiffFileChange(
            path=effective_path,
            old_path=self.old_path if self.old_path != effective_path else None,
            status=self.status,
            is_test_file=is_test_path(effective_path),
            added_lines=tuple(self.added),
            removed_lines=tuple(self.removed),
        )


def parse_unified_diff(diff_text: str) -> ParsedDiff:
    """Parse a unified diff into file summaries and test-weakening signals."""
    raw_sha256 = hashlib.sha256(diff_text.encode("utf-8")).hexdigest()
    blocks: list[_MutableFileBlock] = []
    current: _MutableFileBlock | None = None

    for line in diff_text.splitlines():
        git_match = _DIFF_GIT_HEADER.match(line)
        if git_match:
            if current is not None and (current.path or current.old_path):
                blocks.append(current)
            old_p = _clean_path(git_match.group(1))
            new_p = _clean_path(git_match.group(2))
            current = _MutableFileBlock(path=new_p, old_path=old_p)
            continue

        if current is None:
            if line.startswith("--- "):
                current = _MutableFileBlock()
            else:
                continue

        if line.startswith("new file mode "):
            current.status = "added"
            current.in_hunk = False
        elif line.startswith("deleted file mode "):
            current.status = "deleted"
            current.in_hunk = False
        elif line.startswith("rename from "):
            current.old_path = _clean_path(line[len("rename from ") :])
            current.status = "renamed"
            current.in_hunk = False
        elif line.startswith("rename to "):
            current.path = _clean_path(line[len("rename to ") :])
            current.status = "renamed"
            current.in_hunk = False
        elif line.startswith("--- "):
            src = line[4:].strip()
            if src == "/dev/null":
                current.status = "added"
                current.old_path = None
            else:
                current.old_path = _clean_path(src)
            current.in_hunk = False
        elif line.startswith("+++ "):
            dst = line[4:].strip()
            if dst == "/dev/null":
                current.status = "deleted"
                if current.old_path:
                    current.path = current.old_path
            else:
                current.path = _clean_path(dst)
            current.in_hunk = False
        elif _HUNK_HEADER.match(line):
            current.in_hunk = True
        elif current.in_hunk:
            if line.startswith("+") and not line.startswith("+++"):
                current.added.append(line[1:])
            elif line.startswith("-") and not line.startswith("---"):
                current.removed.append(line[1:])

    if current is not None and (current.path or current.old_path):
        blocks.append(current)

    frozen = tuple(block.freeze() for block in blocks)
    signals = _detect_test_weakening(frozen)
    return ParsedDiff(
        raw_sha256=raw_sha256,
        files=frozen,
        test_weakening_signals=signals,
        raw_text=diff_text,
    )


def _pattern_matches_path(pattern: str, path: str) -> bool:
    norm_pat = pattern.strip().replace("\\", "/").lstrip("./")
    norm_path = path.replace("\\", "/").lstrip("./")
    if not norm_pat:
        return False
    if norm_pat.endswith("/"):
        return norm_path.startswith(norm_pat)
    if any(ch in norm_pat for ch in ("*", "?", "[")):
        return fnmatch.fnmatchcase(norm_path, norm_pat)
    return norm_path == norm_pat or norm_path.startswith(norm_pat + "/")


def check_scope_compliance(
    parsed: ParsedDiff,
    declared_paths: Sequence[str],
) -> ScopeComplianceReport:
    """Compare files modified in ``parsed`` against declared allowed scope patterns."""
    patterns = tuple(p for p in (item.strip() for item in declared_paths) if p)
    in_scope: list[str] = []
    out_of_scope: list[str] = []
    matched_patterns: set[str] = set()

    for change in parsed.files:
        matching = [pat for pat in patterns if _pattern_matches_path(pat, change.path)]
        if matching:
            in_scope.append(change.path)
            matched_patterns.update(matching)
        else:
            out_of_scope.append(change.path)

    untouched = tuple(pat for pat in patterns if pat not in matched_patterns)
    return ScopeComplianceReport(
        declared_patterns=patterns,
        in_scope_files=tuple(in_scope),
        out_of_scope_files=tuple(out_of_scope),
        untouched_declared_patterns=untouched,
    )


def collect_git_diff(
    repo_root: Path | str,
    *,
    base_ref: str | None = None,
    staged: bool = False,
    evidence_id: str | None = None,
) -> tuple[ParsedDiff, EvidenceItem]:
    """Run ``git diff`` against ``repo_root`` and return parsed diff + ``observed_git`` evidence."""
    root = Path(repo_root).resolve()
    if not root.is_dir():
        raise ValueError(f"repo_root does not exist or is not a directory: {root}")

    cmd = ["git", "diff", "--no-color", "--no-ext-diff", "-M"]
    if staged:
        cmd.append("--cached")
    if base_ref:
        cmd.append(base_ref)

    diff_proc = subprocess.run(
        cmd,
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if diff_proc.returncode != 0:
        raise RuntimeError(f"git diff failed (exit {diff_proc.returncode})")

    head_proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    head_sha = head_proc.stdout.strip().lower() if head_proc.returncode == 0 else None
    if head_sha and (len(head_sha) != 40 or not all(ch in "0123456789abcdef" for ch in head_sha)):
        head_sha = None

    parsed = parse_unified_diff(diff_proc.stdout)
    target_label = f"staged vs {base_ref or 'HEAD'}" if staged else (base_ref or "working tree")
    summary = (
        f"Observed git diff ({target_label}): {len(parsed.files)} file(s), "
        f"{len(parsed.test_weakening_signals)} test-weakening signal(s)"
    )
    evidence = EvidenceItem(
        evidence_id=evidence_id or f"ev.git_diff.{parsed.raw_sha256[:12]}",
        tier=EvidenceTier.OBSERVED_GIT,
        summary=summary,
        source_ref=f"git-diff:{target_label}",
        digest=ContentDigest(value=parsed.raw_sha256),
        metadata={
            "git_head_sha": head_sha,
            "base_ref": base_ref,
            "staged": staged,
            "file_count": len(parsed.files),
            "changed_paths": list(parsed.changed_paths),
            "test_weakening_count": len(parsed.test_weakening_signals),
        },
    )
    return parsed, evidence


__all__ = [
    "DiffFileChange",
    "ParsedDiff",
    "ScopeComplianceReport",
    "TestWeakeningSignal",
    "check_scope_compliance",
    "collect_git_diff",
    "is_test_path",
    "parse_unified_diff",
]
