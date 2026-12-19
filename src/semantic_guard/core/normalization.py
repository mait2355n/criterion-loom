"""Canonical input normalization with exact source-span reverse mapping.

Removes invisible Unicode format characters (every Unicode ``Cf`` character,
including BOM U+FEFF and zero-width joiners, plus variation selectors, U+034F,
U+180B-180F, and tag characters) before NFKC normalization, then unifies line
terminators to ``\\n``. Every normalized character maps back to its enclosing
``(start, end)`` range in the original input string.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import cache

_EXTRA_INVISIBLE = (
    (0x034F, 0x034F),
    (0x180B, 0x180F),
    (0xFE00, 0xFE0F),
    (0xE0000, 0xE007F),
    (0xE0100, 0xE01EF),
)
# "Cf" appears only in the BMP, plane 1, and the tag block.
_SCANNED = ((0x0000, 0x1FFFF), (0xE0000, 0xE01FF))
_LINE_TERMINATORS = re.compile(r"\r\n|\r|\u2028|\u2029|\x85")


@cache
def _invisible_pattern() -> re.Pattern[str]:
    """Compiled character class covering Unicode ``Cf`` and extra invisible code points."""
    points = {
        code
        for low, high in _SCANNED
        for code in range(low, high + 1)
        if unicodedata.category(chr(code)) == "Cf"
    }
    for low, high in _EXTRA_INVISIBLE:
        points.update(range(low, high + 1))
    ordered = sorted(points)
    spans: list[tuple[int, int]] = []
    for code in ordered:
        if spans and code == spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], code)
        else:
            spans.append((code, code))
    body = "".join(
        re.escape(chr(low)) if low == high else f"{re.escape(chr(low))}-{re.escape(chr(high))}"
        for low, high in spans
    )
    return re.compile(f"[{body}]")


def is_invisible_character(character: str) -> bool:
    """Return True if ``character`` is stripped by :func:`normalize_text`."""
    return len(character) == 1 and _invisible_pattern().fullmatch(character) is not None


def _normalize_str(text: str) -> str:
    if not text:
        return text
    normalized = unicodedata.normalize("NFKC", _invisible_pattern().sub("", text))
    return _LINE_TERMINATORS.sub("\n", normalized)


def normalization_source_ranges(text: str) -> tuple[tuple[int, int], ...]:
    """Map each normalized character index to its enclosing original ``(start, end)`` range."""
    if not text:
        return ()

    characters: list[str] = []
    ranges: list[tuple[int, int]] = []
    start = 0
    end = 0
    cluster: list[str] = []

    def flush() -> None:
        normalized = unicodedata.normalize("NFKC", "".join(cluster))
        characters.extend(normalized)
        ranges.extend([(start, end)] * len(normalized))

    for index, character in enumerate(text):
        if is_invisible_character(character):
            continue
        decomposition = unicodedata.normalize("NFKD", character)
        combining = bool(decomposition and unicodedata.combining(decomposition[0]))
        if cluster and not combining:
            cluster_text = "".join(cluster)
            joins = (
                unicodedata.normalize("NFKC", cluster_text + character)
                != unicodedata.normalize("NFKC", cluster_text)
                + unicodedata.normalize("NFKC", character)
            )
            if not joins:
                flush()
                cluster = []
        if not cluster:
            start = index
        cluster.append(character)
        end = index + 1
    if cluster:
        flush()

    result: list[tuple[int, int]] = []
    index = 0
    while index < len(characters):
        if (
            characters[index] == "\r"
            and index + 1 < len(characters)
            and characters[index + 1] == "\n"
        ):
            right_cluster = ranges[index + 1]
            combined = (ranges[index][0], right_cluster[1])
            result.append(combined)
            index += 2
            while index < len(characters) and ranges[index] == right_cluster:
                result.append(combined)
                index += 1
        else:
            result.append(ranges[index])
            index += 1
    return tuple(result)


@dataclass(frozen=True)
class NormalizedText:
    """Normalized text paired with a per-character map back to original indices."""

    original: str
    normalized: str
    char_map: tuple[tuple[int, int], ...]

    def original_excerpt(self, start: int, end: int) -> str:
        """Return the original substring enclosing normalized span ``[start, end)``."""
        orig_start, orig_end = map_span_to_original(self, start, end)
        return self.original[orig_start:orig_end]


def normalize_text(text: str) -> NormalizedText:
    """Normalize ``text`` and build its exact original-coordinate map."""
    if not isinstance(text, str):
        raise TypeError(f"Expected str, got {type(text).__name__}")
    normalized = _normalize_str(text)
    char_map = normalization_source_ranges(text)
    if len(normalized) != len(char_map):
        raise RuntimeError(
            f"Normalization map length mismatch: {len(normalized)} != {len(char_map)}"
        )
    return NormalizedText(original=text, normalized=normalized, char_map=char_map)


def map_span_to_original(norm_text: NormalizedText, start: int, end: int) -> tuple[int, int]:
    """Map normalized character range ``[start, end)`` back to original ``(start, end)``."""
    length = len(norm_text.normalized)
    if start < 0 or end < start or end > length:
        raise ValueError(
            f"Normalized span [{start}, {end}) out of bounds for length {length}"
        )
    if start == end:
        if start == 0:
            return (0, 0)
        prev_end = norm_text.char_map[start - 1][1]
        return (prev_end, prev_end)
    orig_start = norm_text.char_map[start][0]
    orig_end = norm_text.char_map[end - 1][1]
    return (orig_start, orig_end)


__all__ = [
    "NormalizedText",
    "is_invisible_character",
    "map_span_to_original",
    "normalization_source_ranges",
    "normalize_text",
]
