"""Synthetic public-path controls. No third party records, model calls or shared ledger."""

from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from semantic_guard_workflow.cli import main as workflow_cli
from semantic_guard_workflow.mcp_server import (
    audit_artifact_membership_tool as body,
)
from semantic_guard_workflow.mcp_server import (
    audit_diff_tool as diff,
)
from semantic_guard_workflow.mcp_server import (
    audit_plan_tool as plan,
)
from semantic_guard_workflow.mcp_server import (
    audit_production_tool as audit,
)
from semantic_guard_workflow.production import engine
from semantic_guard_workflow.production.command import cli
from semantic_guard_workflow.production.routing import route


def request(**kwargs):
    return dict(
        {
            "schema_version": "production-check/v1",
            "artifact": "cards",
            "revision": "r2",
            "phase": "change",
            "context": "production",
            "before": "期限は17時。",
            "after": "期限は18時。",
        },
        **kwargs,
    )


def sample():
    return request(
        sources=[
            {"id": "reg", "parents": []},
            {"id": "flyer", "parents": ["reg"], "actor": "user"},
            {"id": "site", "parents": ["flyer"], "actor": "ai"},
            {"id": "list", "parents": ["reg"]},
        ],
        claims=[{"id": "hours", "source": "site", "checks": ["list"], "speaker": "user", "reader": "ai"}],
        dependencies={
            "changed": ["hours"],
            "outputs": ["web", "guide", "poster", "paper"],
            "uses": [["hours", "web"], ["guide", "poster"]],
            "observed": [["web", "guide"]],
            "complete": True,
        },
    )


class ActivationTests(unittest.TestCase):
    def test_attached_file_retains_exact_line_endings_and_focus(self):
        text = "第一段。\r\n締切は18時。\r\n"
        selected = {"after": {"text": "締切は18時。", "start": 6}}
        spec = {"revision": "r1", "after": text, "focus": selected}
        expected = body(text, artifact_id="guide", production=spec)["details"]["production_checkpoint"]
        self.assertEqual(expected["trigger"]["focus"]["after"], {"start": 6, "end": 13})
        with tempfile.TemporaryDirectory() as folder:
            doc, context = Path(folder) / "guide.md", Path(folder) / "input.json"
            context.write_bytes(json.dumps(spec).encode())
            args = ["audit-artifact-membership", "--file", str(doc), "--artifact-id", "guide",
                    "--production-file", str(context)]
            for value, code in [(text, 0), (text.replace("\r\n", "\n"), 2)]:
                doc.write_bytes(value.encode())
                with redirect_stdout(io.StringIO()) as stream:
                    self.assertEqual(workflow_cli(args) or 0, code)
                actual = json.loads(stream.getvalue())["details"]["production_checkpoint"]
                if code:
                    self.assertEqual(actual["error"]["code"], "artifact_mismatch")
                else:
                    self.assertEqual(actual, expected)

    def test_occurrence_selection_requires_exact_evidence(self):
        text = "🌕\r\n東　西\n東　西"
        for focus in (
            {},
            [],
            {"after": {"text": " "}},
            {"before": {"text": "absent"}},
            {"after": {"text": "東　西"}},
            {"after": {"text": "東 西", "start": 3}},
            {"after": {"text": "東　西", "start": -1}},
            {"after": {"text": "東　西", "start": 4}},
            {"after": {"text": "🌕", "start": False}},
            {"new": {"text": "東"}},
            {"after": {"text": "西", "end": 2}},
        ):
            report = audit(request(after=text, focus=focus))
            self.assertEqual(report["error"]["code"], "invalid_input", focus)
            self.assertNotIn("handoff", report)
        report = audit(request(after="aaa", focus={"after": {"text": "aa"}}))
        self.assertEqual(report["error"]["field"], "ambiguous focus")
        anchors = []
        for at in [3, 7]:
            out = audit(
                request(after=text, signals=["source"], focus={"after": {"text": "東　西", "start": at}})
            )
            self.assertEqual(out["trigger"]["focus"]["after"], {"start": at, "end": at + 3})
            self.assertIn(f"@after[{at}:{at + 3}]", out["handoff"]["items"][0]["evidence"])
            self.assertNotIn("東", json.dumps(out, ensure_ascii=False))
            anchors.append(out["input_sha256"])
        self.assertNotEqual(*anchors)

    def test_only_selected_prose_may_trigger_the_checkpoint(self):
        entry = request(
            before="未確認の件がある。\n開演は６時。",
            after="受付は7時。\n開演は6時。",
            focus={"before": {"text": "開演は６時。"}, "after": {"text": "開演は6時。"}},
        )
        result = audit(entry)
        self.assertEqual(result["state"], "skipped")
        self.assertIsNone(result["handoff"])
        urgent = audit(dict(entry, signals=["conflict"]))
        self.assertIn("conflict", [r["code"] for r in urgent["findings"]])
        self.assertEqual(audit(dict(entry, context="conversation", signals=["conflict"]))["state"], "skipped")

    def test_completed_handoff_is_not_a_new_content_decision(self):
        before = "旧稿の担当は未定。"
        after = "担当が決まり全件を照合した。控えを保管係に渡す。"
        frame = {
            "by": "ai",
            "before": {"open": ["旧版の担当"]},
            "after": {"claim": ["全件を照合した"], "basis": ["担当からの連絡"], "use": ["控えを渡す"]},
        }
        decision = route("production", "handoff", before, after, reading=frame)
        self.assertFalse(decision["run"])
        self.assertEqual(decision["reasons"], ["reported_completed_transfer"])
        for tail in [
            "掲載は返事待ち。",
            "ただし一部は別の担当。",
            "使用料は20円。",
            "部数は未確認。",
            "照合済みという話だ。",
            "本番に転用する。",
            "「販売開始」を追加する。",
        ]:
            self.assertTrue(route("production", "handoff", before, after + tail, reading=frame)["run"], tail)
        for options in [{"structured": True}, {"signals": ("conflict",)}, {"signals": ("source",)}]:
            self.assertTrue(route("production", "handoff", before, after, reading=frame, **options)["run"])
        frame["after"]["open"] = ["受付の担当は不在"]
        self.assertTrue(route("production", "handoff", before, after, reading=frame)["run"])

    def test_trial_words_do_not_overrule_binding_force(self):
        f = {"by": "ai", "before": {}, "after": {"force": ["試し書き。採用は白紙"]}}
        self.assertFalse(route("production", "draft", "", "せりふの試し書き。", reading=f)["run"])
        f["after"] = {"force": ["候補から一案を採用した"]}
        self.assertTrue(route("production", "draft", "", "採用した。", reading=f)["run"])
        same = {"by": "ai", "before": {}, "after": {}}
        self.assertTrue(route("production", "handoff", "", "根拠が未確認。", reading=same)["run"])

    def test_no_chat_logging_or_execution(self):
        with patch.object(engine, "run", side_effect=AssertionError):
            r = audit(dict(sample(), context="conversation"))
        self.assertEqual(
            (r["state"], r["engine"], r["findings"], r["handoff"]), ("skipped", "none", [], None)
        )
        self.assertNotIn("cards", json.dumps(r))

    def test_normal_edits_and_boundaries(self):
        for a, b in [
            ("定員は１０人。", "定員は10人。"),
            ("席は12名未満の組", "席は12名未満の組。"),
            ("先生が生徒に図を送る。", "生徒に図を送るのは先生だ。"),
            ("本人は「午前だけ」と答えた。", "「午前だけ」と本人は答えた。"),
        ]:
            self.assertFalse(route("production", "change", a, b)["run"], (a, b))
        for a, b in [
            ("1.5秒", "15秒"),
            ("費用は100円。", "費用は−100円。"),
            ("幅が20ミリに満たない板", "幅20ミリ以下の板"),
            ("AとBを載せる。", "AかBを載せる。"),
            ("先生が生徒に図を送る。", "生徒が先生に図を送る。"),
            ("参加者のうち回答者の半数。", "参加者の半数。"),
            ("本人は「午後のみ」と言った。", "案内係は「午後のみ」と言った。"),
        ]:
            self.assertTrue(route("production", "change", a, b)["run"], (a, b))

    def test_reading_route_does_not_depend_on_an_installed_runtime(self):
        review = {"by": "ai", "before": {"scope": ["提出者"]}, "after": {"scope": ["全入場者"]}}
        event = request(before="同じ文面", after="同じ文面", reading=review)
        decision = route("production", "change", event["before"], event["after"], reading=review)
        self.assertEqual(decision["changed_axes"], ["scope"])
        self.assertEqual(decision["read_by"], "ai")
        with patch.object(engine, "run", side_effect=engine.Unavailable):
            out = audit(event)
        self.assertEqual(out["error"]["code"], "engine_unavailable")
        self.assertNotIn("handoff", out)

    def test_document_hints_follow_quoted_and_timestamped_paths(self):
        def hinted(change):
            return diff(change)["details"].get("production_checkpoint", {}).get("signals", [])

        def patch_for(path):
            return f"--- {path}\n+++ {path}\n@@ -1 +1 @@\n-受付は17時まで。\n+受付は18時まで。"

        for name in ('"案内.md"', r'"\346\241\210.md"', "受付.md\t2026-01-01", "通知.MARKDOWN"):
            self.assertIn("number_changed", hinted(patch_for(name)), name)
        self.assertEqual(hinted(patch_for('"案内.py"')), [])

        cosmetic = "--- a.md\n+++ a.md\n@@ -1 +1 @@\n-１７時\n+17時"
        code = "--- a.py\n+++ a.py\n@@ -1 +1 @@\n-x=1\n+x=2"
        for pair in ((cosmetic, code), (code, cosmetic)):
            self.assertEqual(hinted("\n".join(pair)), [])
        deleted = "--- old.md\n+++ /dev/null\n@@ -1 +0,0 @@\n-締切は17時。"
        self.assertIn("removed", hinted(deleted))
        header_like = "--- a.md\n+++ a.md\n@@ -1 +1 @@\n--- 待機は17時まで。\n+++ 待機は18時まで。"
        self.assertIn("number_changed", hinted(header_like))

    def test_hints_do_not_disclose_text_or_force_lean(self):
        marker = "名前を含む記載000"
        text = marker + "。該当は20名以下。"
        with patch.object(engine, "run", side_effect=AssertionError):
            for result in (
                body(text),
                diff("--- a/a.md\n+++ b/a.md\n-対象は全員。\n+対象は20名。"),
                plan("展示の仕様書。受付の期限は17時。"),
            ):
                hint = result["details"]["production_checkpoint"]
                self.assertEqual(hint["state"], "inspect_context")
                self.assertNotIn(marker, json.dumps(hint, ensure_ascii=False))
            self.assertNotIn("production_checkpoint", body(text, non_exportable_context=[marker])["details"])
            self.assertNotIn(
                "production_checkpoint", diff("--- a/a.md\n+++ b/a.md\n-定員５人\n+定員5人")["details"]
            )
            self.assertNotIn("production_checkpoint", diff("--- a/x.py\n+++ b/x.py\n-a=1\n+a=2")["details"])

    def test_invalid_does_not_run(self):
        for modify in [
            {"context": "other"},
            {"revision": "  "},
            {"phase": "other"},
            {"more": True},
            {"sources": [{"id": "s", "parents": []}]},
            {"signals": ["adopt"]},
            {"reading": {"by": "ai", "before": {}, "after": {"run": []}}},
            {"dependencies": {"changed": ["x"], "outputs": ["d", "d"], "uses": []}},
            {"dependencies": {"changed": ["x"], "outputs": [], "uses": [], "complete": True}},
            {"chain": {"schema": "production-chain/inputs-v1", "rules": [], "flow": []}},
        ]:
            with patch.object(engine, "run", side_effect=AssertionError):
                self.assertEqual(audit(request(**modify))["error"]["code"], "invalid_input")

    def test_cli_status_and_failure(self):
        for raw, code in [('{"x":0,"x":0}', 2), ('{"secret":"confidential"}', 2), (json.dumps(request()), 0)]:
            out = io.StringIO()
            with patch("sys.stdin", io.StringIO(raw)), redirect_stdout(out):
                self.assertEqual(cli("-"), code)
            self.assertNotIn("confidential", out.getvalue())
            self.assertEqual(json.loads(out.getvalue())["status"], "error" if code else "ok")

    def test_no_fabricated_result_on_failure(self):
        with patch.object(engine, "run", side_effect=engine.Unavailable):
            result = audit(sample())
        self.assertEqual(result["error"]["code"], "engine_unavailable")
        self.assertNotIn("handoff", result)

    def test_body_cannot_take_unrelated_proof(self):
        raw = request()
        for text, k, id_ in [
            ("別の本文", {}, "cards"),
            (raw["after"], {}, "other"),
            (raw["after"], {"non_exportable_context": ["18時"]}, "cards"),
        ]:
            r = body(text, artifact_id=id_, production=raw, **k)["details"]["production_checkpoint"]
            self.assertEqual(r["status"], "error")
            self.assertNotIn("handoff", r)


@unittest.skipUnless(
    engine.target(engine.fingerprint(engine.sources())).exists(),
    "requires optional local Lean checkpoint build",
)
class ComputationTests(unittest.TestCase):
    def test_reader_and_scope(self):
        review = {"by": "ai", "before": {"scope": ["提出者"]}, "after": {"scope": ["全入場者"]}}
        result = audit(request(before="変化なし", after="変化なし", reading=review))
        self.assertEqual(result["trigger"]["changed_axes"], ["scope"])
        self.assertEqual(result["handoff"]["read_by"], "ai")
        review["before"] = review["after"]
        self.assertEqual(audit(request(reading=review))["trigger"]["reasons"], ["reading_gap"])
        review["after"]["open"] = ["当日確認"]
        self.assertTrue(
            audit(request(phase="handoff", before="場所", after="場所", reading=review))["trigger"]["run"]
        )
        self.assertFalse(
            audit(request(phase="draft", before="場所", after="場所", reading=review))["trigger"]["run"]
        )

    def test_focus_never_replaces_full_artifact_or_structured_checks(self):
        text = "日程は未確認。\n\n定員は昨年と同じ。"
        x = dict(sample(), after=text, focus={"after": {"text": "定員は昨年と同じ。"}})
        linked = body(text, artifact_id="cards", production=x)["details"]["production_checkpoint"]
        self.assertEqual(linked, audit(x))
        self.assertEqual([f["code"] for f in linked["findings"]], ["common_origin", "missing_use"])
        self.assertIn("unconfirmed", [f["code"] for f in audit(dict(sample(), after=text))["findings"]])
        changed = text.replace("日程", "会場")
        denied = body(changed, artifact_id="cards", production=x)["details"]["production_checkpoint"]
        self.assertEqual(denied["error"]["code"], "artifact_mismatch")
        self.assertNotEqual(audit(dict(x, after=changed))["input_sha256"], linked["input_sha256"])
        hidden = body(text, artifact_id="cards", production=x, non_exportable_context=["日程は未確認。"])
        self.assertEqual(hidden["details"]["production_checkpoint"]["error"]["code"], "withheld_context")

    def test_use_of_a_number_is_distinct_from_what_the_number_is(self):
        frame = {
            "by": "ai",
            "before": {},
            "after": {"claim": ["一回に20個と仮定"], "basis": ["20個を4人で分ける"]},
        }
        data = request(before="", after="一回に20個と仮定。", reading=frame, phase="decide")
        for kind in ("definition", "proposal", "fact"):
            frame["purpose"] = kind
            reply = audit(data)
            self.assertTrue(reply["trigger"]["run"])
            self.assertEqual(reply["trigger"]["reading_purpose"], kind)
            if kind == "fact":
                pending = next(x for x in reply["handoff"]["items"] if x["code"] == "unmapped_basis")
                self.assertEqual(
                    pending["attribution"],
                    {"reader": "ai", "purpose": "fact", "speaker": "unknown", "source_actor": "unknown"},
                )
            else:
                self.assertFalse(reply["findings"])
        frame["purpose"] = "approved"
        self.assertEqual(audit(data)["error"]["code"], "invalid_input")

    def test_role_cannot_hide_evidence_or_unresolved_issue(self):
        frame = {"by": "user", "before": {}, "after": {"claim": ["一度に一班"]}, "purpose": "definition"}
        out = audit(dict(sample(), reading=frame))
        self.assertIn("common_origin", [x["code"] for x in out["findings"]])
        for key in ("source", "premise", "uncertain", "conflict"):
            out = audit(request(reading=frame, signals=[key]))
            self.assertIn("unmapped_basis", [x["code"] for x in out["findings"]])
        frame["after"]["open"] = ["班員数は未確認"]
        self.assertIn("unconfirmed", [x["code"] for x in audit(request(reading=frame))["findings"]])
        frame["purpose"] = "fact"
        out = audit(
            request(
                reading=frame, claims=[{"id": "x", "purpose": "proposal", "source": "entry", "checks": []}]
            )
        )
        self.assertIn("unmapped_basis", [x["code"] for x in out["findings"]])

    def test_verbatim_ideographic_space_in_a_title(self):
        frame = {"by": "ai", "before": {"scope": ["作品 名"]}, "after": {"scope": ["作品　名"]}}
        data = request(before="『作品 名』", after="『作品　名』", reading=frame)
        out = audit(data)
        self.assertEqual(out["analysis"]["changed_axes"], ["scope"])
        self.assertNotIn("作品", json.dumps(out["handoff"], ensure_ascii=False))
        for part in ("作品　", "　作品", "作品\n名", "作品\t名", "作品\x00名", "作品\u202e名", 123):
            frame["after"]["scope"] = [part]
            self.assertEqual(audit(data)["error"]["code"], "invalid_input")

    def test_ai_reading_does_not_authorize_reported_facts(self):
        claim = {"claim": ["開催は夏"]}
        reading = {"by": "ai", "before": {**claim, "force": ["伝聞"]}, "after": {**claim, "force": ["断定"]}}
        r = request(before="開催は夏だそうだ。", after="開催は夏だ。", reading=reading)
        out = audit(r)
        self.assertEqual([x["code"] for x in out["findings"]], ["unmapped_basis"])
        self.assertIn("reading.force", out["handoff"]["items"][0]["evidence"])
        self.assertEqual(out["handoff"]["read_by"], "ai")
        self.assertNotIn("夏", json.dumps(out["handoff"], ensure_ascii=False))
        r.update(
            sources=[{"id": "a", "parents": [], "method": "x"}, {"id": "b", "parents": [], "method": "y"}],
            claims=[{"id": "season", "source": "a", "checks": ["b"]}],
        )
        self.assertEqual(audit(r)["findings"], [])
        r["sources"][1]["parents"] = ["a"]
        self.assertIn("common_origin", [f["code"] for f in audit(r)["findings"]])

    def test_qualification_lost_even_in_repeated_reading(self):
        same = {"claim": ["祭具だった"]}
        frame = {"by": "ai", "before": same, "after": same}
        a = "この器は祭具だったかもしれない。"
        b = "この器は祭具だった。"
        for left, right in ((a, b), (b, a)):
            out = audit(request(before=left, after=right, reading=frame))
            self.assertIn("reading_gap", {f["code"] for f in out["findings"]})
        r = audit(request(before=a, after="この器は祭具だったとみられる。", reading=frame))
        self.assertEqual(r["state"], "skipped")

    def test_two_readings_need_different_evidence(self):
        def codes(a, b, left, right, **options):
            frame = {"by": "ai", "before": left, "after": right}
            out = audit(request(before=a, after=b, reading=frame, **options))
            self.assertTrue(out["trigger"]["run"])
            return {f["code"] for f in out["findings"]}

        claim = {"claim": ["選手の割合"]}
        self.assertIn(
            "unmapped_basis",
            codes(
                "参加者に占める割合",
                "会員に占める割合",
                dict(claim, scope=["参加者"]),
                dict(claim, scope=["会員"]),
            ),
        )
        source = {"claim": ["日付は春"], "basis": ["原票"]}
        self.assertIn(
            "unmapped_basis",
            codes("春を控える", "春と載せる", source, dict(source, use=["図録"]), phase="reuse"),
        )
        self.assertNotIn(
            "unmapped_basis",
            codes("春を控える", "架空の年にする", source, {"claim": ["創作の季節"], "force": ["採用"]}),
        )
        self.assertIn(
            "unmapped_basis",
            codes("春を控える", "春と記す", source, {"claim": ["日付は春"]}),
        )
        left, right = {"claim": ["二人が会う"]}, {"claim": ["二人が別れる"]}
        self.assertEqual(codes("二人が会う", "二人が別れる", left, right), set())
        self.assertIn("unmapped_basis", codes("二人が会う", "二人が別れる", left, right, signals=["source"]))

    def test_common_origin_and_missing_edge(self):
        r = audit(sample())
        self.assertEqual([x["code"] for x in r["findings"]], ["common_origin", "missing_use"])
        self.assertEqual(r["findings"][0]["attribution"]["reader"], "ai")
        self.assertEqual(r["findings"][1]["review"], ["guide", "poster"])
        self.assertEqual(r["analysis"]["usage"]["review"], ["web", "guide", "poster"])
        self.assertEqual(r["analysis"]["usage"]["outside"], ["paper"])
        self.assertFalse(r["truth_checked"])
        self.assertFalse(r["complete_inventory_proven"])
        self.assertEqual(r["human_decision"], "pending")
        self.assertNotIn("18時", json.dumps(r["handoff"], ensure_ascii=False))

    def test_checkers_can_share_another_root(self):
        r = sample()
        r["sources"] += [{"id": "a", "parents": ["b"]}, {"id": "b", "parents": []}]
        r["claims"][0]["checks"] = ["a", "b"]
        result = audit(r)
        self.assertIn("checks_share", {x["code"] for x in result["findings"]})
        self.assertIn("method_unchecked", {x["code"] for x in result["findings"]})

    def test_disjoint_is_not_proof_of_truth(self):
        r = sample()
        r["sources"] = [
            {"id": "site", "parents": [], "method": "instrument-a"},
            {"id": "list", "parents": [], "method": "instrument-b"},
        ]
        del r["dependencies"]
        out = audit(r)
        self.assertEqual(out["analysis"]["claims"][0]["checks"][0]["relation"], "disjoint")
        self.assertFalse(out["truth_checked"])
        self.assertEqual(out["findings"], [])
        for f, code in [
            ("method", "common_method"),
            ("origin", "common_observation"),
            ("text", "matching_content"),
        ]:
            alt = copy.deepcopy(r)
            for s in alt["sources"]:
                s[f] = "identical_0123456789"
            report = audit(alt)
            self.assertIn(code, [v["code"] for v in report["findings"]])
            self.assertNotIn("identical_0123456789", json.dumps(report["handoff"]))

    def test_unknown_cycle_and_omitted_source(self):
        r = sample()
        r["sources"][0]["parents"] = ["list"]
        r["claims"][0]["checks"] = ["list", "unseen"]
        out = audit(r)
        self.assertTrue(all(c["relation"] == "unknown" for c in out["analysis"]["claims"][0]["checks"]))
        self.assertIn("origin_unknown", {x["code"] for x in out["findings"]})

    def test_actual_document_references_and_one_input_change(self):
        key = "form.md"
        d = {
            "changed": [key],
            "outputs": ["out/card.md", "result", "spare"],
            "uses": [["result", "final"]],
            "documents": [
                {
                    "id": "out/card.md",
                    "text": "[申込](../form.md#start)\n" + chr(96) + "[例](../spare)" + chr(96),
                }
            ],
            "probes": [
                {"source": key, "target": "result", "before": "1" * 64, "after": "a" * 64, "isolated": True}
            ],
        }
        r = audit(request(dependencies=d))
        u = r["analysis"]["usage"]
        self.assertEqual(u["links"], [{"source": key, "target": "out/card.md", "line": 1}])
        self.assertEqual(u["review"], ["out/card.md", "result", "final"])
        self.assertEqual(u["not_cleared"], ["spare"])
        self.assertEqual(u["missing"], [])
        self.assertTrue(
            {"coverage_gap", "reference_only", "unexpected_change", "unlisted_output"}
            <= {x["code"] for x in r["findings"]}
        )
        d["probes"][0]["isolated"] = False
        r = audit(request(dependencies=d))
        self.assertNotIn("result", r["analysis"]["usage"]["review"])
        self.assertIn("cochange", {x["code"] for x in r["findings"]})

    def test_no_independence_from_copy_of_production_table(self):
        r = sample()
        r["dependencies"].update(declared_by="same", observed_by="same")
        result = audit(r)
        self.assertIn("dependent_inventory", {x["code"] for x in result["findings"]})
        self.assertEqual(result["analysis"]["usage"]["coverage"], "same_source")

    def test_carry_previous_contract_to_handoff(self):
        rule = {
            "name": "notice",
            "fields": ["day", "hour"],
            "request": [[1, 2]],
            "spec": [[1], [2]],
            "design": None,
            "seen": None,
        }
        payload = request(chain={"schema": "production-chain/draft-v1", "rules": [rule], "flow": []})
        result = body(payload["after"], artifact_id="cards", production=payload)["details"][
            "production_checkpoint"
        ]
        self.assertEqual(result["analysis"]["chain"]["rules"][0]["first-spec"], "01")
        self.assertIn("condition_gap", {x["code"] for x in result["findings"]})
        self.assertEqual(result, audit(payload))
        self.assertEqual(result["handoff"], audit(payload)["handoff"])
        rule["seen"] = [True, None]
        self.assertIn("pending_observation", {x["code"] for x in audit(payload)["findings"]})

    def test_markdown_edges_and_quoted_examples(self):
        texts = [
            "[確認](時刻(春).md)",
            "[確認](<時刻(春).md>)",
            "[確認](時刻%28春%29.md)",
            "[確認][春]\n\n[春]: 時刻(春).md",
            '[春][]\n[春]: 時刻(春).md "題"',
        ]
        for text in texts:
            d = {
                "changed": ["時刻(春).md"],
                "outputs": ["掲示.md", "校了紙", "地図"],
                "uses": [["掲示.md", "校了紙"]],
                "documents": [{"id": "掲示.md", "text": text}],
            }
            result = audit(request(dependencies=d))
            self.assertEqual(result["analysis"]["usage"]["review"], ["掲示.md", "校了紙"])
            finding = next(f for f in result["findings"] if f["code"] == "reference_only")
            self.assertEqual(finding["review"], ["掲示.md", "校了紙"])
        marks = chr(96) * 4
        for text in [
            "<!-- " + texts[0] + " -->",
            marks + "\n" + marks[:3] + "\n" + texts[0] + "\n" + marks,
            "時刻(春).md",
        ]:
            d["documents"][0]["text"] = text
            self.assertFalse(audit(request(dependencies=d))["analysis"]["usage"]["links"])

    def test_unlisted_intermediate_and_related_inventory(self):
        r = sample()
        r["dependencies"]["outputs"].remove("guide")
        r["dependencies"].update(declared_by="list", observed_by="flyer")
        result = audit(r)
        self.assertIn("dependent_inventory", {x["code"] for x in result["findings"]})
        gap = next(x for x in result["findings"] if x["code"] == "unlisted_output")
        self.assertEqual(set(gap["review"]), {"guide", "poster"})
        self.assertEqual(result["analysis"]["usage"]["not_cleared"], ["paper"])

    def test_one_verified_fact_does_not_clear_other_uncertainties(self):
        r = sample()
        r["signals"] = ["conflict", "uncertain"]
        r["reading"] = {
            "by": "ai",
            "before": {"claim": ["17時"], "basis": ["A"]},
            "after": {"claim": ["17時"], "basis": ["B"]},
        }
        result = audit(r)
        codes = {x["code"] for x in result["handoff"]["items"]}
        self.assertTrue({"conflict", "unconfirmed", "reading_gap"} <= codes)
        r["reading"]["after"]["claim"] = ["18時"]
        self.assertNotIn("reading_gap", {x["code"] for x in audit(r)["findings"]})
        self.assertEqual(audit(r)["analysis"]["changed_axes"], ["claim", "basis"])

    def test_unresolved_reading_must_appear_on_transfer(self):
        r = sample()
        r["phase"] = "handoff"
        r["before"] = r["after"] = "締切は未確認。"
        self.assertIn("unconfirmed", {f["code"] for f in audit(r)["findings"]})

    def test_incorrect_reference_keeps_the_target_in_handoff(self):
        flow = {
            "name": "output",
            "facts": [{"name": n, "value": "met"} for n in ["A", "B", "C"]],
            "jobs": [{"name": "part", "op": "and", "left": "A", "right": "B", "expected": ["B", "C"]}],
        }
        r = audit(request(chain={"schema": "production-chain/draft-v1", "rules": [], "flow": [flow]}))
        finding = next(f for f in r["handoff"]["items"] if f["code"] == "premise_gap")
        self.assertTrue({"A", "C"} <= set(finding["evidence"]))


if __name__ == "__main__":
    unittest.main()
