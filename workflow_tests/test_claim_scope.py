"""Tests for the opt-in claim scope tool. All conversations are artificial."""

from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from semantic_guard_workflow.claim_scope import audit_claim_scope as audit
from semantic_guard_workflow.claim_scope import engine
from semantic_guard_workflow.claim_scope.command import cli
from semantic_guard_workflow.claim_scope.reader import inspect
from semantic_guard_workflow.claim_scope.reading import timeline
from semantic_guard_workflow.claim_scope.validation import Invalid, canonical, parse


def document():
    return {"schema_version": "claim-scope/v1", "through_end": True, "sources": [], "events": []}


def append(
    doc,
    ref,
    text,
    subject="desk",
    kind="report",
    act="assert",
    value="info",
    actor="user",
    slot="label",
    **fields,
):
    source = "s_" + ref
    doc["sources"].append({"id": source, "actor": actor, "text": text})
    event = {
        "id": ref,
        "key": {"kind": kind, "subject": subject, "slot": slot, "scope": "q", "time": "today", "version": 1},
        "act": act,
        "origin": actor,
        "writer": actor,
        "binding": "explicit",
        "source": source,
        "quote": text,
        "span": [0, len(text)],
    }
    if act != "withdraw":
        event["value"] = value
    event.update(fields)
    doc["events"].append(event)
    return event


def sample():
    doc = document()
    append(doc, "a", "南口は営業中。")
    append(doc, "b", "営業中なら立ち寄って。", kind="request", depends=["a"])
    return doc


def change(doc, target="a", phrase="a を撤回する。", subject="desk", **fields):
    return append(
        doc,
        "w",
        phrase,
        subject=subject,
        act="withdraw",
        target={"id": target} if type(target) is str else target,
        **fields,
    )


def reference(by="user", basis="stated", target="east"):
    doc = document()
    for item, subject, label in [("named", "east", "東"), ("other", "west", "西")]:
        link = {}
        if by:
            raw = item + "＝" + label + "の受付"
            src = "map_" + item
            doc["sources"].append({"id": src, "actor": by, "text": raw})
            link["link"] = {"source": src, "span": [0, len(raw)], "quote": raw, "basis": basis, "by": by}
        append(doc, item, "受付は案内窓口。", subject, **link)
    append(doc, "route", "東へ向かう。", "route", kind="conclusion", depends=["named"])
    append(doc, "letter", "経路を記す。", "post", kind="request", depends=["route"])
    append(doc, "west_route", "西へ向かう。", "second", kind="conclusion", depends=["other"])
    append(doc, "other_work", "原稿を準備する。", "paper", kind="request")
    change(doc, "named", ("西" if target == "west" else "東") + "の受付の named を撤回する。", target)
    return doc


def states(result):
    return {r["id"]: r["state"] for r in result["claims"]}


class BoundaryTests(unittest.TestCase):
    def test_stops_before_lean(self):
        with patch.object(engine, "run", side_effect=AssertionError):
            for value in [
                None,
                False,
                [],
                {},
                {"text": ""},
                {"text": "\u0000"},
                {"text": "あ" * 1201},
                {"text": "\udfff"},
                {"text": "x", "file": "never"},
                {"text": ["x"]},
                document(),
            ]:
                self.assertEqual(audit(value)["status"], "error")
            for k, v in [
                ("span", [False, 1]),
                ("quote", "違う"),
                ("source", "absent"),
                ("key", {}),
                ("binding", "approved"),
                ("sign", "maybe"),
                ("target", {"id": "a"}),
                ("depends", ["b"]),
                ("act", "infer"),
                ("multiplicity", "two"),
                ("interpreted_by", "moderator"),
            ]:
                doc = sample()
                doc["events"][0][k] = v
                self.assertEqual(audit(doc)["status"], "error", k)
            for k, v in [("by", "user"), ("span", [True, 7]), ("source", "s_other"), ("quote", "別の記述")]:
                doc = reference("ai")
                doc["events"][0]["link"][k] = v
                self.assertEqual(audit(doc)["status"], "error", k)
            for field in ("events", "sources"):
                doc = sample()
                doc[field][1]["id"] = doc[field][0]["id"]
                self.assertEqual(audit(doc)["status"], "error")
            doc = sample()
            change(doc, {"ordinal": True})
            self.assertEqual(audit(doc)["status"], "error")
            doc = sample()
            doc["through_end"] = 1
            self.assertEqual(audit(doc)["status"], "error")

    def test_invalid_json_never_echoes_document(self):
        for data in [b'{"text":"private","text":"x"}', b'{"text":"\xff"}', b"{}" * 33000, b"[]", b"not JSON"]:
            with self.assertRaises(Invalid):
                parse(data)
        with (
            patch("sys.stdin", io.StringIO('{"text":"private","text":"x"}')),
            redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(cli(None, "-"), 2)
            self.assertNotIn("private", out.getvalue())
            self.assertEqual(json.loads(out.getvalue())["error"]["code"], "duplicate_field")

    def test_read_and_engine_errors(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli(None, str(Path(tmp) / "unavailable")), 1)
            self.assertEqual(json.loads(out.getvalue())["error"]["code"], "read_failed")
            with patch.object(engine, "LEAN", Path(tmp) / "absent"), patch.object(engine, "CACHE", Path(tmp)):
                self.assertEqual(audit(sample())["error"]["code"], "engine_unavailable")
                site = engine.destination(engine.program())
                site.mkdir()
                (site / "claim-scope").write_bytes(b"not a program")
                (site / "sha256").write_text("0" * 64)
                with patch.object(engine, "execute", side_effect=AssertionError):
                    self.assertEqual(audit(sample())["error"]["code"], "engine_unavailable")

    def test_bounds_and_witness(self):
        with patch.object(engine, "run", side_effect=AssertionError):
            for v in ["bad", ["a"], {"input_sha256": "x" * 64}]:
                self.assertEqual(audit(dict(sample(), witness=v))["status"], "error")
            self.assertEqual(audit({"text": "あ" * 24000})["error"]["code"], "input_too_large")


@unittest.skipUnless(engine.LEAN.is_file(), "Lean 4.36.0 required for end-to-end tests")
class ClaimsTests(unittest.TestCase):
    def run_case(self, doc):
        before = copy.deepcopy(doc)
        out = audit(doc)
        self.assertEqual(out["status"], "ok", out.get("error"))
        self.assertEqual(out["human_decision"], "pending")
        self.assertFalse(out["external_effects"])
        self.assertEqual(before, doc)
        return out

    def test_same_words_do_not_authenticate_a_table(self):
        for actor, basis in [(None, "stated"), ("ai", "assumed"), ("ai", "stated"), ("user", "inferred")]:
            out = self.run_case(reference(actor, basis))
            self.assertEqual(out["changes"][0]["state"], "uncertain")
            self.assertFalse(out["claims"][0]["subject_evidence"]["clear"])
            self.assertEqual(states(out)["named"], "uncertain")
            self.assertEqual(states(out)["route"], "affected")
            self.assertEqual(states(out)["other_work"], "active")
            self.assertFalse(out["claims"][0]["clashes"])
        doc = reference()
        doc["sources"][0]["text"] = "「named＝東の受付」と書いた。"
        doc["events"][0]["link"]["span"] = [1, 1 + len(doc["events"][0]["link"]["quote"])]
        self.assertEqual(states(self.run_case(doc))["named"], "uncertain")

    def test_matching_user_link_does_not_affect_west(self):
        out = self.run_case(reference())
        self.assertEqual(out["changes"][0]["chosen"], "named")
        self.assertEqual(
            states(out),
            {
                "named": "withdrawn",
                "other": "active",
                "route": "affected",
                "letter": "affected",
                "west_route": "active",
                "other_work": "active",
            },
        )
        self.assertEqual(out["claims"][3]["reasons"], ["w"])

    def test_two_locators_disagree_keep_both_and_hold_descendants(self):
        for by in ("user", "ai", None):
            out = self.run_case(reference(by, target="west"))
            change_row = out["changes"][0]
            self.assertEqual(change_row["state"], "mismatch")
            self.assertIsNone(change_row["chosen"])
            self.assertEqual(change_row["held"], ["named", "other"])
            self.assertEqual(
                states(out),
                {
                    "named": "uncertain",
                    "other": "uncertain",
                    "route": "affected",
                    "letter": "affected",
                    "west_route": "affected",
                    "other_work": "active",
                },
            )
            self.assertIn("w", out["claims"][3]["reasons"])

    def test_explicit_clarification_clears_only_one_hold(self):
        doc = reference(target="west")

        def clarify(f):
            append(
                f,
                "fix",
                "先の w の撤回先を訂正する。東の受付の named を撤回する。",
                subject="east",
                act="withdraw",
                target={"id": "named"},
                clarifies="w",
            )

        single = copy.deepcopy(doc)
        clarify(single)
        result = self.run_case(single)
        self.assertEqual(
            states(result),
            {
                "named": "withdrawn",
                "other": "active",
                "route": "affected",
                "letter": "affected",
                "west_route": "active",
                "other_work": "active",
            },
        )
        self.assertEqual(result["changes"][0]["resolved_by"], "fix")
        self.assertEqual(result["changes"][0]["held"], ["named", "other"])
        append(
            doc,
            "second_hold",
            "西の受付の named を撤回する。",
            subject="west",
            act="withdraw",
            target={"id": "named"},
        )
        clarify(doc)
        result = self.run_case(doc)
        self.assertEqual(states(result)["other"], "uncertain")
        self.assertEqual(states(result)["west_route"], "affected")
        self.assertNotIn("w", result["claims"][1]["reasons"])
        self.assertIn("second_hold", result["claims"][1]["reasons"])
        doc = reference(target="west")
        append(
            doc,
            "wrong",
            "先の w の撤回先を訂正する。other_work を撤回する。",
            subject="paper",
            kind="request",
            act="withdraw",
            target={"id": "other_work"},
            clarifies="w",
        )
        out = self.run_case(doc)
        self.assertEqual(out["changes"][-1]["state"], "ignored")
        self.assertEqual(states(out)["other_work"], "active")
        self.assertEqual(states(out)["other"], "uncertain")

    def test_replacement_and_proposals(self):
        doc = sample()
        append(doc, "suggest", "文案の候補。", kind="proposal", act="propose", actor="ai", depends=["a"])
        append(
            doc, "rev", "文案を訂正する。", kind="proposal", act="replace", actor="ai", target={"id": "suggest"}
        )
        out = self.run_case(doc)
        self.assertEqual(states(out)["rev"], "candidate")
        self.assertEqual(out["claims"][-1]["depends"], ["a"])
        change(doc)
        out = self.run_case(doc)
        self.assertEqual(states(out)["rev"], "affected")
        self.assertEqual(states(out)["suggest"], "superseded")
        self.assertNotIn("sign", out["changes"][-1])
        self.assertEqual(out["claims"][0]["quote"], "南口は営業中。")

    def test_author_may_drop_their_prose_without_owning_the_idea(self):
        doc = document()
        append(doc, "goal", "判断者を示して。", kind="request")
        append(doc, "draft", "こう書く案。", actor="ai", origin="user", kind="proposal", act="propose")
        append(doc, "choice", "提案pを採る。", kind="decision", subject="p", value="adopt")
        change(doc, target="draft", phrase="私の文案 draft を取り下げる。", actor="ai", kind="proposal")
        self.assertEqual(states(self.run_case(doc)), {"goal": "active", "draft": "withdrawn", "choice": "active"})
        doc["events"][1]["writer"] = "user"
        self.assertEqual(states(self.run_case(doc))["draft"], "candidate")

    def test_revision_of_an_inference_never_adopts_it(self):
        doc = sample()
        append(doc, "draft", "推測。", act="infer", depends=["a"])
        append(doc, "update", "推測を訂正する。", act="replace", value="other", target={"id": "draft"})
        self.assertEqual(states(self.run_case(doc))["update"], "candidate")

    def test_conflict_and_multiplicity(self):
        for count, expected in [("unknown", "uncertain"), ("single", "conflict"), ("multiple", "active")]:
            doc = document()
            for n in ("17", "18"):
                append(doc, "t" + n, "終了は" + n + "時。", value=n, slot="end", multiplicity=count)
            append(doc, "notice", "終了時刻を記す。", "note", depends=["t17"], kind="request")
            out = self.run_case(doc)
            self.assertEqual(states(out)["t18"], expected)
            self.assertEqual(states(out)["notice"], "active" if count == "multiple" else "affected")
            doc["events"][1].update(sign="exclude", value="17")
            self.assertEqual(states(self.run_case(doc))["t18"], "conflict")
            doc["events"][1]["key"]["scope"] = "other"
            self.assertEqual(states(self.run_case(doc))["t18"], "active")

    def test_multi_digit_ordinal_and_unreliable_targets(self):
        for count in ("十一", "11", "１１"):
            doc = document()
            for i in range(11):
                append(doc, "m" + str(i + 1), "同じ説明。")
            change(doc, {"ordinal": 11}, count + "番目の説明を撤回する。")
            r = self.run_case(doc)
            self.assertEqual(r["changes"][0]["chosen"], "m11")
            self.assertEqual(states(r)["m1"], "active")
        for target in ({"possible": ["a"]}, {"ordinal": 1}, {"id": "a"}):
            doc = sample()
            change(doc, target, "二つ目の説明を撤回する。")
            result = self.run_case(doc)
            self.assertIsNone(result["changes"][0]["chosen"])
            self.assertNotIn("withdrawn", states(result).values())

    def test_order_never_shifts(self):
        doc = document()
        for i in range(3):
            append(doc, "m" + str(i + 1), "同じ説明。")
        append(doc, "cancel", "一つ目の説明を撤回する。", act="withdraw", target={"ordinal": 1})
        change(doc, {"ordinal": 2}, "二つ目の説明を撤回する。")
        self.assertEqual(states(self.run_case(doc)), {"m1": "withdrawn", "m2": "withdrawn", "m3": "active"})

    def test_explicit_directions_and_authority(self):
        for phrase in [
            "a を撤回しない。",
            "「a を撤回する」と言ったのは別人だ。",
            "a を撤回する？",
            "a を撤回するかもしれない。",
            "a を採らない。",
            "「a を撤回する」",
        ]:
            doc = sample()
            change(doc, phrase=phrase)
            self.assertEqual(states(self.run_case(doc))["a"], "active", phrase)
        doc = sample()
        e = change(doc, phrase="「a を撤回する」と言った。")
        e.update(quote="a を撤回する", span=[1, 8])
        self.assertEqual(states(self.run_case(doc))["a"], "active")
        doc = sample()
        change(doc, actor="ai")
        self.assertEqual(states(self.run_case(doc))["a"], "active")
        doc = sample()
        change(doc, phrase="「開いてる？」の a を撤回する。")
        self.assertEqual(states(self.run_case(doc))["a"], "withdrawn")

    def test_decision_not_authority(self):
        for text, sign, status in [
            ("提案pを採らない。", "exclude", "active"),
            ("提案pを採らない。", "support", "uncertain"),
            ("提案pは未定だ。", "support", "uncertain"),
            ("提案pを採る。", "exclude", "uncertain"),
            ("提案pを採る？", "support", "uncertain"),
            ("提案pを採る。", "support", "active"),
            ("ではそのように頼もう。", "support", "uncertain"),
            ("提案pの見出しだけを採る。", "support", "uncertain"),
            ("提案pを採るなら、費用はいくらだろう。", "support", "uncertain"),
            ("「提案pを採る」と決めたのは私の上司だ。", "support", "uncertain"),
        ]:
            doc = document()
            append(doc, "pick", text, subject="p", kind="decision", value="adopt", sign=sign)
            r = self.run_case(doc)
            self.assertEqual(states(r)["pick"], status, text)
            self.assertEqual(r["claims"][0]["sign"], sign)
        doc = document()
        append(doc, "pick", "提案pを採らない。", subject="p", kind="decision", value="adopt", sign="exclude")
        append(
            doc,
            "new",
            "不採用を撤回する。",
            kind="decision",
            act="replace",
            subject="p",
            value="adopt",
            target={"id": "pick"},
        )
        self.assertEqual(states(self.run_case(doc)), {"pick": "active"})

    def test_terms_and_keys(self):
        for phrase in (
            "「開いてる」は営業中の意味。",
            "「開いてる」は営業中の意味ではない。",
            "「明るい」は営業中という意味。",
        ):
            doc = document()
            append(doc, "m", phrase, "open", "meaning", value="business")
            self.assertEqual(
                states(self.run_case(doc))["m"], "active" if phrase.endswith("中の意味。") else "uncertain"
            )
        doc = sample()
        change(doc, phrase="第2版の a を撤回する。")
        self.assertNotEqual(states(self.run_case(doc))["a"], "withdrawn")
        for axis, value in (
            ("scope", "elsewhere"),
            ("kind", "meaning"),
            ("subject", "different"),
            ("slot", "count"),
            ("time", "tomorrow"),
            ("version", 2),
        ):
            doc = sample()
            change(doc)["key"][axis] = value
            out = self.run_case(doc)
            self.assertNotIn("withdrawn", states(out).values())
            self.assertEqual(out["changes"][0]["state"], "mismatch")

    def test_versioned_snapshot_never_restores_missing_tail(self):
        doc = sample()
        change(doc)
        doc["witness"] = {"input_sha256": engine.digest(canonical(doc))}
        self.assertTrue(self.run_case(doc)["witness_match"])
        doc["events"].pop()
        out = self.run_case(doc)
        self.assertFalse(out["through_end"])
        self.assertEqual(set(states(out).values()), {"unconfirmed"})
        doc.pop("witness")
        doc["through_end"] = False
        self.assertEqual(set(states(self.run_case(doc)).values()), {"unconfirmed"})

    def test_reader_anchors_site_and_lifecycle(self):
        base = (
            "一度目の「開いてる」は空席の意味。二度目の「開いてる」も空席の意味。取り下げるのは二度目の説明だ。"
        )
        out = self.run_case({"text": base})
        self.assertTrue(out["timeline"]["consistent"])
        self.assertEqual([x["life"] for x in out["rows"]], ["active", "withdrawn"])
        self.assertEqual(out["edits"][0]["chosen"], [1])
        self.assertIsNone(out["answer"])
        other = self.run_case({"text": "窓口は混んでるけれど、隣は開いてる？"})
        self.assertFalse(any(x["use"] == "assert" for x in other["candidates"]))
        self.assertEqual(
            set(other["review_questions"][0]["check"]),
            {"reference_point", "referent", "purpose_of_context", "target", "time", "sense"},
        )
        self.assertIn("service", other["requirements_by_reading"]["accepting"])
        self.assertIn("extent", other["requirements_by_reading"]["physical"])
        _, history = inspect(base)
        original = timeline(base, history)
        for field, value in [
            ("site", "occurrence:1"),
            ("sign", "exclude"),
            ("term", "another"),
            ("ordinal", 1),
            ("chosen", [0]),
            ("before", ["withdrawn", "active"]),
        ]:
            tampered = copy.deepcopy(original)
            tampered["edits"][0][field] = value
            self.assertFalse(engine.run(tampered)[0]["consistent"], field)
        original["rows"][0]["source"]["exact"] = "改変"
        self.assertFalse(engine.run(original)[0]["anchors"])

    def test_derived_dependency_and_missing_ground(self):
        doc = document()
        basis = append(doc, "near", "駅から五分。", "walk", value="5min")
        need = {"key": copy.deepcopy(basis["key"]), "sign": "support", "value": "5min"}
        append(doc, "route", "駅から五分と案内する。", "route", kind="conclusion", act="infer", needs=[need])
        append(doc, "map", "地図の原稿に載せる。", "map", depends=["route"])
        append(doc, "other", "別件。", "another")
        first = self.run_case(doc)
        self.assertEqual(first["claims"][1]["depends"], ["near"])
        self.assertFalse(first["claims"][1]["unmet"])
        change(doc, target="near", phrase="near を撤回する。", subject="walk")
        out = self.run_case(doc)
        self.assertEqual(
            states(out), {"near": "withdrawn", "route": "affected", "map": "affected", "other": "active"}
        )
        for field, bad in [("value", "6min"), ("sign", "exclude"), ("key", dict(need["key"], time="yesterday"))]:
            amended = copy.deepcopy(doc)
            amended["events"][1]["needs"][0][field] = bad
            result = self.run_case(amended)
            self.assertEqual(
                states(result), {"near": "withdrawn", "route": "uncertain", "map": "affected", "other": "active"}
            )
            self.assertEqual(len(result["claims"][1]["unmet"]), 1)
            self.assertEqual(result["claims"][1]["depends"], [])
        for act in ("quote", "ask"):
            amended = copy.deepcopy(doc)
            amended["events"][0]["act"] = act
            self.assertEqual(states(self.run_case(amended))["route"], "uncertain")

    def test_same_word_two_scopes_and_opposite_term(self):
        for label, expected in [("入口の札", 0), ("座席表", 1)]:
            raw = "入口の札の「開いてる」に営業中の意味はない。座席表の「開いてる」に予約を受け付けているという意味はない。"
            out = self.run_case({"text": raw + label + "についての否定を取り下げる。"})
            self.assertEqual(out["edits"][0]["chosen"], [expected])
            self.assertTrue(out["timeline"]["consistent"])
            self.assertEqual([c["sign"] for c in out["candidates"]], ["exclude"])
        out = self.run_case(
            {
                "text": "札の「開いてる」は営業の意味。札の「閉まってる」は受付の意味。札の「開いてる」の説明を撤回。"
            }
        )
        self.assertEqual(out["edits"][0]["chosen"], [0])
        self.assertEqual(out["rows"][1]["term"], "other:閉まってる")

    def test_source_matches_fast_path(self):
        t = "営業の意味だ。扉の意味じゃない。一つ目の説明を撤回する。"
        value = timeline(t, inspect(t)[1])
        original, mode, code = engine.run(value, force_source=True)
        self.assertEqual(mode, "source")
        current, _, used = engine.run(value)
        self.assertEqual((original, code), (current, used))

    def test_cli_and_mcp(self):
        from semantic_guard_workflow.mcp_server import audit_claim_scope_tool

        doc = sample()
        expected = audit_claim_scope_tool(doc)
        self.assertEqual(expected, self.run_case(doc))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sample.json"
            p.write_bytes(canonical(doc))
            for name in (str(p), "-", None):
                with patch("sys.stdin", io.StringIO(p.read_text())), redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(cli(None, name), 0)
                    self.assertEqual(json.loads(out.getvalue()), expected)
