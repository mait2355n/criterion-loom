"""Index original sentences without changing source IDs, positions or speakers.

A gap is a reason to review a particular submitted claim. It cannot become
an edit or create a decision on its own. A missing source is not detectable.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from .decision import (
    ADOPTION,
    CANCEL,
    CORRECTION,
    DISCLAIM,
    HOLD,
    INTRODUCES,
    LIMITATION,
    NOT_SPEECH,
    REFRAIN,
    RETRO,
    SELF_CONFIRMATION,
    VOICE,
    intro,
    segments,
    subjects,
)


@dataclass(frozen=True)
class Clause:
    source: str
    actor: str
    start: int
    stop: int
    exact: str

    def evidence(self, reason):
        return {
            "source": self.source,
            "actor": self.actor,
            "span": [self.start, self.stop],
            "quote": self.exact,
            "reason": reason,
        }


# Skip an isolated salutation only for a *named* continuation. No arbitrary
# interjection, review result, unrecognised contribution or omitted row can
# prove that a pronoun refers to a preceding turn.
SALUTATION = re.compile(r"\s*(?:おはよう(?:ございます)?|こんにちは|こんばんは|失礼します)[。!！]?\s*")
LEADING = re.compile(
    r"^(?:次(?:の(?:文|発言|例|判断|決定|説明|主張))?|以下|これからの.+?|この後の.+?)"
    r"(?:は|が|も).{0,38}?(?:条件|限る|ときだけ|場合だけ|説明|意見|判断|発言|言葉|冗談|伝言|仮定|試案|例文|引用|下書き)"
)
DIRECTED = re.compile(
    r"^(?:ただし|但し|とはいえ|ええと|いや|今の|これ|それ|直前|さっき|先ほど|前の|以上|あれ|実は|今言った|先の|前言)"
)
AFTER = re.compile(
    r"(?:他人の話|誰かの|例文|例示|仮定|仮の|伝聞|受け売り|言い間違い|読み上げ|思考実験|"
    r"の(?:主張|意見|発言|判断|決定|説明|言葉|見解|提案)(?:だった|だ|です|なの)|と(?:言った|書いた)だけ)"
)
RETIRE = re.compile(r"(?:取り消|取消|取り下げ|白紙|撤回|訂正|言い直|修正し|なかったこと|見送る|に変更する)")
DEFINITION = re.compile(r"(?:意味|定義|語義|解釈|読み|言葉|開いてる)")
CHANGED_MIND = re.compile(
    r"(?:採(?:用し|ら)ない|不採用|見送る|やめる|外す|却下する|採る|採用する|でいく|に決めた)(?:よ|ね)?$"
)


def monitored(e):
    return e["act"] in {"assert", "replace"} and (
        e["key"]["kind"] == "decision"
        and e.get("value") in ADOPTION
        or e["key"]["kind"] == "meaning"
        and e["key"]["subject"] in ("open", "opening")
    )


def relevant(clause, e):
    keys = subjects(clause)
    if e["key"]["kind"] == "decision":
        if DEFINITION.search(clause) and not keys and not RETRO.search(clause):
            return False
        return not keys or e["key"]["subject"] in keys
    return not keys or DEFINITION.search(clause) or e["key"]["subject"] in keys


def after(text, e, *, immediate, covered):
    raw = text.strip()
    wording = intro(raw)
    if not relevant(raw, e) or SELF_CONFIRMATION.fullmatch(wording) or REFRAIN.search(wording):
        return None
    if immediate and (
        RETRO.search(raw)
        or LIMITATION.search(raw)
        or DISCLAIM.search(raw)
        or (DIRECTED.search(raw) and AFTER.search(raw))
    ):
        return "later_qualification"
    if covered or VOICE.match(wording) or NOT_SPEECH.search(raw) or not (immediate or subjects(raw)):
        return None
    if RETIRE.search(raw) or CANCEL.search(wording) or CORRECTION.match(wording) or HOLD.search(raw):
        return "unaccounted_change"
    if e["key"]["kind"] == "decision" and subjects(raw) and CHANGED_MIND.search(wording):
        return "unaccounted_decision"
    if (
        e["key"]["kind"] == "meaning"
        and DEFINITION.search(raw)
        and re.search("使わない|用いない|意味ではない", raw)
    ):
        return "unaccounted_definition"
    return None


class Passages:
    def __init__(self, events, documents):
        self.docs = {s["id"]: s for s in documents}
        self.parts = []
        self.events = defaultdict(list)
        spans = defaultdict(list)
        for s in documents:
            for a, b in segments(s["text"]):
                spans[s["id"]].append(len(self.parts))
                self.parts.append(Clause(s["id"], s["actor"], a, b, s["text"][a:b]))
        self.ranges = {}
        for event in events:
            a, b = event["span"]
            where = [j for j in spans[event["source"]] if self.parts[j].start < b and a < self.parts[j].stop]
            if not where:
                continue
            for j in where:
                self.events[j].append(event)
            self.ranges[event["id"]] = (where[0], where[-1])

    def contiguous(self, event):
        if event["id"] not in self.ranges:
            return False
        first, last = self.ranges[event["id"]]
        a, b = event["span"]
        raw = self.docs[event["source"]]["text"]
        unquoted = raw[self.parts[first].start : a] + raw[b : self.parts[last].stop]
        return not unquoted.strip(" 。　\n\t")

    def predecessor(self, e):
        if not self.contiguous(e):
            return None
        first, last = self.ranges[e["id"]]
        if any(len(self.events[j]) != 1 for j in range(first, last + 1)):
            return None
        j = first - 1
        skipped = []
        while j >= 0 and not self.events[j] and SALUTATION.fullmatch(self.parts[j].exact):
            skipped.append(self.parts[j])
            j -= 1
        if j < 0 or len(self.events[j]) != 1:
            return None
        prior = self.events[j][0]
        if self.ranges[prior["id"]][1] != j or not self.contiguous(prior):
            return None
        if skipped and e["key"]["subject"] not in subjects(e["quote"]):
            return None
        return prior, list(reversed(skipped))

    def covered(self, j, e):
        part = self.parts[j]
        for other in self.events[j]:
            if other["id"] == e["id"] or other["act"] not in {"withdraw", "replace", "assert"}:
                continue
            if other["key"]["kind"] != e["key"]["kind"] or other["key"]["subject"] != e["key"]["subject"]:
                continue
            left, right = other["span"]
            if left <= part.start and right >= part.stop - len(part.exact) + len(part.exact.rstrip("。 \n\t")):
                return True
        return False

    def gaps(self, events):
        missing = {}
        for e in events:
            if e["id"] not in self.ranges or not monitored(e):
                continue
            first, last = self.ranges[e["id"]]
            gaps = []
            if first:
                prior = self.parts[first - 1]
                if (
                    prior.actor == e["actor"]
                    and relevant(prior.exact, e)
                    and (INTRODUCES.search(prior.exact) or LEADING.search(prior.exact.strip()))
                ):
                    gaps.append(prior.evidence("earlier_qualification"))
            adjacent = True
            for j in range(last + 1, len(self.parts)):
                clause = self.parts[j]
                if clause.actor != e["actor"]:
                    if not SALUTATION.fullmatch(clause.exact):
                        adjacent = False
                    continue
                if SALUTATION.fullmatch(clause.exact):
                    continue
                why = after(clause.exact, e, immediate=adjacent, covered=self.covered(j, e))
                if why:
                    gaps.append(clause.evidence(why))
                    break
                adjacent = False
            if gaps:
                missing[e["id"]] = gaps
        return missing
