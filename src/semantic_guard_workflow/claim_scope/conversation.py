"""Resolve an adjacent counterstatement or follow-up across declared source turns.

An antecedent here is historical evidence for the words adopted. It is not
permission to act and it is not a live dependency on another person's choice.
"""

from __future__ import annotations

import re

from .decision import (
    ADOPTION,
    RATIFY,
    REFUSAL,
    frame,
    intro,
    parse,
    proposal_context,
    segments,
)

SENSES = {"accepting", "vacant", "physical", "business"}
MEANING_ADOPT = re.compile(
    r"(?:この|その|先ほどの)(?:定義|説明|意味|読み|解釈|語義)"
    r"(?:を(?:ここでも|この場でも|そのまま)?(?:採る|採用する|採用します|採用した)|"
    r"で(?:使う|使います|用いる|用います|いく|行く)|に(?:する|します))"
)
MEANING_EXCLUDE = re.compile(
    r"(?:この|その|先ほどの)(?:意味|解釈|読み|語義)(?:を(?:除く|除外する)|では(?:使わない|使いません|用いない))"
)
PREVIOUS = re.compile(r"昨日|きのう|前回|先週|先日|以前|昨夜")
NOW = re.compile(r"今日|きょう|今回|本日|今(?:も|は)|現在")


def declared_sign(row):
    if row["value"] not in REFUSAL:
        return row["sign"]
    return "exclude" if row["sign"] == "support" else "support"


def prior_meaning(old):
    from .reading import read_passage

    if old["key"]["subject"] not in ("open", "opening") or old.get("value") not in SENSES:
        return None
    if len(old["quote"]) > 1200:
        return None
    result, trace = read_passage(old["quote"])
    if len(result["claims"]) != 1 or trace["events"] or len(trace["rows"]) != 1:
        return None
    found = result["claims"][0]
    if found["use"] not in {"assert", "quote"} or found["sense"] != old["value"] or found["sign"] != old["sign"]:
        return None
    if found["use"] == "quote" and old["act"] != "quote":
        return None
    return found


def link(old, new, docs, previous=None):
    """Recognize an explicit adoption or maintenance. Do not infer a missing turn."""
    if new["act"] not in {"assert", "replace"} or old["act"] not in {"quote", "assert"}:
        return None
    if not all(r["binding"] == "explicit" and r["linkClear"] for r in (old, new)):
        return None
    if old["actor"] == "unknown" or new["actor"] not in {"user", "ai"}:
        return None
    before, after = old["key"], new["key"]
    if not all(before[k] == after[k] for k in ("kind", "subject", "slot", "version", "scope")):
        return None
    if before["time"] != after["time"] and not (
        PREVIOUS.search(old["quote"])
        and NOW.search(new["quote"])
        and before["time"] in {"yesterday", "previous", "past"}
        and after["time"] in {"today", "current", "now"}
    ):
        return None
    # The current response must itself be a single explicit speech act.
    text = new["quote"]
    if (new["act"] != "replace" and len(list(segments(text))) != 1) or re.search(
        r"[?？]|だったら|ただし|採用するなら|と仮定", text
    ):
        return None
    clause = intro(text)
    if PREVIOUS.search(text) and not NOW.search(text):
        return None
    source_pair = [docs[old["source"]], docs[new["source"]]]
    subject = before["subject"]
    start, stop = new["span"]
    version = before["version"]
    required = old["sign"]
    if before["kind"] == "decision" and new.get("value") in ADOPTION and old.get("value") in ADOPTION:
        if (
            previous
            and old["actor"] == new["actor"] == old["origin"] == old["writer"]
            and old["act"] == new["act"] == "assert"
        ):
            # Follow an explicit reaffirmation chain. Each turn has its own
            # source coordinates. A lone yes or a switched version is insufficient.
            prior_frames = previous["frames"]
            then = prior_frames[-1]
            current = parse(text, len(previous["sources"]), start)
            if (
                len(current) == 1
                and current[0]["op"] == "maintain"
                and current[0]["period"] == "current"
                and current[0]["subject"] in ("", subject)
                and current[0]["ordinal"] == 0
                and then["op"] in ("adopt", "maintain")
                and len(prior_frames) < 64
            ):
                return {
                    "sources": [*previous["sources"], docs[new["source"]]],
                    "frames": [*prior_frames, *current],
                    "subjects": [subject],
                }
        prior = proposal_context(old, docs)
        if prior is None or len(prior["frames"]) != 1:
            return None
        a = prior["frames"][0]
        if (
            a["op"] not in {"vote", "quote"}
            or a["subject"] != subject
            or a["sign"] != declared_sign(old)
            or a["version"] not in {0, version}
        ):
            return None
        if a["op"] == "quote" and old["act"] != "quote":
            return None
        if new["act"] == "replace":
            # A replacement still has to pass the identifier, key, and
            # authority checks in Scope. Do not expand the caller's target.
            if (
                new["target"] != {"id": old["id"]}
                or old["actor"] != new["actor"]
                or old["act"] != "assert"
                or a["op"] != "vote"
                or old["key"] != new["key"]
            ):
                return None
            correction = parse(text, 1, start)
            if [f["op"] for f in correction] not in [["revise"], ["marker", "revise"]]:
                return None
            if correction[-1]["subject"] != subject:
                return None
            return {"sources": source_pair, "frames": [a, *correction], "subjects": [subject]}
        if RATIFY.fullmatch(clause) and not clause.startswith("そう決めた"):
            # The earlier claim is being cited, irrespective of the role
            # supplying it. Keep the original source id and actor visible.
            if (
                "案で" in clause
                or "案に" in clause
                or clause.startswith(("それで", "これで", "それに", "これに"))
            ) and a["sign"] != "support":
                return None
            a.update(op="quote", voice="quotation")
            b = frame(1, start, stop, text, "adopt", subject, a["sign"], version=a["version"])
        else:
            now = parse(text, 1, start)
            if (
                len(now) != 1
                or now[0]["op"] != "maintain"
                or now[0]["subject"] not in ("", subject)
                or now[0]["ordinal"] != 0
                or now[0]["period"] != "current"
            ):
                return None
            if (
                old["actor"] != new["actor"]
                or old["act"] != "assert"
                or a["op"] != "vote"
                or old["actor"] != old["writer"]
                or old["actor"] != old["origin"]
            ):
                return None
            b = now[0]
    elif before["kind"] == "meaning" and new["act"] == "assert" and old.get("value") == new.get("value"):
        if not prior_meaning(old):
            return None
        if MEANING_ADOPT.fullmatch(clause):
            op = "adopt"
        elif MEANING_EXCLUDE.fullmatch(clause) and required == "support":
            op = "exclude"
        else:
            return None
        a = frame(0, *old["span"], old["quote"], "quote", subject, required, voice="quotation", version=version)
        b = frame(1, start, stop, text, op, subject, "exclude" if op == "exclude" else required, version=version)
    else:
        return None
    return {"sources": source_pair, "frames": [a, b], "subjects": [subject]}


def adjacent(events, passages, gaps):
    out = {}
    for event in events:
        predecessor = passages.predecessor(event)
        if not predecessor:
            continue
        prior, skipped = predecessor
        if prior["id"] in gaps:
            continue
        previous = out.get(prior["id"])
        program = link(prior, event, passages.docs, previous[1] if previous else None)
        if program:
            out[event["id"]] = (prior["id"], program, [p.evidence("salutation") for p in skipped])
    return out
