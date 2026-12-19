"""Unified NLP provider adapters with canonical text normalization."""

from __future__ import annotations

from dataclasses import replace
from typing import Sequence

from semantic_guard.core.normalization import NormalizedText, map_span_to_original, normalize_text
from semantic_guard.japanese_dependency import GinzaDependencyProvider
from semantic_guard.japanese_morphology import SudachiMorphologyProvider
from semantic_guard.llm_candidates import SubmittedLLMCandidateProvider
from semantic_guard.providers import (
    AnalysisAttempt,
    AnalysisProvider,
    AnalysisSpan,
    ProviderAuthority,
    ProviderRequest,
    RelationCandidate,
    ScopeCandidate,
    TokenCandidate,
)


def project_tokens_to_original(
    norm_text: NormalizedText,
    tokens: Sequence[TokenCandidate],
) -> tuple[TokenCandidate, ...]:
    """Map token character offsets from normalized text back to original coordinates."""
    projected: list[TokenCandidate] = []
    norm_len = len(norm_text.normalized)
    for token in tokens:
        if 0 <= token.start <= token.end <= norm_len:
            orig_start, orig_end = map_span_to_original(norm_text, token.start, token.end)
            projected.append(replace(token, start=orig_start, end=orig_end))
        else:
            projected.append(token)
    return tuple(projected)


class NormalizedMorphologyProvider:
    """Wrap a morphology provider so invisible chars/BOM/compatibility forms never skew splits.

    Token offsets returned by ``analyze`` stay aligned to the normalized text that
    downstream rule detectors consume; use :func:`project_tokens_to_original` to
    map any span back to the caller's original text coordinates.
    """

    stage = "morphology"

    def __init__(self, inner: AnalysisProvider) -> None:
        self._inner = inner

    @property
    def inner(self) -> AnalysisProvider:
        return self._inner

    @property
    def provider_id(self) -> str:
        return str(getattr(self._inner, "provider_id", "unknown"))

    @property
    def provider_version(self) -> str:
        return str(getattr(self._inner, "provider_version", "unknown"))

    @property
    def resource_version(self) -> str:
        return str(getattr(self._inner, "resource_version", "unknown"))

    @property
    def split_mode(self) -> str:
        return str(getattr(self._inner, "split_mode", ""))

    def analyze(self, request: ProviderRequest) -> AnalysisAttempt:
        norm = normalize_text(request.text)
        if norm.normalized == request.text:
            return self._inner.analyze(request)

        # Remap target spans cleanly onto normalized coordinates.
        remapped_spans: list[AnalysisSpan] = []
        if not request.target_spans:
            remapped_spans.append(AnalysisSpan(0, len(norm.normalized), "document"))
        else:
            for span in request.target_spans:
                if span.start == 0 and span.end >= len(request.text):
                    remapped_spans.append(AnalysisSpan(0, len(norm.normalized), span.role))
                else:
                    # Find normalized indices overlapping [span.start, span.end).
                    hits = [
                        idx
                        for idx, (orig_s, orig_e) in enumerate(norm.char_map)
                        if orig_s < span.end and span.start < orig_e
                    ]
                    if hits:
                        remapped_spans.append(AnalysisSpan(hits[0], hits[-1] + 1, span.role))
                    else:
                        remapped_spans.append(AnalysisSpan(0, len(norm.normalized), span.role))

        normalized_request = replace(
            request,
            text=norm.normalized,
            target_spans=tuple(remapped_spans),
        )
        return self._inner.analyze(normalized_request)


def build_morphology_provider(
    name: str = "none",
    *,
    split_mode: str = "C",
) -> NormalizedMorphologyProvider | None:
    """Build an optional normalized Japanese morphology provider (``signal_only``)."""
    if name == "none":
        return None
    if name == "sudachi":
        return NormalizedMorphologyProvider(SudachiMorphologyProvider(split_mode=split_mode))
    raise ValueError(f"Unsupported morphology provider: {name!r}")


def build_dependency_provider(name: str = "none") -> GinzaDependencyProvider | None:
    """Build an optional Japanese dependency provider (``candidate_only``)."""
    if name == "none":
        return None
    if name == "ginza":
        return GinzaDependencyProvider()
    raise ValueError(f"Unsupported dependency provider: {name!r}")


__all__ = [
    "AnalysisAttempt",
    "AnalysisProvider",
    "AnalysisSpan",
    "GinzaDependencyProvider",
    "NormalizedMorphologyProvider",
    "ProviderAuthority",
    "ProviderRequest",
    "RelationCandidate",
    "ScopeCandidate",
    "SubmittedLLMCandidateProvider",
    "SudachiMorphologyProvider",
    "TokenCandidate",
    "build_dependency_provider",
    "build_morphology_provider",
    "project_tokens_to_original",
]
