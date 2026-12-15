"""Choose a production checkpoint. Text cues are hints, not a semantic parser."""

from __future__ import annotations

import re

from .wording import decoration, quantity_form, same_reading

PHASES = {"draft", "decide", "change", "reuse", "handoff"}
TRIGGERS = {"requirement", "choice", "scope", "premise", "source", "consumer", "conflict", "uncertain"}
# Width-fold only ASCII letters and numbers. Never erase decimal signs, negatives, units,
# negation, Markdown link destinations, or English word boundaries.
_WIDTH = str.maketrans(
    {i: i - 0xFEE0 for i in (*range(0xFF10, 0xFF1A), *range(0xFF21, 0xFF3B), *range(0xFF41, 0xFF5B))}
)
_CJK = r"[\u3000-\u30ff\u3400-\u9fff]"
_CUES = {
    "uncertain": r"未確認|未了|仮に|まだ.{0,16}ていない|聞けていない|未解決|分からない|未定|不明|不一致|食い違|矛盾|未測定|要確認|未決|不確か|未検証|仮定|かもしれ|未入力|[Tt][Bb][Dd]\b",
    "source": r"原典|原本|原票|典拠|根拠|再掲|参照|引用|由来|転記|複製|転載|集計|算出|同じ資料|出典|正本|\]\([^)]+\)",
    "scope": r"全(?:席|件|部|問|数|校|域|社|巻|文|品|ページ)|専用|予約済|指定席|母数|分母|半数|半分|割合|比率|過半数|のうち|うちの|限定|対象|担当|宛先|責任|期間|締切|期限|受付|有効|条件|次第|限り|場合|以外|を除|ただし|のみ|に限|全て|すべて|全員|各自|それぞれ|まで|未満|以上|以下|以内|超え|だけ|除く|除外",
    "requirement": r"有償|無償|有料|無料|中止|停止|不許可|取消|要件|仕様|必須|必要|義務|任意|禁止|許可|限定|必ず|不可|しない|できない|してはなら|すること|とする|なければ|ない限り|最低|最大|最小|毎に|ごとに|につき|shall\b|must\b|required\b|optional\b",
    "quantity": r"(?:[+\-−]?\d+(?:[.,:]\d+)*|[〇零一二三四五六七八九十百千万億]+)\s*(?:%|％|円|人|組|冊|個|件|台|枚|本|頁|日|月|年|時|分|秒|回|名|度|歳|倍|ページ|部|通|時間|割|版|点|ミリ|センチ|キロ|cm|mm|kg|m\b|ms\b|[月/.-]\d)|\d+:\d+",
    "choice": r"選べ|選択|いずれ|どちら|片方|両方|双方|かつ|または|又は|もしくは|若しくは|および|及び|少なくとも|どれか",
    "decision": r"決定|採用|廃止|確定|撤回|変更|訂正|修正前|承認|用い|移行|改訂|判断|差し替|[Vv]er\.\s*\d",
    "consumer": r"配布|引[き継]*継|掲載|納品|転用|転送|共有先|依存|再利用|出力先|提出先|配信|公開",
}
_SIGNALS = {key: re.compile(pattern, re.IGNORECASE) for key, pattern in _CUES.items()}


def normalize(s: str) -> str:
    s = s.translate(_WIDTH).replace("℃", "°C").replace("\u3000", " ").replace("\r\n", "\n")
    s = re.sub(r"(?m)^[ \t]{0,3}#{1,6}[ \t]+", "", s)
    s = re.sub(r"\*\*([^\n*]+)\*\*", r"\1", s)
    s = re.sub(r"[ \t]+", " ", s.strip())
    s = re.sub(r"(?<=" + _CJK + r")\s+(?=" + _CJK + r")", "", s)
    s = re.sub(r"\s*([。、：※])\s*", r"\1", s).rstrip("。")
    # Limit equivalents to lexical and politeness differences, not statements of obligation.
    s = s.replace("下さい", "ください").replace("御確認", "ご確認")
    s = re.sub(r"(?:ご|お)([一-鿿]{1,6})ください", r"\1してください", s)
    return quantity_form(s)


def cues(s: str) -> list[str]:
    return [key for key, pattern in _SIGNALS.items() if pattern.search(s)]


AXES = ("claim", "scope", "basis", "use", "force", "open")


def _unbound_note(s: str) -> bool:
    # Recognise undecided alternatives but do not erase an earlier decision in the same note.
    v = re.sub(r"(?:採用|決定|確定)(?:は|が|を)?(?:白紙|未定|未決|保留|していない)", "未決", s)
    return bool(
        re.search("候補|試案|未決|比較中|構想|試し書き", v)
        and not re.search("採用|撤回|確定|決定|義務|必須|決まった", v)
    )


def _closed_transfer(a: dict, b: dict, after: str) -> bool:
    """Only a reported completed collation and its transport, with no new content supplied.

    A report of a completed check is not itself a verified result. No outstanding issue is closed.
    """
    if any(a.get(k) for k in ("claim", "scope", "force", "use")):
        return False
    if any(b.get(k) for k in ("scope", "force", "open")) or not b.get("claim"):
        return False
    facts = b["claim"]
    text = " ".join([after, *facts, *b.get("basis", []), *b.get("use", [])])
    if not re.search(
        r"(全頁|全員分|全件|全ページ|全て|すべて).{0,16}照合(?:済|を終え|完了|した)", after
    ) or not all(
        re.search(r"(照合|確認|記入|修正|校正|訂正)(?:済み?|を終えた|完了|した)$", x) for x in facts
    ):
        return False
    if any(not re.search(r"渡す|送付|保管|受渡|引渡", x) for x in b.get("use", [])):
        return False
    # No exemption for actual new values, negations, contingencies, reuse or uncertain evidence.
    return not (
        {"quantity", "uncertain", "requirement"}.intersection(cues(normalize(text)))
        or re.search(
            r"[0-9０-９「『?？]|転用|流用|再利用|別件|差し替え|追加|例外|ただし|一部|次第|未回答|返事待ち|"
            r"矛盾|保留中|していな|ではな|はず|かも|らしい|という話|予定|見込み|除[くきい]|以外|だけ|のみ",
            text,
        )
    )


def qualifier_changed(a: str, b: str) -> bool:
    """An isolated change in reported certainty can be absent from both readings."""
    if a == b or abs(len(a) - len(b)) > 16:
        return False
    marker = r"(?:かもしれ(?:ない|ません)|と(?:見|み)られている|と(?:見|み)られる|とされ(?:てい)?る|と伝えられる|そうだ)"
    # Check the same sentence, including its subject and any surrounding quotation.
    # No general replacement: e.g. '行きそうだ' vs '行き' is not the intended pattern.
    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    pattern = re.compile(marker + r"(?=。|」|』|$)")
    for first, second in ((a, b), (b, a)):
        for hit in pattern.finditer(first, max(0, at - 16)):
            if hit.start() > at:
                break
            prefix, rest = first[: hit.start()], first[hit.end() :]
            if not prefix or (hit[0] == "そうだ" and not prefix.endswith(("だ", "た", "る", "い"))):
                continue
            if second in {prefix + ending + rest for ending in ("", "だ", "である")}:
                return True
    return False


def basis_axes(reading: dict, phase: str, changed: list, before: str, after: str) -> list[str]:
    """Point to the part of a reading whose source the caller has not mapped.

    Keep these as cues for review. A named basis in prose is not itself an independent check.
    No excerpt from the reading belongs in the durable record.
    """
    old, new = reading["before"], reading["after"]
    if "purpose" in reading:
        return ["reading.purpose"] if reading["purpose"] == "fact" else []
    if new.get("basis") and (new.get("claim") or new.get("scope") or new.get("use")):
        return ["reading.basis"]
    if not new.get("claim"):
        return []
    if "force" in changed and re.search(
        r"断定|断言|事実とし|確証|確定した事実", " ".join(new.get("force", ()))
    ):
        return ["reading.force"]
    if qualifier_changed(before, after) and ("force" not in changed or old.get("claim") == new["claim"]):
        return ["before", "after"]
    if "scope" in changed:
        scope = " ".join([before, after, *new["claim"], *old.get("scope", []), *new.get("scope", [])])
        if re.search(r"分母|分子|母集団|母数|割合|比率|過半数|半数|集計|平均|中央値|[%％]", scope):
            return ["reading.scope"]
    # Reporting a different past event in the same use, e.g. a withdrawal vs a request.
    if (
        phase == "change"
        and "claim" in changed
        and old.get("claim")
        and set(old.get("use", [])) & set(new.get("use", []))
        and any(
            re.search(r"(?:た|ている)[。）」]?$", claim) for claim in set(new["claim"]) - set(old["claim"])
        )
    ):
        return ["reading.claim"]
    return []


def unchanged_quantity(before: str, after: str) -> bool:
    pattern = _SIGNALS["quantity"]
    old = [m[0] for m in pattern.finditer(before)]
    return bool(old) and old == [m[0] for m in pattern.finditer(after)]


def evidence_cues(data: dict, trigger: dict) -> tuple[set, list]:
    """Only filter automatic wording cues. An explicit concern or an open question still applies."""
    original = data.get("after", "")
    literal = set(cues(original))
    reading = data.get("reading")
    if not reading:
        return literal, []
    old, new = reading["before"], reading["after"]
    before, after = normalize(data.get("before", "")), normalize(original)
    changed = trigger["changed_axes"]
    basis = basis_axes(reading, data["phase"], changed, before, after)
    if reading.get("purpose") in ("definition", "proposal"):
        # A stipulated number, e.g. a hypothetical classroom problem, need not be measured.
        literal.discard("quantity")
        if "uncertain" not in cues(original.replace("仮定", "")):
            literal.discard("uncertain")
    else:
        # A repeated count by itself is not a new measurement.
        if data["phase"] == "change" and "scope" not in changed and unchanged_quantity(before, after):
            literal.discard("quantity")
        if "basis" in changed and (new.get("basis") or set(old.get("claim", [])) & set(new.get("claim", []))):
            literal.add("source")
    return literal, basis


def assess_reading(reading: dict, phase: str, before: str, after: str) -> dict:
    """Compare decision-relevant statements, not a yes/no instruction from the writer."""
    a, b = reading["before"], reading["after"]
    changed = [k for k in AXES if set(a.get(k, [])) != set(b.get(k, []))]
    reasons = ["changed_" + k for k in changed]
    pending = bool(b.get("open"))
    skip = "same_reading"
    # An initial, nonbinding list of options alone is not a decision. A change from a commitment is.
    if (
        phase == "draft"
        and not any(a.values())
        and changed == ["force"]
        and all(_unbound_note(v) for v in b["force"])
    ):
        reasons.clear()
        skip = "nonbinding_draft"
    if phase == "handoff" and _closed_transfer(a, b, after):
        reasons.clear()
        skip = "reported_completed_transfer"
    if phase == "handoff" and not pending and "uncertain" in cues(normalize(after)) and not reasons:
        reasons.append("unresolved_wording")
    if phase in ("handoff", "reuse", "decide") and pending:
        reasons.append("unresolved_at_use")
    if phase == "reuse" and normalize(before) == normalize(after) and (b.get("claim") or b.get("basis")):
        reasons.append("reused_content")
    # A repeated reading can hide a change in a literal. Require the same surrounding words.
    # Raw numbers from unrelated descriptions of the work are not a valid comparison.
    if before and after:
        a_text, b_text = normalize(before), normalize(after)
        if "force" not in changed and qualifier_changed(a_text, b_text):
            reasons.append("reading_gap")
        tokens = r"(?:[+\-−]?\d+(?:[.,:]\d+)*)|(?:以上|以下|未満|超過|必須|任意|禁止|許可|全員|一部|全席|かつ|または|及び|除外|限定|のみ|以下|可|不可)"
        if (
            a_text != b_text
            and re.sub(tokens, "#", a_text) == re.sub(tokens, "#", b_text)
            and re.findall(tokens, a_text) != re.findall(tokens, b_text)
        ):
            old_marks = re.findall(tokens, a_text)
            new_marks = re.findall(tokens, b_text)
            kept = [v for k in ("claim", "scope", "force") for v in b.get(k, []) if v in a.get(k, [])]
            stale = any(
                m in re.findall(tokens, normalize(v)) for v in kept for m in set(old_marks) - set(new_marks)
            )
            if stale or not {"claim", "scope", "force", "use", "open"}.intersection(changed):
                reasons.append("reading_gap")
    return {
        "run": bool(reasons),
        "reasons": reasons or [skip],
        "read_by": reading["by"],
        **({"reading_purpose": reading["purpose"]} if "purpose" in reading else {}),
        "changed_axes": changed,
        "unresolved": pending,
    }


def route(
    context: str,
    phase: str,
    before: str,
    after: str,
    *,
    signals: tuple[str, ...] = (),
    structured: bool = False,
    reading: dict | None = None,
) -> dict:
    """Deliberately independent of prose size and of the mere presence of a document name."""
    if context == "conversation":
        return {"run": False, "reasons": ["conversation"]}
    a, b = normalize(before), normalize(after)
    if reading is not None:
        decision = assess_reading(reading, phase, before, after)
        if signals or structured:
            decision["run"] = True
            decision["reasons"] = [
                r
                for r in decision["reasons"]
                if r not in ("same_reading", "nonbinding_draft", "reported_completed_transfer")
            ]
            decision["reasons"].extend(sorted(set(signals) | ({"evidence"} if structured else set())))
        return decision
    if signals or structured:
        return {"run": True, "reasons": sorted(set(signals) | ({"evidence"} if structured else set()))}
    if phase == "handoff" and "uncertain" in cues(b):
        return {"run": True, "reasons": ["handoff", "uncertain"]}
    if phase == "draft" and a.replace("は、", "は") == b.replace("は、", "は"):
        return {"run": False, "reasons": ["draft_punctuation"]}
    if decoration(a or b) and decoration(b or a):
        return {"run": False, "reasons": ["ornament"]}
    if phase == "reuse" and a != b and same_reading(a, b) and re.search(r"使わない|使用しない|掲載しない", b):
        return {"run": False, "reasons": ["unchanged_exclusion"]}
    if phase == "reuse" or (phase == "decide" and (a == b or not same_reading(a, b))):
        return {"run": True, "reasons": [phase]}
    if same_reading(a, b):
        return {"run": False, "reasons": ["no_material_delta"]}
    features = cues(a + "\n" + b)
    if (
        phase == "draft"
        and not set(features).intersection({"uncertain", "decision", "requirement", "source"})
        and re.search(r"試してみたい|したいな|手もある|はどうか|はどうだろう|の案もある", b)
        and not re.search("母数|割合|半数|過半数|分母", a + b)
    ):
        return {"run": False, "reasons": ["open_idea"]}
    if (
        phase == "draft"
        and features == ["quantity"]
        and re.search(r"(?:日別|別々|各回|別日|個別)に(?:控え|書き留め|記録し|メモ)", b)
    ):
        return {"run": False, "reasons": ["separate_notes"]}
    if phase == "handoff":
        return {"run": True, "reasons": ["handoff", *features]}
    if phase == "change" and a:
        # Changes of bare labels, names, symbols and quantities also matter.
        if re.findall(r"\d+(?:[.,:]\d+)*", a) != re.findall(r"\d+(?:[.,:]\d+)*", b):
            features.append("number_changed")
        if re.search(r"[とやかがをにへでのは]|(?:!=|<=|>=|[<=>≧≦≠])", a + b):
            features.append("changed_relation")
        if not b:
            features.append("removed")
    return {"run": bool(features), "reasons": features or ["no_cue"]}


def cue_for_body(text: str) -> dict:
    """Small, data-free hint in ordinary artifact audits. Never echo the text or open a file."""
    reasons = cues(normalize(text))
    if not reasons:
        return {}
    return {
        "production_checkpoint": {
            "state": "inspect_context",
            "signals": reasons,
            "next_tool": "audit_production_tool",
            "evidence_checked": False,
            "human_decision": "pending",
        }
    }


def _prose_path(header: str) -> bool:
    # Both quoted Git paths (including octal escapes) and tab-separated timestamps
    # leave the suffix intact. Do not decode or try to open the pathname.
    name = header.partition("\t")[0].strip().removesuffix('"')
    return name.lower().endswith((".md", ".markdown", ".txt", ".rst", ".adoc"))


def cue_for_diff(diff: str, kind: str) -> dict:
    """Compare removed/added lines in prose hunks only. Ignore context lines and diff metadata."""
    active = kind == "document"
    old, new, reasons = [], [], set()

    def compare():
        if old or new:
            value = route("production", "change", "\n".join(old), "\n".join(new))
            if value["run"]:
                reasons.update(value["reasons"])
            old.clear()
            new.clear()

    lines = diff.splitlines()
    remaining = 0
    for i, line in enumerate(lines):
        if line.startswith("diff --git "):
            compare()
            remaining = 0
            active = kind == "document" or _prose_path(line)
        elif line.startswith("@@ "):
            compare()
            # A removed line starting with "-- " resembles a header. Track both
            # hunk lengths so it is still treated as content inside a real hunk.
            hunk = re.match(r"@@ -[0-9]+(?:,([0-9]{1,9}))? \+[0-9]+(?:,([0-9]{1,9}))? @@", line)
            remaining = sum(int(count or 1) for count in hunk.groups()) if hunk else 0
        elif not remaining and line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            compare()
            active = kind == "document" or _prose_path(line[4:]) or _prose_path(lines[i + 1][4:])
        elif not remaining and line.startswith("+++ "):
            if not i or not lines[i - 1].startswith("--- "):
                compare()
                active = kind == "document" or _prose_path(line[4:])
        elif line.startswith(("-","+", " ")):
            remaining = max(0, remaining - (2 if line.startswith(" ") else 1))
            if active and line.startswith("-"):
                old.append(line[1:])
            elif active and line.startswith("+"):
                new.append(line[1:])
    compare()
    if not reasons:
        return {}
    return {
        "production_checkpoint": {
            "state": "inspect_context",
            "signals": sorted(reasons),
            "next_tool": "audit_production_tool",
            "evidence_checked": False,
            "human_decision": "pending",
        }
    }
