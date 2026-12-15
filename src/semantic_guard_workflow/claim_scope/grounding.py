"""Bounded counterchecks. They may weaken an assertion, never authorize it."""

from __future__ import annotations

import re
import unicodedata

from .decision import ADOPTION, QUOTED, adoption

DIGITS = "〇一二三四五六七八九"
COUNT = r"[0-9〇零一二三四五六七八九十百千万]+"
ORDER = re.compile(rf"({COUNT})(?:つ|番|度|回)目|第({COUNT})の(?:説明|定義|主張)|最初の(?:説明|定義|主張)")
RETRACT = re.compile(r"撤回|取り消|取消|取り下げ|取下げ|白紙に戻|撤廃|\b(?:retract|withdraw)\b", re.IGNORECASE)
REVISE = re.compile(r"訂正|差し替|修正|正しくは|に変更|に改め|に替え|\b(?:replace|correct)\b", re.IGNORECASE)
REPORTED = re.compile(
    r"と(?:述べ|言っ|言った|書(?:き|い)|聞いた|伝えた|呼んだ|答えた|ある|いう案|尋ね|言われ|聞かれ|言う人)|かもしれ|としたら|ならば|としても|という仮定|例文|と仮定|[？?]"
)
NO_CHANGE = re.compile(
    r"(?:取り消|取消|取り下げ|取下げ|撤回|訂正|変更|修正|差し替え)[^。？！\n]{0,14}(?:ない|ません|なかった|なければ|ずに|やめ|予定|つもり|かも|するか|したら|すれば)|\b(?:not|never|might|could|if)\b",
    re.IGNORECASE,
)
SPEECH = re.compile(r"[。！？!?\n]")
HEAD = re.compile(
    r"「([^「」]{1,40})」(?:っていうのは|とは|は|の(?:定義|意味|説明)|を[^「」。]{0,10}(?:訂正|撤回))"
)


def number(s):
    if s.isascii() and s.isdecimal():
        return int(s)
    if s == "十":
        return 10
    if len(s) == 1 and s in DIGITS:
        return DIGITS.index(s)
    if re.fullmatch(r"[一二三四五六七八九]?十[一二三四五六七八九]?", s):
        high, low = s.split("十")
        return (DIGITS.index(high) if high else 1) * 10 + (DIGITS.index(low) if low else 0)
    # Unsupported numerals must not be reinterpreted as the last digit.
    return 0


def ordinals(phrase):
    return {number(a or b) if a or b else 1 for a, b in ORDER.findall(unicodedata.normalize("NFKC", phrase))}


def surrounded(raw, span):
    left, right = span
    short = raw[left:right].strip().rstrip("。").strip()
    for start, end in (("「", "」"), ("『", "』"), ("“", "”")):
        if short.startswith(start) and short.endswith(end) and short.count(start) == 1:
            return True
        if raw[:left].count(start) > raw[:left].count(end) and end in raw[right:]:
            return True
    return False


def clauses(raw, span):
    left, right = span
    before = max((m.end() for m in SPEECH.finditer(raw, 0, left)), default=0)
    m = SPEECH.search(raw, max(left, right - 1))
    return raw[before : m.end() if m else len(raw)]


def guard_reference(e, earlier, issues):
    target = e["selector"]
    numbers = ordinals(e["quote"])
    ordered = [
        item
        for item in earlier
        if item["key"]["scope"] == e["key"]["scope"]
        and item["key"]["kind"] == e["key"]["kind"]
        and item["act"] not in ("ask", "quote", "replace", "withdraw")
    ]

    def indexed(n):
        return [ordered[n - 1]["id"]] if 0 < n <= len(ordered) else []

    if numbers:
        named = [item for n in sorted(numbers) for item in indexed(n)]
        if target == "ordinal" and numbers == {e["ordinal"]}:
            return
        if target == "id" and len(numbers) == 1 and named == e["refs"]:
            return
        if target == "key" and len(numbers) == 1 and 0 not in numbers:
            e.update(selector="ordinal", ordinal=next(iter(numbers)))
            return
        ids = named + e["refs"] + indexed(e["ordinal"])
        if 0 in numbers or target == "key":
            ids.extend(item["id"] for item in ordered if item["key"] == e["key"])
        e.update(selector="possible", refs=list(dict.fromkeys(ids)))
        issues.append("ordinal_mismatch")
    elif target == "ordinal":
        issues.append("ordinal_not_in_quote")


def meaning(e, issues):
    from . import engine
    from .reading import read_passage, timeline

    quote = e["quote"]
    if len(quote) > 1200:
        issues.append("meaning_out_of_range")
        return
    result, trace = read_passage(quote)
    assertions = {(o["sense"], o["sign"]) for o in result["claims"] if o["use"] == "assert"}
    if trace["events"] or any(r.get("basis") for r in trace["rows"]):
        if len(trace["rows"]) > 128 or len(trace["events"]) > 128:
            issues.append("too_many_fragments")
            return
        review, _, used = engine.run(timeline(quote, trace))
        e["reading_evidence"] = {
            "program_sha256": used,
            "consistent": review["consistent"],
            "relative_to": "quote",
            "edits": [
                {k: change[k] for k in ("source", "event", "method", "action", "chosen")}
                for change in trace["events"]
            ],
            "items": [
                {
                    k: v
                    for k, v in row.items()
                    if k
                    in (
                        "id",
                        "term",
                        "kind",
                        "source",
                        "clause",
                        "basis",
                        "relation",
                        "attribution",
                        "time",
                        "occurrence",
                        "speech_form",
                        "applies_at",
                        "sense",
                        "sign",
                        "site",
                        "life",
                        "end_event",
                    )
                }
                for row in trace["rows"]
            ],
        }
        if not review["consistent"]:
            issues.append("meaning_link_unverified")
            return
    # Explicit corrections sometimes name a claim by its identifier rather than its lemma.
    if e["act"] == "replace":
        m = re.fullmatch(
            r"(?:([a-zA-Z][a-zA-Z0-9_.-]*)|「開いてる」)\s*(?:は|を)(?:用件|申込み|新規申込み|修理)を受け付ける(?:という)?意味に訂正する。?",
            quote,
        )
        if m and (m[1] is None or m[1] in e["refs"] or m[1] == e["key"]["subject"]):
            assertions.add(("accepting", "support"))
    pair = (e["value"], e["sign"])
    other = (e["value"], "exclude" if e["sign"] == "support" else "support")
    if pair not in assertions or other in assertions:
        issues.append("meaning_mismatch" if assertions else "meaning_unverified")
    labels = HEAD.findall(quote)
    if labels and not any(k in ("開いてる", "開いてる？", "開いている", "開いている？") for k in labels):
        issues.append("different_lemma")


def inspect_event(e, raw, previous, review=None):
    act, key = e["act"], e["key"]
    phrase = e["quote"]
    if "clarifies" in e:
        phrase = phrase.split("。", 1)[1]
    context = clauses(raw, e["span"])
    issues = []
    direct = True
    if act in ("withdraw", "replace", "assert"):
        normalized = unicodedata.normalize("NFKC", phrase)
        versions = {number(v) for v in re.findall(rf"第({COUNT})版", normalized)}
        if review and review.get("uncovered"):
            issues.append("decision_context_omitted")
            direct = False
        if review is not None and versions:
            matches = {
                s["version"]
                for s in review["slots"]
                if s["subject"] == key["subject"] and s["state"] == "current"
            }
            if matches and 0 not in matches:
                versions = matches
        if versions and versions != {key["version"]}:
            issues.append("version_mismatch")
        for tag, pattern in (
            ("scope", r"(?:問い|案件|用途)\s*([A-Za-z][A-Za-z0-9_.-]*)"),
            ("time", r"(?:時点)\s*([A-Za-z][A-Za-z0-9_.-]*)"),
        ):
            declared = set(re.findall(pattern, phrase))
            if declared and declared != {key[tag]}:
                issues.append(tag + "_mismatch")
        if surrounded(raw, e["span"]):
            issues.append("quoted_text")
            direct = False
        outside = QUOTED.sub("", context)
        if (
            REPORTED.search(outside)
            and (act != "assert" or key["kind"] in ("decision", "request"))
            and not (act == "assert" and key["kind"] == "decision" and e.get("value") in ADOPTION)
        ):
            issues.append("indirect_speech")
            direct = False
        if key["kind"] == "decision" and e.get("value") in ADOPTION:
            direction = adoption(e, review)
            if direction != e["sign"]:
                issues.append("opposite_decision" if direction else "decision_unverified")
                direct = False
        if key["kind"] == "decision" and re.fullmatch(
            r"(?:では|じゃあ)?(?:そのように|それで|その方向で)(?:頼もう|お願い|進めて)?[。！! ]*", phrase.strip()
        ):
            issues.append("decision_target_missing")
            direct = False
    if act in ("withdraw", "replace"):
        op = RETRACT if act == "withdraw" else REVISE
        explicit_revision = (
            act == "replace"
            and review is not None
            and review.get("antecedent")
            and any(step["effect"] == "revise" for step in review["frames"])
        )
        if not op.search(QUOTED.sub("", phrase)) or (NO_CHANGE.search(outside) and not explicit_revision):
            issues.append("change_not_stated")
            direct = False
        if act == "replace" and RETRACT.search(phrase) and not REVISE.search(phrase):
            issues.append("withdrawal_is_not_replacement")
            direct = False
        word = re.match(r"^([A-Za-z][A-Za-z0-9_.-]*)\s*(?:の|を|は)", phrase.strip())
        if (
            word
            and e["selector"] == "id"
            and word[1] not in (*e["refs"], key["subject"], key["scope"], key["time"])
        ):
            issues.append("different_identifier")
            direct = False
        if e["selector"] in ("id", "key"):
            candidates = [
                i["id"]
                for i in previous
                if i["act"] not in ("quote", "ask", "withdraw")
                and re.search(r"(?<![A-Za-z0-9_.-])" + re.escape(i["id"]) + r"(?![A-Za-z0-9_.-])", phrase)
            ]
            if candidates and e["selector"] == "id" and set(candidates) != set(e["refs"]):
                e.update(selector="possible", refs=list(dict.fromkeys(e["refs"] + candidates)))
                issues.append("identifier_mismatch")
            elif candidates and e["selector"] == "key":
                e.update(selector="id" if len(candidates) == 1 else "possible", refs=candidates)
        guard_reference(e, previous, issues)
    if (
        act in ("assert", "replace")
        and key["kind"] == "meaning"
        and key["subject"] in ("open", "opening")
        and e.get("value") in ("business", "physical", "accepting", "vacant")
    ):
        if review is None:
            meaning(e, issues)
        elif review["decisions"][0]["sign"] != e["sign"]:
            issues.append("meaning_unverified")
    return direct, issues
