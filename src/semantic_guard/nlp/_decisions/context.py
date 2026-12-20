"""Interpret speaker, scope and qualifications before looking for a decision."""

from __future__ import annotations

import re

from . import patterns as rx
from .phrases import declarations, intro, number
from .state import Clause, Focus, same_occurrence


def past_or_definition(clause: Clause) -> bool:
    history = clause.speaker.frames
    text = clause.text
    if (
        not clause.subjects
        and re.fullmatch(
            r"(?:(?:先|今|以前|さっき|先ほど|直前|最初|[一二三四五六七八九十0-9０-９]+(?:つ目|番目))の|この|その)?"
            r"(?:説明|定義|語義|読み方|解釈|意味)(?:だけ|のみ)?(?:は|を)?"
            r"(?:撤回|取り消|訂正|取り下げ|変更|修正).{0,10}",
            text,
        )
        and any(re.search(r"開いて(?:い)?る|語義|意味|定義", f["exact"]) for f in history)
    ):
        clause.emit("mention", voice="definition")
        return True
    if rx.PAST_UNDECIDED.fullmatch(text):
        clause.emit("mention", voice="past", period="past")
        return True
    if past_words := rx.EARLIER_WORDS.fullmatch(text):
        refs, said = declarations(intro(past_words[1]))
        if len(refs) == 1 and not rx.NOT_SPEECH.search(past_words[1]):
            clause.emit("vote", refs[0], said, version=clause.version, period="past")
        else:
            clause.unresolved()
        return True
    return False


def change_of_target(clause: Clause) -> bool:
    history = clause.speaker.frames
    focus = clause.speaker.focus
    text = clause.text
    phrase = clause.phrase
    if history and (shift := rx.SWITCH_TARGET.fullmatch(phrase)):
        # Keep the old exclusion and the changed member distinct.
        clause.emit("retarget", shift[1], "exclude", version=clause.version)
        return True
    if (
        focus
        and not focus.subject
        and (rel := rx.OTHER_EDITION.fullmatch(phrase))
        and not rx.VOICE.match(text)
        and not rx.NOT_SPEECH.search(text)
    ):
        refs, sign = declarations("itemは" + rel[4])
        if refs == ["item"] and rel[1] != focus.purpose and rel[3] == focus.purpose:
            clause.emit("scoped", rel[2], sign, version=clause.version, label=focus.purpose)
        else:
            clause.emit("hold", rel[2])
        return True
    return False


def _reattribute(clause: Clause) -> None:
    """A later clarification can reassign only a single preceding decision."""
    history = clause.speaker.frames
    if (
        history
        and history[-1]["op"] in ("vote", "suspend")
        and (len(history) < 2 or not same_occurrence(history[-1], history[-2]))
    ):
        clause.emit("reattribute", history[-1]["subject"])
    else:
        clause.emit("hold")


def reported_speech(clause: Clause) -> bool:
    history = clause.speaker.frames
    text = clause.text
    if rx.INTRODUCES.search(text):
        clause.emit("preface", voice="reported")
        return True
    if history and history[-1]["op"] == "preface":
        clause.emit("report", voice="other")
        return True
    if rx.SELF_CONFIRMATION.fullmatch(text) and history and history[-1]["op"] in ("vote", "suspend"):
        clause.emit("aside")
        return True
    if re.match(
        r"^(?:今のは|これ[はが]|それ[はが]|さっきのは|前のは|直前の(?:文|発言)は|以上は)(?:[^。？]{0,24}の(?:話|読み上げ|引用|伝言|例)|質問|仮の話|思考実験|冗談|伝聞|例示|誰かの|仮説)",
        text,
    ):
        _reattribute(clause)
        return True
    return False


def named_choices(clause: Clause) -> bool:
    history = clause.speaker.frames
    focus = clause.speaker.focus
    phrase = clause.phrase
    # A pair of explicitly introduced names. Resolve neither by a
    # substring of an identifier nor by positional guessing.
    if (
        not focus
        and not clause.speaker.awaiting_revision
        and not clause.version
        and (named := rx.MAPPING.fullmatch(phrase))
    ):
        for j in (1, 3):
            clause.emit("name", named[j + 1], label=named[j])
        return True
    aliases = [f["label"] for f in history if f["op"] == "name"]
    if aliases and not clause.speaker.awaiting_revision:
        value = next((name for name in aliases if phrase.startswith(name)), None)
        if value is not None:
            rest = phrase[len(value) :]
            found, sign = declarations("item案" + rest)
            if found == ["item"]:
                clause.emit("choose", sign=sign, version=clause.version, label=value)
            else:
                clause.emit("hold")
            return True
        if other := rx.ALTERNATIVE.fullmatch(phrase):
            names, sign = declarations("item案" + other[1])
            if names == ["item"] and history[-1]["op"] == "choose":
                clause.emit("other", sign=sign, version=clause.version, label=history[-1]["label"])
            else:
                clause.emit("hold")
            return True
    return False


def afterthought(clause: Clause) -> bool:
    history = clause.speaker.frames
    text = clause.text
    phrase = clause.phrase
    if rx.CHANGE_MIND.fullmatch(text) and history:
        if clause.speaker.awaiting_revision or history[-1]["op"] not in (
            "vote",
            "decide",
            "revise",
            "adopt",
            "suspend",
        ):
            clause.emit("hold")
        else:
            clause.speaker.awaiting_revision = True
            clause.emit("marker", history[-1]["subject"], version=history[-1]["version"])
        return True
    if history and rx.LIMITATION.search(text) and not rx.VOICE.match(phrase):
        # An afterthought may qualify a preceding apparently direct choice.
        # Never turn the conditional into a firm decision.
        if len(clause.subjects) == 1:
            clause.emit("hold", clause.subjects[0])
        else:
            clause.emit("hold")
        return True
    if rx.RETRO.search(text) and not re.search(
        r"^(?:これ|それ)が" + rx.PERSON + r"の(?:結論|判断|決定)(?:だ|です)$", text
    ):
        _reattribute(clause)
        return True
    return False


def recalled_words(clause: Clause) -> bool:
    text = clause.text
    # A speaker can identify their own decision after a quotation. A
    # quoted first-person pronoun is not such an identification.
    if own := rx.OWN_WORDS.fullmatch(text):
        words = own["words"].rstrip("。！!")
        choice, direction = declarations(intro(words))
        when = own["when"]
        here = (
            (when and re.fullmatch(rx.PRESENT, when))
            or re.match(rx.PRESENT, words)
            or (not when and re.search(r"(?:って|と)(?:決めた|決定した)のは", text))
        )
        if (
            len(choice) == 1
            and not rx.NOT_SPEECH.search(words)
            and not rx.DISCLAIM.search(words)
            and not re.match(rx.PAST, words)
            and here
            and not (when and re.fullmatch(rx.PAST, when))
        ):
            clause.emit("quote", choice[0], direction, voice="quotation", version=clause.version)
            clause.emit("adopt", choice[0], direction, version=clause.version)
        else:
            clause.emit("mention", voice="quotation")
        return True
    # "I said ... but I take that back" records both speech acts.
    if cancelled := rx.RETOLD.fullmatch(text):
        refs, said = declarations(intro(cancelled[1]))
        if len(refs) == 1 and not rx.NOT_SPEECH.search(cancelled[1]):
            clause.emit("vote", refs[0], said, version=clause.version, period="past")
            clause.emit("cancel", refs[0], said, version=clause.version, immediate=True, period="current")
        else:
            clause.unresolved()
        return True
    if not clause.subjects and re.fullmatch(
        r"[^「」『』。、，,]{1,12}(?:の案|の候補|の件)(?:は|を)?[、，, ]*(?:決めた|決めました)[よね]?", text
    ):
        clause.emit("aside")
        return True
    return False


def scope(clause: Clause) -> bool:
    focus = clause.speaker.focus
    text = clause.text
    phrase = clause.phrase
    if focus and not focus.subject and not rx.NOT_SPEECH.search(text) and len(clause.subjects) == 1:
        # A declared purpose or edition is part of the premise. A
        # use outside it is not the proposition being checked.
        specific = re.fullmatch(r"([^、。]{1,16}?)(?:に|には|では)(.+)", phrase)
        if specific and specific[1] == focus.purpose and not rx.VOICE.match(text):
            refs, sign = declarations(specific[2])
            if refs == clause.subjects:
                clause.emit("scoped", refs[0], sign, version=clause.version, label=focus.purpose)
                return True
    heading = rx.FOCUS.fullmatch(text.rstrip("よね"))
    if heading:
        focus = Focus(heading[1] or "", number(heading[2]) if heading[2] else 0, heading[3])
        clause.speaker.focus = focus
        clause.emit("topic", focus.subject, version=focus.version)
        return True
    if title := rx.SCOPE_TITLE.fullmatch(text):
        clause.speaker.focus = Focus("", 0, title[1])
        clause.emit("topic")
        return True
    if focus and not focus.subject and not rx.NOT_SPEECH.search(text) and not rx.VOICE.match(text):
        contrast = rx.PURPOSE_CHOICE.fullmatch(text)
        if contrast and contrast[1] != focus.purpose and contrast[3] == focus.purpose:
            names, sign = declarations("itemを" + contrast[4])
            if names == ["item"]:
                clause.emit("scoped", contrast[2], sign)
                return True
        past_scope = re.fullmatch(
            r"(?:" + rx.PROPOSAL + r")?(" + rx.IDENTIFIER + r")の(旧版|前版|原版)(?:は|を)(.+)", text
        )
        if past_scope and focus.purpose in {"新版", "最新版", "改訂版"}:
            names, sign = declarations("itemは" + past_scope[3])
            if names == ["item"]:
                clause.speaker.focus = Focus(past_scope[1], 0, focus.purpose)
                clause.emit("mention", past_scope[1], voice="outside")
                return True
    if focus and focus.subject and phrase.startswith(focus.purpose) and not rx.NOT_SPEECH.search(text):
        scoped_value = phrase[len(focus.purpose) :]
        refs, sign = declarations("item" + scoped_value)
        if refs == ["item"]:
            clause.emit("scoped", focus.subject, sign, version=focus.version)
            return True
    if focus and (location := rx.LOCATION.fullmatch(text)) and not rx.NOT_SPEECH.search(text):
        if location[1] == focus.purpose:
            refs, sign = declarations("subject" + location[2])
            if (
                refs == ["subject"]
                and focus.subject
                and (not clause.version or clause.version == focus.version)
            ):
                clause.emit("scoped", focus.subject, sign, version=focus.version)
            else:
                clause.emit("hold", focus.subject)
        else:
            clause.emit("mention", voice="outside", version=clause.version)
        return True
    return False


def topic_or_question(clause: Clause) -> bool:
    phrase = clause.phrase
    if rx.FUTURE.search(phrase):
        clause.emit("mention", voice="future")
        return True
    topic = re.fullmatch(
        r"(?:"
        + rx.PROPOSAL
        + r")?("
        + rx.IDENTIFIER
        + r")の(?:件|採否|扱い)(?:について|だけど|だが)?[、, ]*(?:ずっと|少し|いろいろ)?(?:迷ってた|迷っていた|考えていた|検討した|悩んだ)?",
        phrase,
    )
    if topic:
        clause.emit("topic", topic[1], version=clause.version)
        return True
    question = re.fullmatch(
        r"(?:"
        + rx.PROPOSAL
        + r")?("
        + rx.IDENTIFIER
        + r")(?:を|は)(採用する|採る|採らない|不採用にする)(?:かって|の|か)?[?？]",
        phrase,
    )
    if question:
        clause.emit(
            "question",
            question[1],
            "support" if question[2] in ("採用する", "採る") else "exclude",
            voice="question",
            version=clause.version,
        )
        return True
    return False


def attribution(clause: Clause) -> bool:
    text = clause.text
    phrase = clause.phrase
    attributed = rx.ATTRIBUTED.fullmatch(phrase)
    if attributed and not re.search(r"(?:もし|仮に|なら|例えば|例文|下書き|仮定)", phrase):
        content = attributed[1]
        # Volitional invitations are eligible only as reported proposals.
        names, sign = declarations(re.sub(r"で(?:いこう|行こう)$", "でいく", intro(content)))
        if len(names) == 1:
            clause.emit("quote", names[0], sign, voice="quotation", version=clause.version)
            return True
    foreign = rx.VOICE.match(phrase) and not rx.INSIST.fullmatch(phrase)
    if clause.speaker.awaiting_revision and (foreign or rx.NOT_SPEECH.search(text)):
        clause.emit("hold")
        clause.speaker.awaiting_revision = False
    if foreign:
        clause.emit("report", voice="other")
        return True
    return False


def conditional(clause: Clause) -> bool:
    history = clause.speaker.frames
    text = clause.text
    # A literal "even if" / "irrespective of" is distinct from a
    # condition precedent. Only a stated decision follows the qualifier.
    independent = re.fullmatch(
        r"[^「『、，,。？!]{1,24}?(?:なくても|にかかわらず|に関係なく)[、, ]*(.+(?:と決めた|と決定した|ことにした))",
        clause.phrase,
    )
    if independent and not rx.LABEL.search(clause.phrase[: independent.start(1)]):
        clause.phrase = intro(independent[1])
    if re.search(r"(?:たら|れば|なら)[、, ]*", text) and not re.search(r"[?？]", text):
        cond = re.fullmatch(r"(.{2,32}?た)ら[、, ]*(.+)", text)
        names, sign = declarations(cond[2]) if cond else ([], "")
        if cond and len(names) == 1 and not rx.NOT_SPEECH.search(cond[2]):
            clause.emit("condition", names[0], sign, voice="conditional", version=clause.version)
        elif (cond := re.fullmatch(r"(.{2,32}?)なら[、, ]*(.+)", text)) and len(
            (decl := declarations(cond[2]))[0]
        ) == 1:
            clause.emit("condition", decl[0][0], decl[1], voice="conditional", version=clause.version)
        else:
            clause.emit("mention", voice="conditional")
        return True
    if rx.NOT_SPEECH.search(text) or clause.invalid_version:
        if rx.DISCLAIM.search(text) and history:
            clause.unresolved()
        else:
            clause.emit("mention", voice="conditional")
        return True
    return False
