"""Normalized direction-binding analysis wrapper with original-span restoration."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from semantic_guard.core.models import SourceSpan
from semantic_guard.core.normalization import NormalizedText, map_span_to_original, normalize_text
from semantic_guard.direction_binding_audit import audit_direction_binding
from semantic_guard.providers import AnalysisProvider


@dataclass(frozen=True)
class DirectionAnalysisResult:
    """Normalized direction-binding analysis bound back to the original input."""

    original_text: str
    original_context: str
    original_combined: str
    original_sha256: str
    normalized_text: NormalizedText
    normalized_context: NormalizedText
    normalization_applied: bool
    raw_audit: dict[str, Any]
    original_spans: tuple[SourceSpan, ...]


def _extract_spans_from_audit(
    raw_audit: Mapping[str, Any],
    norm_text: NormalizedText,
    norm_context: NormalizedText,
    original_text: str,
    original_context: str,
) -> tuple[SourceSpan, ...]:
    """Collect frame/evaluation character spans and map them back to original coordinates."""
    norm_text_len = len(norm_text.normalized)
    sep_len = 1 if (norm_text.normalized and norm_context.normalized) else 0
    ctx_offset = norm_text_len + sep_len
    orig_sep_len = 1 if (original_text and original_context) else 0
    orig_ctx_offset = len(original_text) + orig_sep_len

    seen: set[tuple[int, int, str]] = set()
    spans: list[SourceSpan] = []

    def visit(node: Any) -> None:
        if isinstance(node, Mapping):
            start = node.get("start")
            end = node.get("end_exclusive")
            if isinstance(start, int) and isinstance(end, int) and 0 <= start <= end:
                role = str(node.get("role", ""))
                # Ignore synthetic region envelopes covering the entire input unless frame-level
                if role not in {"source_text", "context", "document"}:
                    if end <= norm_text_len:
                        os_idx, oe_idx = map_span_to_original(norm_text, start, end)
                        excerpt = original_text[os_idx:oe_idx]
                        key = (os_idx, oe_idx, excerpt)
                        if key not in seen and excerpt:
                            seen.add(key)
                            spans.append(SourceSpan(start=os_idx, end=oe_idx, excerpt=excerpt))
                    elif start >= ctx_offset and norm_context.normalized:
                        cs = start - ctx_offset
                        ce = end - ctx_offset
                        if 0 <= cs <= ce <= len(norm_context.normalized):
                            os_idx, oe_idx = map_span_to_original(norm_context, cs, ce)
                            excerpt = original_context[os_idx:oe_idx]
                            key = (orig_ctx_offset + os_idx, orig_ctx_offset + oe_idx, excerpt)
                            if key not in seen and excerpt:
                                seen.add(key)
                                spans.append(
                                    SourceSpan(
                                        start=orig_ctx_offset + os_idx,
                                        end=orig_ctx_offset + oe_idx,
                                        excerpt=excerpt,
                                    )
                                )
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    for key in ("decision_frame_summary", "direction_binding_summary", "primary_rule_evaluation"):
        if key in raw_audit:
            visit(raw_audit[key])
    return tuple(spans)


def run_direction_binding_analysis(
    text: str,
    *,
    context: str = "",
    morphology_provider: AnalysisProvider | None = None,
    recorded_at: str | None = None,
) -> DirectionAnalysisResult:
    """Run bounded Japanese direction-binding analysis on normalized input.

    Invisible characters (such as leading BOM or mid-word ZWSP), compatibility
    widths, decomposed dakuten, and line terminators are normalized before
    morphological tokenization and grammar matching, while the returned digest
    and extracted spans remain anchored to the original text.
    """
    if not isinstance(text, str) or not isinstance(context, str):
        raise TypeError("text and context must be strings")

    sep = "\n" if text and context else ""
    original_combined = f"{text}{sep}{context}"
    original_sha256 = hashlib.sha256(original_combined.encode("utf-8")).hexdigest()

    norm_text = normalize_text(text)
    norm_context = normalize_text(context)
    normalization_applied = (
        norm_text.normalized != text or norm_context.normalized != context
    )

    raw_audit = audit_direction_binding(
        norm_text.normalized,
        context=norm_context.normalized,
        morphology_provider=morphology_provider,
        recorded_at=recorded_at,
    )
    original_spans = _extract_spans_from_audit(
        raw_audit,
        norm_text,
        norm_context,
        text,
        context,
    )
    return DirectionAnalysisResult(
        original_text=text,
        original_context=context,
        original_combined=original_combined,
        original_sha256=original_sha256,
        normalized_text=norm_text,
        normalized_context=norm_context,
        normalization_applied=normalization_applied,
        raw_audit=raw_audit,
        original_spans=original_spans,
    )


__all__ = [
    "DirectionAnalysisResult",
    "run_direction_binding_analysis",
]
