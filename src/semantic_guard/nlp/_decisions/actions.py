"""Read decisions, changes and unresolved references in the current speaker turn."""

from __future__ import annotations

import re

from . import patterns as rx
from .phrases import declarations, intro, target
from .state import Clause, Frame, same_occurrence


def _pair_position(earlier: list[Frame], relative: int) -> int | None:
    """Translate a local former/latter reference only for an identifiable pair.

    Discourse.targets counts original votes, including retired ones. In a
    complex history, guessing 1 or 2 would silently retire an unrelated vote.
    """
    if any(f["op"] != "vote" for f in earlier):
        return None
    if len(earlier) == 2:
        return relative
    if len(earlier) > 2:
        a, b = earlier[-2:]
        if same_occurrence(a, b) and not same_occurrence(earlier[-3], a):
            return len(earlier) - 2 + relative
    return None


def purpose_and_time(clause: Clause) -> bool:
    """Remove only recognized qualifiers and keep their effect on the decision."""
    focus = clause.speaker.focus
    # Keep an expressed purpose and its time on the frame. Refrain
    # from discarding arbitrary phrases before a proposal identifier,
    # since they might name someone else or introduce a condition.
    if not focus and (context := rx.PREFACE_NOUN.fullmatch(clause.phrase)):
        if context[1]:
            clause.period = "past" if re.fullmatch(rx.PAST, context[1]) else "current"
        clause.purpose = context[2]
        if clause.purpose.startswith(("試", "仮", "見本", "練習", "暫定")) and clause.period != "past":
            clause.emit("mention", voice="outside", label=clause.purpose)
            return True
        clause.phrase = intro(context[3])
    else:
        clause.purpose = None
    if head := re.fullmatch(
        r"(?:今日|今回|きょう|本日)の(?:案|候補|採用案|選択)は[、，, ]*(.+)", clause.phrase
    ):
        clause.phrase = intro(head[1])
    if agree := rx.CONCESSION.fullmatch(clause.phrase):
        clause.phrase = intro(agree[1])
        if re.match(rx.PRESENT, agree[1]):
            clause.period = "current"
    return False


def renewal(clause: Clause) -> bool:
    history = clause.speaker.frames
    phrase = clause.phrase
    if rx.RENEW.fullmatch(phrase) and not (history and history[-1]["op"] == "quote"):
        # Repeating a proposal does not repeat an earlier rejection.
        if (
            history
            and history[-1]["op"] == "vote"
            and history[-1]["sign"] == "support"
            and not clause.speaker.awaiting_revision
            and (len(history) < 2 or not same_occurrence(history[-1], history[-2]))
        ):
            clause.emit("maintain", sign="support", immediate=True, version=clause.version)
        else:
            clause.emit("hold")
        return True
    if history and rx.MY_DECISION.fullmatch(phrase) and history[-1]["voice"] in ("quotation", "other"):
        # Only the speaker's own immediately preceding *decision*.
        mine = [f for f in history if f["op"] in ("vote", "adopt", "revise", "decide")]
        if len(mine) == 1 and (not history[-1]["subject"] or history[-1]["subject"] == mine[0]["subject"]):
            clause.emit("maintain", mine[0]["subject"], version=clause.version)
        else:
            clause.emit("hold")
        return True
    return False


def replacement(clause: Clause) -> bool:
    phrase = clause.phrase
    # A fresh choice may follow a cancellation in the same clause.
    restart = re.fullmatch(
        r"(?:"
        + rx.PROPOSAL
        + r")?("
        + rx.IDENTIFIER
        + r")の(採用|不採用)(?:を)?(?:取り消し|撤回し|取り下げ)[、, ]+(?:今(?:日|回)?は)?(不採用|採用)(?:にする|とする|と決めた)",
        phrase,
    )
    if restart:
        clause.emit(
            "cancel",
            restart[1],
            "exclude" if restart[2] == "不採用" else "support",
            version=clause.version,
            label=clause.purpose,
        )
        clause.emit(
            "decide",
            restart[1],
            "exclude" if restart[3] == "不採用" else "support",
            version=clause.version,
            label=clause.purpose,
        )
        return True
    return False


def explicit_revision(clause: Clause) -> bool:
    phrase = clause.phrase
    # The choice after を is the new stance. Never use it as a
    # description of the old vote, or silently drop a prior polarity.
    if change := rx.CHANGE_TO.fullmatch(phrase):
        link = target(change[1])
        if link and (link[0] or link[1]) and not link[2] and not change[1].startswith(("前者", "後者")):
            new_sign = {"採用": "support", "不採用": "exclude", "保留": "hold"}[change[2]]
            clause.emit(
                "revise",
                link[0],
                new_sign,
                ordinal=link[1],
                version=clause.version,
                period=clause.period,
                label=clause.purpose,
            )
        else:
            clause.unresolved()
        clause.speaker.awaiting_revision = False
        return True
    return False


def correction_marker(clause: Clause) -> bool:
    """Consume an earlier correction marker only when we reach a potential decision."""
    history = clause.speaker.frames
    marker = rx.CORRECTION.match(clause.phrase)
    if marker:
        clause.phrase = intro(clause.phrase[marker.end() :])
        if not clause.phrase:
            if clause.speaker.awaiting_revision:
                clause.emit("hold")
            clause.speaker.awaiting_revision = True
            clause.emit("marker")
            return True
    insist = rx.INSIST.fullmatch(clause.phrase) or rx.FOLLOW_ADVICE.fullmatch(clause.phrase)
    if insist:
        clause.phrase = intro(insist[1])
    clause.revise = bool(
        marker
        or clause.speaker.awaiting_revision
        or (insist and any(f["op"] == "vote" and f["subject"] in clause.subjects for f in history))
    )
    clause.speaker.awaiting_revision = False
    return False


def quotation(clause: Clause) -> bool:
    history = clause.speaker.frames
    text = clause.text
    phrase = clause.phrase
    # Quoted wording has no force. A separate, present endorsement
    # points back to that quotation without changing its attributed role.
    quoted = re.fullmatch(r"[「『“]([^「」『』“”]+)[」』”](.*)", phrase)
    if quoted and not rx.LABEL.fullmatch(quoted[1]):
        names, sign = declarations(quoted[1].rstrip("。"))
        if len(names) == 1 and not re.search(r"[?？]", quoted[1]):
            clause.emit("quote", names[0], sign, voice="quotation", version=clause.version)
            if re.fullmatch(
                r"(?:と決めたのは"
                + rx.PERSON
                + r"(?:だ|です)|と(?:私は|僕は|自分は)?決めた|が私の(?:決定|結論)だ)",
                quoted[2],
            ):
                clause.emit("adopt", names[0], sign, version=clause.version)
        else:
            clause.emit("mention", voice="quotation")
        if clause.revise:
            clause.emit("hold")
        return True
    if rx.RATIFY.fullmatch(phrase) and not (
        phrase.startswith("そう決めた") and not re.match(rx.PERSON, text)
    ):
        if history and history[-1]["op"] == "quote" and (len(history) == 1 or history[-2]["op"] != "quote"):
            q = history[-1]
            if (
                (
                    "案で" in phrase
                    or "案に" in phrase
                    or phrase.startswith(("それで", "これで", "それに", "これに"))
                )
                and q["sign"] != "support"
                or clause.version not in (0, q["version"])
            ):
                clause.emit("hold")
            else:
                clause.emit("adopt", q["subject"], q["sign"], version=q["version"])
        else:
            clause.emit("hold")
        return True
    return False


def suspension(clause: Clause) -> bool:
    phrase = clause.phrase
    if pending := rx.SET_ASIDE.fullmatch(phrase):
        if clause.period == "past" or phrase.endswith("なかった"):
            clause.emit("mention", pending[1], voice="past", version=clause.version, period="past")
        else:
            clause.emit("suspend", pending[1], version=clause.version, label=clause.purpose)
        return True
    if pending := re.fullmatch(
        r"(?:"
        + rx.PROPOSAL
        + r")?("
        + rx.IDENTIFIER
        + r")(?:案)?(?:の採否|について|の件)?(?:は|を|も)?(?:今は|一度|いったん)?(?:保留(?:だ|にする|にした|する|に戻す)?|未定(?:だ)?|未決(?:だ)?)",
        phrase,
    ):
        if clause.period == "past":
            clause.emit("mention", pending[1], voice="past", version=clause.version, period="past")
        elif clause.revise and "保留" in phrase:
            clause.emit("revise", pending[1], "hold", version=clause.version, label=clause.purpose)
        else:
            clause.emit("suspend", pending[1], version=clause.version, label=clause.purpose)
        return True
    return False


def corrected_reply(clause: Clause) -> bool:
    history = clause.speaker.frames
    phrase = clause.phrase
    if (
        clause.revise
        and history
        and history[-1]["op"] == "marker"
        and len(history) >= 2
        and re.fullmatch(r"(?:採る|採らない|採用|不採用|保留)(?:にする|とする|する|と決めた)?", phrase)
    ):
        previous = history[-2]
        if (
            previous["op"] in ("vote", "decide", "revise", "suspend")
            and previous["subject"]
            and not (len(history) > 2 and same_occurrence(history[-3], previous))
        ):
            new_sign = "exclude" if phrase.startswith(("採らない", "不採用")) else "support"
            clause.emit(
                "revise",
                previous["subject"],
                "hold" if phrase.startswith("保留") else new_sign,
                version=previous["version"],
                target_kind=previous.get("target_kind"),
                label=previous.get("label"),
            )
        else:
            clause.emit("hold")
        return True
    return False


def short_reply(clause: Clause) -> bool:
    history = clause.speaker.frames
    phrase = clause.phrase
    if history and history[-1]["op"] in ("topic", "question", "vote", "cancel"):
        prior = history[-1]
        if prior["op"] == "question" and re.fullmatch(r"(?:そうする|そう決めた|そのとおり|その通り)", phrase):
            clause.emit("decide", prior["subject"], prior["sign"], version=prior["version"])
            return True
        if prior["op"] != "question" and re.fullmatch(
            r"(?:採る|採らない|採用|不採用)(?:と決めた|に決めた|ことにした|にする|する)?", phrase
        ):
            if len(history) > 1 and same_occurrence(history[-2], prior):
                clause.emit("hold")
                return True
            chosen = "exclude" if phrase.startswith(("採らない", "不採用")) else "support"
            if prior["op"] == "vote" and prior["period"] != "past":
                if clause.revise:
                    clause.emit("revise", prior["subject"], chosen, version=prior["version"])
                else:
                    clause.emit("hold", prior["subject"])
            else:
                clause.emit("decide", prior["subject"], chosen, version=prior["version"])
            return True
    return False


def confirmed_condition(clause: Clause) -> bool:
    history = clause.speaker.frames
    phrase = clause.phrase
    if history and history[-1]["op"] == "condition":
        prior = history[-1]
        raw_condition = prior["exact"].strip()
        cause = (
            raw_condition.split("なら", 1)[0]
            if "なら" in raw_condition
            else raw_condition.split("たら", 1)[0] + "た"
        )
        confirmed = re.match(re.escape(cause) + r"(?:と(?:判明した|分かった|わかった))?ので", phrase)
        if not confirmed and "なら" in raw_condition:
            # A repeated predicate can omit its topic, but a *new*
            # explicit topic can never take its place.
            match = re.fullmatch(r"(.{4,24}?)(?:と判明した|と分かった|とわかった)ので(.+)", phrase)
            if (
                match
                and cause.endswith(match[1])
                and re.fullmatch(r"[^「」『』、。]{1,16}(?:に|が|は|で)", cause[: -len(match[1])])
            ):
                confirmed = re.match(
                    re.escape(match[1]) + r"(?:と判明した|と分かった|とわかった)ので", phrase
                )
        if confirmed:
            ending = intro(phrase[confirmed.end() :].lstrip("、, "))
            choice = re.fullmatch(
                r"(採用|不採用)(?:を|に|と)(?:決める|決めた|決定する|決定した|した|する)", ending
            )
            if choice:
                clause.emit(
                    "decide",
                    prior["subject"],
                    "support" if choice[1] == "採用" else "exclude",
                    version=prior["version"],
                )
                return True
    return False


def paired_decision(clause: Clause) -> bool:
    phrase = clause.phrase
    paired = re.fullmatch(
        r"(?:"
        + rx.PROPOSAL
        + r")?("
        + rx.IDENTIFIER
        + r")と(?:"
        + rx.PROPOSAL
        + r")?("
        + rx.IDENTIFIER
        + r")(?:の件|の扱い)?(?:は|については|について)?[、, ]*前者(?:を|は)(採用|不採用)(?:にし|し|とし)?[、, ]+後者(?:を|は)(採用|不採用)(?:にする|とする|だ)?",
        phrase,
    )
    if paired and paired[1] != paired[2]:
        for n in [1, 2]:
            clause.emit(
                "vote",
                paired[n],
                "exclude" if paired[n + 2] == "不採用" else "support",
                version=clause.version,
            )
        return True
    return False


def direct_decision(clause: Clause) -> bool:
    history = clause.speaker.frames
    phrase = clause.phrase
    names, sign = declarations(phrase)
    if names:
        if (
            sign == "exclude"
            and phrase.endswith(("外す", "外した", "やめる", "やめた"))
            and len(names) == 1
            and any(
                f["op"] in ("vote", "adopt", "decide") and f["subject"] == names[0] and f["sign"] == "support"
                for f in history
            )
        ):
            clause.revise = True
        if (
            clause.revise
            and history
            and history[-1]["op"] == "marker"
            and (target_id := history[-1]["subject"])
            and names != [target_id]
        ):
            clause.emit("hold", target_id)
            clause.emit("hold")
            return True
        for name in names:
            clause.emit(
                "revise" if clause.revise else "vote",
                name,
                sign,
                period=clause.period,
                version=clause.version,
                label=clause.purpose,
            )
        return True
    if clause.revise:
        clause.unresolved()
        return True
    return False


def reference(clause: Clause) -> bool:
    history = clause.speaker.frames
    phrase = clause.phrase
    for pattern, op in [(rx.CANCEL, "cancel"), (rx.KEEP, "maintain")]:
        match = pattern.search(phrase)
        if not match:
            continue
        prefix = phrase[: match.start()]
        if op == "maintain":
            prefix = re.sub(r"(?:今|今回|今日)も$", "", prefix)
        link = target(prefix)
        if link is None:
            break
        sub, n, sign = link
        if prefix.startswith(("前者", "後者")):
            # A non-adjacent turn may contain other votes by this speaker.
            position = _pair_position(history, n) if history and history[0]["source"] == 0 else None
            if position is None:
                clause.emit("hold")
                return True
            n = position
        immediate = not sub and bool(re.match(r"^(?:直前|たった今|一つ前)の", phrase))
        if immediate and len(history) > 1 and same_occurrence(history[-2], history[-1]):
            clause.emit("hold")
        else:
            clause.emit(
                op,
                sub,
                sign,
                ordinal=n,
                version=clause.version,
                period=clause.period,
                immediate=immediate,
                label=clause.purpose,
            )
        return True

    return False


def fallback(clause: Clause) -> None:
    history = clause.speaker.frames
    text = clause.text
    phrase = clause.phrase
    if history and history[-1]["op"] == "cancel" and rx.REFRAIN.fullmatch(phrase):
        # “Withdraw it. No, I won't.” does not identify a new decision.
        # Retain the earlier action and hold its interpretation for review.
        clause.emit("hold", history[-1]["subject"])
        return
    if (
        rx.PARTIAL.search(phrase)
        and rx.HOLD.search(phrase)
        or rx.REFRAIN.search(phrase)
        or re.search("に変更はない$", phrase)
        or re.fullmatch(r"[^、。]{0,8}案の(?:扱い|採否|方針)を決めた", phrase)
    ) or re.fullmatch(r"そう決めたのは" + rx.PERSON + r"(?:だ|です)", phrase):
        clause.emit("aside")
    elif (
        rx.RISK.search(text)
        or rx.HOLD.search(text)
        or re.search(
            r"ナシ|無し|なしで|なかったこと|前の(?:ほう|方)|後の(?:ほう|方)|前者|後者|取りやめ|取り止め|やっぱ|パスで",
            text,
        )
    ):
        clause.unresolved()
    else:
        clause.emit("mention", voice="unparsed")
