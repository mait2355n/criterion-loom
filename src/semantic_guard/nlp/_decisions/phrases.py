"""Read clauses and canonicalize phrases while retaining offsets in the source."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from typing import TypedDict

from . import patterns as rx


class SpeakerSpan(TypedDict):
    start: int
    stop: int
    exact: str


def segments(text: str) -> Iterator[tuple[int, int]]:
    """Do not split on punctuation inside a quote. Keep code point offsets."""
    stack: list[str] = []
    start = 0
    for i, ch in enumerate(text):
        if stack and stack[-1] == ch:
            stack.pop()
        elif ch in rx.DELIMS:
            stack.append(rx.DELIMS[ch])
        if not stack and ch in "。！？!?\n；;":
            if text[start : i + 1].strip():
                yield start, i + 1
            start = i + 1
    if text[start:].strip():
        yield start, len(text)


def number(raw: str) -> int:
    s = unicodedata.normalize("NFKC", raw)
    if s.isascii() and s.isdecimal():
        return int(s)
    if s == "十":
        return 10
    if len(s) == 1 and s in rx.DIGITS:
        return rx.DIGITS.index(s)
    if re.fullmatch(r"[一二三四五六七八九]?十[一二三四五六七八九]?", s):
        high, low = s.split("十")
        return (rx.DIGITS.index(high) if high else 1) * 10 + (rx.DIGITS.index(low) if low else 0)
    # Unsupported numerals must not be reinterpreted as the last digit.
    return 0


def intro(raw: str) -> str:
    current = raw.strip().rstrip("。！!；;").strip()
    current = re.sub(r"(?:んだ|のだ|だ)?(?:よ|ね)$", "", current)
    # Strip only recognized introductory phrases. An arbitrary prefix
    # can identify a different author, condition, version or beneficiary.
    while match := rx.INTRO.match(current):
        if current[match.end() :].startswith("の"):
            break
        current = current[match.end() :].lstrip()
    return current


def subjects(fragment: str) -> list[str]:
    return list(dict.fromkeys(rx.LABEL.findall(fragment)))


def labels(fragment: str) -> list[str]:
    """Parse a list with shared predicate, without accepting a subpart of p."""
    names = subjects(fragment)
    if not names or len(names) > 16:
        return []
    rest = fragment
    for i, name in enumerate(names):
        exam = re.match(r"^(?:" + rx.PROPOSAL + r"\s*)?[「『“]?" + re.escape(name) + r"[」』”]?(?:案)?", rest)
        if not exam:
            return []
        rest = rest[exam.end() :].strip()
        if i < len(names) - 1:
            sep = re.match(r"(?:も|と|及び|および|ならびに|、|,)[、, ]*", rest)
            if not sep:
                return []
            rest = rest[sep.end() :]
    if not re.fullmatch(
        r"(?:のほう|の方|そのもの|自体|の両方|の双方|の二案|の二つ)?(?:だけ|のみ)?(?:を|は|に|も|とも|ともに|をともに|については|に関しては)?[、, ]*(?:両方とも|両方|どちらも|いずれも|正式に|今は|今回|今回は|そのまま|やはり|ここで|明確に|実際に)?",
        rest,
    ):
        return []
    return names


def declarations(value: str) -> tuple[list[str], str]:
    phrase = re.sub(r"のは(?:今回|今日|今|現在)(?:だ|です)$", "", value)
    phrase = re.sub(
        r"(?:こと(?:を|は|に)|と)(?:決め(?:た|る|ました)|決定(?:する|した|しました))$", "", phrase
    )
    phrase = (
        re.sub(r"(?:ことにした|とする)$", "", phrase)
        if re.search(r"(?:採る|採らない|使う|使わない|見送る|外す)ことにした", phrase)
        else phrase
    )
    decided = re.fullmatch(r"(.+?)(?:に決めた|の採用だけ決めた)", phrase)
    if decided and (names := labels(decided[1])):
        return names, "support"
    informal = re.fullmatch(r"(.+?)(?:で(?:いく|行く|進める|決まり)|に(?:した|する|します))", phrase)
    if informal and (names := labels(informal[1])):
        return names, "support"
    refuse = re.fullmatch(r"(.+?)に(?:しない|しません|しなかった)", phrase)
    if refuse and (names := labels(refuse[1])):
        return names, "exclude"
    m = rx.NEG.search(phrase)
    sign = "exclude"
    if not m:
        m = rx.POS.search(phrase)
        sign = "support"
    if not m:
        return [], ""
    refs = labels(phrase[: m.start()].strip())
    return refs, sign


def target(fragment: str) -> tuple[str, int, str] | None:
    prefix = fragment.strip().strip("、,")
    if prefix.endswith(("を", "は", "も", "に")):
        prefix = prefix[:-1].strip()
    if prefix in {"それ", "あれ", "これ", "今の", "その件", "直前の", "さっきの"}:
        return "", 0, ""
    order = rx.ORDINAL.match(prefix)
    if order:
        n = number(order[1] or order[2]) if order[1] or order[2] else (2 if order[0] == "後者" else 1)
        prefix = prefix[order.end() :].removeprefix("の").strip()
        if not n:
            return None
    else:
        n = 0
    prefix = re.sub(r"^(?:先ほど|昨日|さっき|本日|今日|先|以前|直前|最初|今)の", "", prefix)
    m = re.fullmatch(
        r"(?:(?:"
        + rx.PROPOSAL
        + r")?\s*("
        + rx.IDENTIFIER
        + r")(?:案)?(?:についての|に対する|を巡る|に関する|の|について)?\s*)?(?:(採用|不採用)(?:の)?)?(?:"
        + rx.BIND.pattern
        + r")?(?:だけ|のみ)?",
        prefix,
    )
    if not m or not (n or prefix):
        return None
    return m[1] or "", n, {"採用": "support", "不採用": "exclude"}.get(m[2], "")


def mentioned_speaker(raw: str, offset: int) -> SpeakerSpan | None:
    """Locate a named source outside the quotation. Never resolve an identity."""
    person = rx.PERSON_OTHER + r"|担当者|先方|AI|第三者|店長|上長|代表|[一-龥]{1,6}|[ァ-ヿー]{2,12}"
    before = re.match(
        r"\s*(?:(?:"
        + rx.PRESENT
        + "|"
        + rx.PAST
        + r")[、, ]*)?(?:私の|僕の)?("
        + person
        + r")(?:は|が|には)[、, ]*[「『“]",
        raw,
    )
    after = re.search(
        r"[」』”](?:っていうのが|というのが|って言ったのは|と言ったのは)("
        + person
        + r")(?:の(?:意見|言葉|発言|判断|結論)|だ|です|[よね。])",
        raw,
    )
    printed = before or after
    if not printed or re.fullmatch(rx.PRESENT + "|" + rx.PAST + "|" + rx.PERSON, printed[1]):
        return None
    return {"start": offset + printed.start(1), "stop": offset + printed.end(1), "exact": printed[1]}


def units(text: str) -> Iterator[tuple[int, int, str]]:
    for a, b in segments(text):
        sentence = text[a:b]
        # Modal, quoted and reported predicates can govern the entire
        # coordination. Only split unambiguously direct declarations.
        if not (
            rx.NOT_SPEECH.search(sentence)
            or any(x in sentence for x in rx.DELIMS)
            or rx.VOICE.match(sentence.strip())
            or re.search("と言|と述|らしい|が決め|たら|れば|なら", sentence)
        ):
            for join in rx.JOIN.finditer(text, a, b):
                normalized = text[a : join.start()] + rx.JOIN_VERBS.get(join[1], join[1])
                if not declarations(intro(normalized))[0]:
                    break
                yield a, join.end(), normalized
                a = join.end()
        yield a, b, text[a:b]
