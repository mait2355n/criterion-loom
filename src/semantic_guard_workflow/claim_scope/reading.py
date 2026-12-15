"""Candidate discovery. Keep superseded explanations and their source intervals."""

from __future__ import annotations

import re

from . import engine
from .reader import inspect
from .validation import check


def position(source):
    return {"start": source["start"], "stop": source["end"], "exact": source["exact"]}


def timeline(text, trace):
    rows = [
        {
            "id": r["id"],
            "event": r["event"],
            "role": r["kind"],
            "life": r["life"],
            "number": r["number"],
            "useKind": (r["claim"] or {}).get("use", ""),
            "endEvent": r["end_event"],
            "group": r["group"],
            "site": r["site"] or "",
            "term": r["term"] or "",
            "sign": r["sign"] or "",
            "sense": r.get("sense") or "",
            "basis": r.get("basis", []),
            "relation": r.get("relation") or "",
            "clause": position(r["clause"]) if r.get("clause") else None,
            "attribution": position(r["attribution"]) if r.get("attribution") else None,
            "moment": position(r["time"]) if r.get("time") else None,
            "occurrence": position(r["occurrence"]) if r.get("occurrence") else None,
            "appliesAt": position(r["applies_at"]) if r.get("applies_at") else None,
            "source": position(r["source"]),
        }
        for r in trace["rows"]
    ]
    edits = [
        {
            "event": e["event"],
            "action": e["action"],
            "method": e["method"],
            "role": e["role"] or "",
            "ordinal": (e["order"][1] if e["order"] and isinstance(e["order"][1], int) else 0),
            "site": e["site"] or "",
            "term": e["word"] or "",
            "sign": e["sign"] or "",
            "chosen": e["chosen"],
            "before": e["before"],
            "after": e["after"],
            "source": position(e["source"]),
        }
        for e in trace["events"]
    ]
    return {"text": text, "rows": rows, "edits": edits}


REQUIREMENTS = {
    "business": ["target", "time"],
    "accepting": ["target", "time", "service"],
    "physical": ["target", "time", "aperture", "extent"],
    "vacant": ["target", "time"],
}


def questions(text):
    """Prompt review without filling in the speaker's unstated assumptions."""
    rows = []
    for match in re.finditer(r"[^。！？!?\n]*(?:開いて(?:い)?る|あいてる)[^。！？!?\n]*[？?]", text):
        sentence = match.group()
        fields = ["sense", "target", "time"]
        if re.search(r"隣|となり|横|向かい|そば", sentence):
            fields.extend(["reference_point", "referent"])
        if re.search(r"けれど|けど|だが|なのに|から|ので|混んで|混雑", sentence):
            fields.append("purpose_of_context")
        rows.append({"span": list(match.span()), "quote": sentence, "check": fields})
    return rows


def read_passage(text, frames=None):
    """Do not count a decision edit again among definitions of a word."""
    from .decision import LABEL, parse

    if frames is None:
        frames = parse(text) if LABEL.search(text) else []
    protected = []
    proposals = set()
    for f in frames:
        if f["op"] in {"vote", "adopt", "name", "scoped", "decide"} and f["subject"]:
            proposals.add(f["subject"])
        if (
            proposals
            and f["op"] in {"cancel", "revise", "maintain", "hold", "suspend"}
            and (f["subject"] in proposals or re.search("判断|決定|採否|不採用|提案", f["exact"]))
            and not re.search("意味|定義|語義|読み方|解釈|説明|開いて(?:い)?る", f["exact"])
        ):
            protected.append((f["start"], f["stop"]))
    return inspect(text, decision_spans=protected)


def inspect_text(text):
    from .decision import preview

    discourse, review_code = preview(text)
    result, trace = read_passage(text, discourse["frames"] if discourse else None)
    data = timeline(text, trace)
    prompts = questions(text)
    check(len(data["rows"]) <= 128 and len(data["edits"]) <= 128, "too_many_fragments")
    evidence, method, used = engine.run(data)
    check(review_code is None or review_code == used, "engine_unavailable")
    flags = []
    for e in trace["events"]:
        if e["method"] == "qualification":
            flags.append({"event": e["event"], "reason": "context_requires_review"})
        if e["method"] in ("uncertain", "missing"):
            flags.append({"event": e["event"], "reason": "unresolved_target"})
    if not evidence["consistent"]:
        flags.append({"reason": "timeline_mismatch"})
    for c in result["claims"] + result["unassessed"]:
        check(
            0 <= c["start"] < c["end"] <= len(text) and text[c["start"] : c["end"]] == c["exact"], "span_mismatch"
        )
    return {
        "schema_version": "claim-scope-result/v1",
        "status": "ok",
        "mode": "reading",
        "input_sha256": engine.digest(text.encode()),
        "human_decision": "pending",
        "external_effects": False,
        "engine": method,
        "program_sha256": used,
        "topic": "提案の採否" if discourse and "開いてる" not in text and not result["claims"] else "開いてる",
        **({"decision_review": discourse} if discourse else {}),
        "review_questions": prompts,
        "requirements_by_reading": REQUIREMENTS if prompts else {},
        "coverage": "partial",
        "answer": None,
        "issues": flags,
        "candidates": result["claims"] if evidence["consistent"] else [],
        "unassessed": result["unassessed"],
        "timeline": evidence,
        "rows": [
            {
                **{
                    key: v[key]
                    for key in (
                        "basis",
                        "relation",
                        "attribution",
                        "time",
                        "occurrence",
                        "applies_at",
                        "speech_form",
                    )
                    if key in v
                },
                "use": (v.get("claim") or {}).get("use"),
                **{
                    k: v[k]
                    for k in (
                        "id",
                        "event",
                        "kind",
                        "term",
                        "source",
                        "clause",
                        "group",
                        "site",
                        "label",
                        "number",
                        "sense",
                        "sign",
                        "life",
                        "end_event",
                    )
                },
            }
            for v in trace["rows"]
        ],
        "edits": [
            {
                k: list(v[k]) if isinstance(v[k], tuple) else v[k]
                for k in (
                    "event",
                    "source",
                    "action",
                    "role",
                    "method",
                    "chosen",
                    "order",
                    "site",
                    "word",
                    "sign",
                )
            }
            for v in trace["events"]
        ],
    }
