"""Bind Japanese decision readings to their sources before discourse replay.

The historical reader only sees the original text. Compare the entire ordered
reading, not only the substrings selected by a caller or the final vote. A
separate literal check covers simple votes and numbered withdrawals even when
the input is free text. Neither check authenticates the speaker.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from semantic_guard.core.models import (
    AuditFinding,
    ContentDigest,
    EvidenceItem,
    EvidenceTier,
    Finality,
    ObligationState,
    ObligationVerdict,
    Severity,
    UnknownItem,
)
from semantic_guard.core.strict_schema import sha256_canonical
from semantic_guard.nlp import japanese_decisions as reader

_MAX_TEXT = 1200
_MAX_TOTAL_TEXT = 8192
_MAX_FRAMES = 128
_MAX_SOURCES = 64
_MAX_REVIEWS = 32

# These checks use the actual source slice, independently of the proposed
# frame, its quote and its ordinal. Keep the accepted language narrow.
_DIRECT_VOTE = re.compile(
    r"(?:提案|文案|案|候補)?([A-Za-z][A-Za-z0-9_.-]{0,63})(?:案)?"
    r"(?:の第([0-9０-９]+)版)?(?:を|は)(採る|採用する|採らない|採用しない|保留する)"
)
_DIRECT_CHANGE = re.compile(
    r"(?:(?:(?P<ordinal>[0-9０-９]+|[一二三四五六七八九十])(?:つ目|番目|件目|個目)"
    r"|第(?P<number>[0-9０-９]+|[一二三四五六七八九十]))の)?"
    r"(?:(?P<kind>提案|文案|案|候補)?(?P<subject>[A-Za-z][A-Za-z0-9_.-]{0,63})(?:案)?"
    r"(?:の第(?P<version>[0-9０-９]+)版)?(?:の(?=決定|判断|採否|採用|不採用))?)?"
    r"(?:(?:決定|判断|採否)|(?P<old>採用|不採用))?を"
    r"(?:撤回する|取り消す|取り下げる|(?P<new>採用|不採用|保留)に(?:訂正|修正)する)"
)
_FRAME_FIELDS = (
    "source",
    "start",
    "stop",
    "exact",
    "op",
    "subject",
    "target_kind",
    "sign",
    "voice",
    "period",
    "version",
    "ordinal",
    "immediate",
    "label",
    "reported_by",
)
_OBLIGATION = "ob.claim-scope.source-alignment"
_EVIDENCE = "ev.nlp.decision-source"


def _literal_fields(fragment: str) -> dict[str, Any]:
    clause = fragment.strip().rstrip("。！!；;").strip()
    purpose = re.match(r"(表紙|本文)(?:には|では|は|に)", clause)
    if purpose:
        clause = clause[purpose.end() :]
    direct = {
        "voice": "self",
        "period": "current",
        "immediate": False,
        "label": purpose[1] if purpose else None,
    }
    if vote := _DIRECT_VOTE.fullmatch(clause):
        if vote[2] and not int(vote[2]):
            return {}
        hold = vote[3] == "保留する"
        return {
            **direct,
            "op": "suspend" if hold else "vote",
            "subject": vote[1],
            "target_kind": "wording" if clause.startswith("文案") else None,
            "ordinal": 0,
            "version": int(vote[2] or 0),
            "sign": "" if hold else "support" if vote[3] in ("採る", "採用する") else "exclude",
        }
    if change := _DIRECT_CHANGE.fullmatch(clause):
        raw = change["ordinal"] or change["number"]
        if not raw and not change["subject"]:
            return {}
        n = int(raw or 0) if not raw or raw.isdecimal() else "一二三四五六七八九十".index(raw) + 1
        if (
            (raw and not n)
            or (change["version"] and not int(change["version"]))
            or (change["old"] and change["new"])
        ):
            return {}
        signs = {"採用": "support", "不採用": "exclude", "保留": "hold", None: ""}
        return {
            **direct,
            "op": "revise" if change["new"] else "cancel",
            "ordinal": n,
            "subject": change["subject"] or "",
            "target_kind": "wording" if change["kind"] == "文案" else None,
            "version": int(change["version"] or 0),
            "sign": signs[change["new"] or change["old"]],
        }
    return {}


def _text(value: Any, name: str, limit: int = _MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} must be nonblank text of at most {limit} characters")
    return value


def _list(value: Any, name: str, limit: int, *, empty: bool = False) -> list:
    if not isinstance(value, list) or len(value) > limit or not (value or empty):
        raise ValueError(f"{name} must contain {0 if empty else 1} to {limit} entries")
    return value


def _object(value: Any, name: str) -> dict:
    if isinstance(value, dict):
        return value
    raise ValueError(f"Each {name} must be an object")


@dataclass
class SourceCheck:
    mode: str
    reviews: list[dict] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    literal_reviews: list[int] = field(default_factory=list)

    @property
    def state(self) -> ObligationState:
        if any(issue["state"] == "refuted" for issue in self.issues):
            return ObligationState.REFUTED
        if self.issues:
            return ObligationState.UNPROVED
        return ObligationState.SATISFIED

    @property
    def can_replay(self) -> bool:
        return not any(i["code"] in {"mismatch", "literal_mismatch", "unverified_frame"} for i in self.issues)

    def evidence(self) -> EvidenceItem:
        # Expose coordinates and readings. Do not echo the document or
        # arbitrary caller-supplied quotations into a durable report.
        reviews = []
        for review in self.reviews:
            sources = [
                {"id": s["id"], "actor": s["actor"], "length": len(s["text"])} for s in review["sources"]
            ]
            frames = []
            for frame in review["frames"]:
                row = {k: v for k, v in frame.items() if k not in ("exact", "reported_by")}
                if frame.get("reported_by"):
                    row["reported_by"] = {k: frame["reported_by"][k] for k in ("start", "stop")}
                frames.append(row)
            reviews.append(
                {
                    "sources": sources,
                    "subjects": review["subjects"],
                    "frames": frames,
                    "through_end": review["through_end"],
                }
            )
        return EvidenceItem(
            evidence_id=_EVIDENCE,
            tier=EvidenceTier.NLP_SIGNAL,
            summary="Japanese decision reading and source comparison (bounded rules)",
            source_ref="nlp:japanese-decisions",
            digest=ContentDigest(value=sha256_canonical({"reviews": self.reviews})),
            metadata={
                "mode": self.mode,
                "authority": "signal_only",
                "reviews": reviews,
                "literal_reviews": self.literal_reviews,
                "issues": self.issues,
            },
        )

    def obligation(self) -> ObligationVerdict:
        state = self.state
        return ObligationVerdict(
            obligation_id=_OBLIGATION,
            description="Decision frames must agree with supported source readings in occurrence order.",
            state=state,
            finality=Finality.PROVISIONAL if state == ObligationState.UNPROVED else Finality.TERMINAL,
            required_min_tier=EvidenceTier.NLP_SIGNAL,
            blocking=True,
            supporting_evidence_ids=(_EVIDENCE,) if state == ObligationState.SATISFIED else (),
            contradicting_evidence_ids=(_EVIDENCE,) if state == ObligationState.REFUTED else (),
            reason=next(
                (i["code"] for i in self.issues if i["state"] == state.value),
                (
                    "source_frames_match"
                    if self.mode == "annotated"
                    else "literal_sequence_match"
                    if self.literal_reviews
                    else "rule_based_reading"
                ),
            ),
        )

    def findings(self) -> tuple[AuditFinding, ...]:
        if self.state != ObligationState.REFUTED:
            return ()
        issue = next(i for i in self.issues if i["state"] == "refuted")
        return (
            AuditFinding(
                finding_id="finding.claim-scope.source-mismatch",
                rule_id="claim_scope.source_mismatch",
                severity=Severity.BLOCKER,
                category="consistency",
                message=(
                    f"Review {issue['review']}, frame {issue['frame']}: {issue['field']} conflicts with "
                    f"source {issue['source']} [{issue['start']}, {issue['stop']}). Replay withheld."
                ),
                suggested_fix="Compare the original passage with the frame fields in the decision-source evidence.",
                evidence_ids=(_EVIDENCE,),
                needs_human_decision=True,
            ),
        )

    def unknowns(self) -> tuple[UnknownItem, ...]:
        if not any(issue["state"] == "unproved" for issue in self.issues):
            return ()
        return (
            UnknownItem(
                unknown_id="unknown.claim-scope.source-reading",
                question="Which decision or reference is intended in the unresolved source passages?",
                reason="The bounded reader could not establish a unique reading. Inspect the source offsets.",
                blocking=True,
                owner="human",
                related_obligation_ids=(_OBLIGATION,),
            ),
        )


def _at(review: int, index: int, frame: dict) -> dict:
    return {
        "review": review,
        "frame": index,
        "source": frame["source"],
        "start": frame["start"],
        "stop": frame["stop"],
    }


def _difference(where: dict, key: str, expected: Any, supplied: Any, code: str = "mismatch") -> dict:
    issue = {
        **where,
        "field": key,
        "code": code,
        "state": "unproved" if code == "unverified_frame" else "refuted",
    }
    if key not in ("exact", "reported_by", "label") and all(
        type(v) in (bool, int, str, type(None)) and (not isinstance(v, str) or len(v) <= 64)
        for v in (expected, supplied)
    ):
        issue.update(expected=expected, supplied=supplied)
    return issue


def _same(expected: Any, supplied: Any) -> bool:
    # True == 1 in Python, but a JSON boolean cannot stand in for an index.
    if type(expected) is not type(supplied):
        return False
    if isinstance(expected, dict):
        return expected.keys() == supplied.keys() and all(_same(v, supplied[k]) for k, v in expected.items())
    return expected == supplied


def _with_original_span(frame: dict, proposed: dict, text: str) -> dict:
    """Allow trimming whitespace and a final 。 only at this occurrence.

    Never align by searching for the same words elsewhere. A question mark,
    reported speech or negative suffix remains part of the comparison.
    """
    left, right = proposed.get("start"), proposed.get("stop")
    if type(left) is not int or type(right) is not int:
        return frame
    if not frame["start"] <= left < right <= frame["stop"]:
        return frame
    if text[left:right] != proposed.get("exact"):
        return frame
    prefix = text[frame["start"] : left]
    suffix = text[right : frame["stop"]]
    if prefix.strip() or suffix.strip() not in ("", "。"):
        return frame
    return {**frame, "start": left, "stop": right, "exact": text[left:right]}


def _compare_frames(
    check: SourceCheck, index: int, sources: list[dict], frames: list[dict], supplied: list
) -> None:
    if len(supplied) != len(frames):
        mismatch = next(
            (
                i
                for i, (a, b) in enumerate(zip(frames, supplied, strict=False))
                if isinstance(b, dict) and (a["source"], a["start"]) != (b.get("source"), b.get("start"))
            ),
            min(len(frames) - 1, len(supplied)),
        )
        where = _at(index, mismatch, frames[mismatch])
        check.issues.append(_difference(where, "frame_count", len(frames), len(supplied)))
    for pos, (original, provided) in enumerate(zip(frames, supplied, strict=False)):
        provided = _object(provided, "frame")
        text = sources[original["source"]]["text"]
        expected = _with_original_span(original, provided, text)
        frames[pos] = expected
        uncertain = original["op"] == "hold" or original["voice"] == "unparsed"
        for key in _FRAME_FIELDS:
            # Older annotations had no target_kind. Replay always uses the
            # independently extracted value, never a caller-selected default.
            if key == "target_kind":
                if key not in provided:
                    continue
                if original["subject"] and provided[key] == expected.get(key, "proposal"):
                    continue
            if _same(expected.get(key), provided.get(key)):
                continue
            positional = key in ("source", "start", "stop", "exact")
            code = "unverified_frame" if uncertain and not positional else "mismatch"
            where = _at(index, pos, expected)
            check.issues.append(_difference(where, key, expected.get(key), provided.get(key), code))


def _compare_literal(check: SourceCheck, where: dict, expected: dict, frame: dict) -> None:
    for key, value in expected.items():
        if not _same(value, frame.get(key)):
            check.issues.append(_difference(where, key, value, frame.get(key), "literal_mismatch"))


def _check_literals(check: SourceCheck, index: int, sources: list[dict], frames: list[dict]) -> None:
    """Check a closed sequence without using the reader's segmentation.

    In a more complex context, the same wording can instead be a quotation or
    a correction. Such readings still have full comparison against submissions.
    """
    clauses = []
    for source, item in enumerate(sources):
        for match in re.finditer(r"[^。！!；;\n]+[。！!；;\n]?", item["text"]):
            if not match[0].strip():
                continue
            fields = _literal_fields(match[0])
            if not fields:
                return
            clauses.append(dict(source=source, start=match.start(), stop=match.end(), **fields))
    if not clauses:
        return
    check.literal_reviews.append(index)
    if len(clauses) != len(frames):
        where = _at(index, 0, clauses[0])
        check.issues.append(_difference(where, "frame_count", len(clauses), len(frames), "literal_mismatch"))
    for pos, (expected, frame) in enumerate(zip(clauses, frames, strict=False)):
        _compare_literal(check, _at(index, pos, expected), expected, frame)


def _check_review(
    check: SourceCheck, index: int, sources: list[dict], given: dict | None, through_end: bool
) -> None:
    if type(through_end) is not bool:
        raise ValueError("through_end must be a boolean")
    frames = reader.parse(sources)
    if not frames or len(frames) > _MAX_FRAMES:
        raise ValueError(f"A decision review requires 1 to {_MAX_FRAMES} parsed frames")
    _check_literals(check, index, sources, frames)
    for pos, candidate in enumerate(frames):
        where = _at(index, pos, candidate)
        fragment = sources[candidate["source"]]["text"][candidate["start"] : candidate["stop"]]
        if fragment != candidate["exact"]:
            check.issues.append(_difference(where, "exact", fragment, candidate["exact"], "literal_mismatch"))
        # A quote or a topic can preclude checking the whole sequence. If
        # the reader itself asserts a change, still check the literal ordinal
        # and description together at that occurrence.
        if index not in check.literal_reviews and candidate["op"] in ("cancel", "revise"):
            fields = _literal_fields(fragment)
            if fields.get("op") in ("cancel", "revise"):
                _compare_literal(check, where, fields, candidate)
        if candidate["op"] == "hold" or candidate["voice"] == "unparsed":
            reason = "ambiguous" if candidate["op"] == "hold" else "unparsed"
            check.issues.append({**where, "field": "op", "code": reason, "state": "unproved"})
    subjects = list(dict.fromkeys(f["subject"] for f in frames if f["subject"]))
    if not subjects:
        check.issues.append(
            {**_at(index, 0, frames[0]), "field": "subject", "code": "no_subject", "state": "unproved"}
        )
    if sources[-1]["actor"] == "unknown":
        check.issues.append(
            {
                "review": index,
                "source": len(sources) - 1,
                "field": "actor",
                "code": "unknown_speaker",
                "state": "unproved",
            }
        )

    if given is not None:
        # subjects is a projection of the result. It never limits this check.
        subjects = _list(given.get("subjects"), "subjects", _MAX_FRAMES, empty=True)
        for name in subjects:
            _text(name, "subject", 128)
        supplied = _list(given.get("frames"), "frames", _MAX_FRAMES, empty=True)
        _compare_frames(check, index, sources, frames, supplied)
    check.reviews.append(
        {"sources": sources, "subjects": subjects, "frames": frames, "through_end": through_end}
    )


def check_decision_sources(payload: Mapping[str, Any]) -> SourceCheck | None:
    """Prepare review input, leaving event and timeline protocols intact."""
    raw = "text" in payload and "rows" not in payload and "edits" not in payload
    if "reviews" not in payload and not raw:
        return None
    if raw:
        if set(payload) - {"text", "through_end"}:
            raise ValueError("Use either a text-only decision or a reviews object")
        text = _text(payload["text"], "text")
        check = SourceCheck("extracted")
        _check_review(
            check,
            0,
            [{"id": "text", "actor": "speaker", "text": text}],
            None,
            payload.get("through_end", True),
        )
        return check

    if set(payload) != {"reviews"}:
        raise ValueError("Do not combine reviews with another claim input")
    check = SourceCheck("annotated")
    count = size = 0
    for i, review in enumerate(_list(payload["reviews"], "reviews", _MAX_REVIEWS)):
        review = _object(review, "review")
        sources = _list(review.get("sources"), "sources", _MAX_SOURCES)
        seen = set()
        for source in sources:
            source = _object(source, "source")
            name = _text(source.get("id"), "source id", 128)
            if name in seen:
                raise ValueError("Source ids must be distinct within a review")
            seen.add(name)
            _text(source.get("actor"), "actor", 128)
            size += len(_text(source.get("text"), "source text"))
            count += 1
            if count > _MAX_SOURCES or size > _MAX_TOTAL_TEXT:
                raise ValueError("Claim input exceeds the source count or text limit")
        _check_review(check, i, sources, review, review.get("through_end", True))
    return check
