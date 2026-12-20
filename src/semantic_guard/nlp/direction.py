"""Normalized direction-binding analysis wrapper with original-span restoration."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from semantic_guard.core.models import SourceSpan
from semantic_guard.core.normalization import (
    NormalizedText,
    map_span_to_original,
    normalize_text,
)
from semantic_guard.direction_binding_audit import (
    _audit_direction_binding_with_locations,
)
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


def _original_span(
    span: Mapping[str, Any], text: NormalizedText, context: NormalizedText
) -> SourceSpan:
    """Restore one directionSourceSpanV1 from the normalized joined input."""
    start, end = span["start"], span["end"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("Invalid direction evidence offsets")

    region, offset = text, 0
    if end > len(text.normalized):
        # Normalization may change the length of either part, or remove one
        # entirely. The joining newline is conditional in each coordinate space.
        boundary = len(text.normalized) + int(bool(text.normalized and context.normalized))
        start, end = start - boundary, end - boundary
        if not 0 <= start < end <= len(context.normalized):
            raise ValueError("Direction evidence crosses or exceeds the input regions")
        region = context
        offset = len(text.original) + int(bool(text.original and context.original))

    # The direction contract stores at most 240 normalized characters per
    # excerpt. Resolve by occurrence, never by searching for the same text.
    if span["excerpt"] != region.normalized[start:end][:240]:
        raise ValueError("Direction evidence disagrees with the normalized input")
    left, right = map_span_to_original(region, start, end)
    return SourceSpan(start=offset + left, end=offset + right, excerpt=region.original[left:right])


def _extract_spans_from_audit(
    raw_audit: Mapping[str, Any],
    text: NormalizedText,
    context: NormalizedText,
    held_ranges: tuple[tuple[int, int], ...] = (),
) -> tuple[SourceSpan, ...]:
    """Restore primary evidence or, for unproved operations, their source clauses."""
    evaluation = raw_audit["primary_rule_evaluation"]
    spans: list[SourceSpan] = []
    if evaluation["state"] == "indeterminate":
        for start, end in held_ranges:
            # Exclude indentation and inter-question whitespace. Keep all
            # characters within the clause, including invisible ones.
            while start < end and text.normalized[start].isspace():
                start += 1
            while start < end and text.normalized[end - 1].isspace():
                end -= 1
            if start == end:
                continue
            left, right = map_span_to_original(text, start, end)
            spans.append(SourceSpan(start=left, end=right, excerpt=text.original[left:right]))
        return tuple(dict.fromkeys(spans))

    basis = set(evaluation["basis_frame_ids"])
    for key in ("decision_frame_summary", "direction_binding_summary"):
        for frame in raw_audit[key]["frames"]:
            if frame["frame_id"] not in basis:
                continue
            spans.append(_original_span(frame["source_span"], text, context))
            if evaluation["state"] == "conflict":
                for evidence in frame["direction_binding"]["accepted_evidence"]:
                    spans.append(_original_span(evidence["source_span"], text, context))
    return tuple(dict.fromkeys(spans))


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

    raw_audit, held_ranges = _audit_direction_binding_with_locations(
        norm_text.normalized,
        context=norm_context.normalized,
        morphology_provider=morphology_provider,
        recorded_at=recorded_at,
    )
    original_spans = _extract_spans_from_audit(raw_audit, norm_text, norm_context, held_ranges)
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
