"""Propose Japanese decision frames for the v2 discourse kernel.

Adapted from semantic_guard_workflow/claim_scope/decision.py (through parse)
and the numeral reader in grounding.py at 3eb82ff54ac0015706d13cbfd722a10bfe8a0ffb.
Only the source text is used. Source comparison and replay are separate steps.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from itertools import groupby

from ._decisions import actions, context
from ._decisions.phrases import (
    declarations,
    intro,
    labels,
    mentioned_speaker,
    number,
    segments,
    subjects,
    target,
    units,
)
from ._decisions.state import Clause, Frame, Speaker, frame

# Retain the existing helper imports for callers that inspect individual phrases.
__all__ = [
    "declarations",
    "frame",
    "intro",
    "labels",
    "mentioned_speaker",
    "number",
    "parse",
    "segments",
    "subjects",
    "target",
    "units",
]

# The first rule to finish a clause wins. Earlier rules may prepare its
# wording or carry a correction forward without consuming the whole clause.
# In particular, resolve attribution and conditions before accepting a vote,
# and explicit changes before reading an ordinary declaration.
_RULES: tuple[Callable[[Clause], bool], ...] = (
    context.past_or_definition,
    context.change_of_target,
    context.reported_speech,
    context.named_choices,
    context.afterthought,
    context.recalled_words,
    context.scope,
    context.topic_or_question,
    context.attribution,
    context.conditional,
    actions.purpose_and_time,
    actions.renewal,
    actions.replacement,
    actions.explicit_revision,
    actions.correction_marker,
    actions.quotation,
    actions.suspension,
    actions.corrected_reply,
    actions.short_reply,
    actions.confirmed_condition,
    actions.paired_decision,
    actions.direct_decision,
    actions.reference,
)


def _read_speaker(sources: Iterable[tuple[int, Mapping[str, str]]]) -> list[Frame]:
    speaker = Speaker()
    for index, source in sources:
        text = source["text"]
        for start, stop, fragment in units(text):
            clause = Clause.read(speaker, index, start, stop, text[start:stop], fragment)
            for rule in _RULES:
                if rule(clause):
                    break
            else:
                actions.fallback(clause)
    return speaker.finish()


def parse(sources: Sequence[Mapping[str, str]]) -> list[Frame]:
    """Carry context across adjacent sources of one speaker, preserving local spans."""
    frames: list[Frame] = []
    for _, group in groupby(enumerate(sources), key=lambda pair: pair[1]["actor"]):
        frames.extend(_read_speaker(group))
    return frames
