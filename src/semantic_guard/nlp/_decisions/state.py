"""State of one speaker turn and the clause currently being read."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import NotRequired, TypedDict

from . import patterns as rx
from .phrases import SpeakerSpan, intro, mentioned_speaker, number, subjects


class Frame(TypedDict):
    source: int
    start: int
    stop: int
    exact: str
    op: str
    voice: str
    subject: str
    sign: str
    period: str
    version: int
    ordinal: int
    immediate: bool
    reported_by: NotRequired[SpeakerSpan]
    target_kind: NotRequired[str]
    label: NotRequired[str]


def frame(
    source: int,
    a: int,
    b: int,
    raw: str,
    op: str,
    subject: str = "",
    sign: str = "",
    voice: str = "self",
    period: str = "current",
    version: int = 0,
    ordinal: int = 0,
    immediate: bool = False,
    label: str | None = None,
    target_kind: str | None = None,
) -> Frame:
    """Keep original spans even when a coordinated predicate was normalized."""
    name = mentioned_speaker(raw, a) if voice in ("quotation", "other") else None
    if subject and re.search(r"文案\s*[「『“]?" + re.escape(subject) + r"(?![A-Za-z0-9_.-])", raw):
        target_kind = "wording"
    result: Frame = {
        "source": source,
        "start": a,
        "stop": b,
        "exact": raw,
        "op": op,
        "voice": voice,
        "subject": subject,
        "sign": sign,
        "period": period,
        "version": version,
        "ordinal": ordinal,
        "immediate": immediate,
    }
    if name:
        result["reported_by"] = name
    if target_kind:
        result["target_kind"] = target_kind
    if label:
        result["label"] = label
    return result


def same_occurrence(a: Frame, b: Frame) -> bool:
    return a["source"] == b["source"] and a["start"] == b["start"]


@dataclass(frozen=True, slots=True)
class Focus:
    subject: str
    version: int
    purpose: str


@dataclass(slots=True)
class Speaker:
    """Only adjacent sources with the same actor share these fields."""

    frames: list[Frame] = field(default_factory=list)
    awaiting_revision: bool = False
    focus: Focus | None = None

    def finish(self) -> list[Frame]:
        if self.awaiting_revision:
            last = self.frames[-1]
            if last["op"] == "marker":
                last["op"] = "hold"
            else:
                self.frames.append(frame(last["source"], last["start"], last["stop"], last["exact"], "hold"))
        return self.frames


@dataclass(slots=True)
class Clause:
    """Raw coordinates never move. Rules refine the phrase, time and purpose
    for this clause only. Cross-clause changes belong to the speaker.
    """

    speaker: Speaker
    source: int
    start: int
    stop: int
    raw: str
    text: str
    phrase: str
    subjects: list[str]
    version: int
    invalid_version: bool
    original_period: str
    period: str
    purpose: str | None = None
    revise: bool = False

    @classmethod
    def read(cls, speaker: Speaker, source: int, start: int, stop: int, raw: str, fragment: str) -> Clause:
        text = fragment.strip().rstrip("。！!；;").strip()
        versions = rx.VERSION.findall(text)
        version = number(versions[0]) if len(versions) == 1 else 0
        phrase = intro(rx.VERSION.sub("", text))
        prefix = text[: max(0, len(text) - len(phrase))]
        period = "past" if re.search(rx.PAST, prefix) else "current"
        return cls(
            speaker=speaker,
            source=source,
            start=start,
            stop=stop,
            raw=raw,
            text=text,
            phrase=phrase,
            subjects=subjects(text),
            version=version,
            invalid_version=bool(versions and not version),
            original_period=period,
            period=period,
        )

    def emit(
        self,
        op: str,
        subject: str = "",
        sign: str = "",
        *,
        voice: str = "self",
        period: str | None = None,
        version: int = 0,
        ordinal: int = 0,
        immediate: bool = False,
        label: str | None = None,
        target_kind: str | None = None,
    ) -> None:
        history = self.speaker.frames
        if op in ("adopt", "exclude") and history and history[-1]["op"] == "quote":
            target_kind = history[-1].get("target_kind")
        # A qualification can change the time of a decision. Other speech
        # acts still use the period of the original clause.
        history.append(
            frame(
                self.source,
                self.start,
                self.stop,
                self.raw,
                op,
                subject,
                sign,
                voice=voice,
                period=self.original_period if period is None else period,
                version=version,
                ordinal=ordinal,
                immediate=immediate,
                label=label,
                target_kind=target_kind,
            )
        )

    def unresolved(self) -> None:
        for ref in self.subjects or [""]:
            self.emit("hold", ref)
