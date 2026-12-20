"""End-to-end counterexamples for Japanese decisions and their source readings."""

from __future__ import annotations

import asyncio
import copy
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from semantic_guard.audit import audit_claim_scope_v2
from semantic_guard.core import validate_audit_envelope
from semantic_guard.formal import KernelUnavailableError
from semantic_guard.interfaces.cli_v2 import main
from semantic_guard.interfaces.mcp_v2 import mcp

EXAMPLES = Path(__file__).resolve().parents[1] / "skills" / "semantic-implementation" / "examples"
PAIR = "提案pを採る。提案qを採る。"
TEXT = PAIR + "二つ目の決定を撤回する。"


def withdrawal():
    return json.loads((EXAMPLES / "withdrawal.json").read_text(encoding="utf-8"))


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        status = main(["claims", "--kind", "claim_scope", *args])
    return status, out.getvalue(), err.getvalue()


def source_evidence(env):
    return next(e for e in env["evidence"] if e["tier"] == "nlp_signal")["metadata"]


def result(env):
    return next(e for e in env["evidence"] if e["tier"] == "formal_lean")["metadata"]["kernel_output"][
        "reviews"
    ][0]


def decisions(view):
    return {row["subject"]: row["sign"] for row in view["decisions"]}


def two_sources(first, second, *, actors=("user", "user")):
    # One explicit clause per source. Specify the reading independently of
    # the production parser, including the two distinct zero offsets.
    sources, frames = [], []
    for i, (text, op, voice, subject, sign) in enumerate((first, second)):
        sources.append({"id": f"doc{i}", "actor": actors[i], "text": text})
        frames.append(
            {
                "source": i,
                "start": 0,
                "stop": len(text),
                "exact": text,
                "voice": voice,
                "op": op,
                "subject": subject,
                "sign": sign,
                "period": "current",
                "version": 0,
                "ordinal": 0,
                "immediate": False,
            }
        )
    return {"reviews": [{"sources": sources, "frames": frames, "subjects": ["p"]}]}


VOTE = ("提案pを採る。", "vote", "self", "p", "support")
PREFACE = ("次は上司の発言だ。", "preface", "reported", "", "")
CONDITION = ("ただし予算が下りた場合だけだ。", "hold", "self", "", "")


class SourceChecks(unittest.TestCase):
    def assert_rejected(self, payload, field):
        original = copy.deepcopy(payload)
        env = audit_claim_scope_v2(payload)
        self.assertEqual(payload, original)
        validate_audit_envelope(env)
        self.assertEqual(env["disposition"], "block")
        self.assertEqual(env["acceptance"]["status"], "pending")
        self.assertFalse(any(e["tier"] == "formal_lean" for e in env["evidence"]))
        self.assertIn(field, {issue["field"] for issue in source_evidence(env)["issues"]})
        return env

    def test_wrong_ordinal_with_unchanged_exact_quote(self):
        data = withdrawal()
        self.assertEqual(data["reviews"][0]["sources"][0]["text"], TEXT)
        data["reviews"][0]["frames"][2]["ordinal"] = 1
        env = self.assert_rejected(data, "ordinal")
        issue = source_evidence(env)["issues"][0]
        self.assertEqual((issue["review"], issue["source"], issue["start"], issue["stop"]), (0, 0, 14, 26))
        self.assertEqual((issue["expected"], issue["supplied"]), (2, 1))

    def test_changing_one_field_cannot_move_or_invert_a_decision(self):
        for n, field, value in [
            (0, "op", "mention"),
            (1, "subject", "p"),
            (0, "voice", "other"),
            (0, "period", "past"),
            (0, "version", 2),
            (1, "sign", "exclude"),
            (1, "exact", "提案pを採る。"),
            (1, "start", 0),
            (2, "stop", 25),
            (2, "immediate", True),
            (2, "ordinal", 0),
            (2, "op", "maintain"),
        ]:
            with self.subTest(n=n, field=field):
                data = withdrawal()
                data["reviews"][0]["frames"][n][field] = value
                self.assert_rejected(data, field)

    def test_missing_duplicate_and_reordered_frames(self):
        for indices in ([0, 1], [0, 2], [0, 0, 1, 2], [1, 0, 2], []):
            with self.subTest(indices=indices):
                data = withdrawal()
                rev = data["reviews"][0]
                rev["frames"] = [rev["frames"][i] for i in indices]
                env = audit_claim_scope_v2(data)
                self.assertEqual(env["disposition"], "block")
                self.assertTrue(source_evidence(env)["issues"])

    def test_multiple_reviews_and_hidden_subject(self):
        data = withdrawal()
        data["reviews"].append(copy.deepcopy(data["reviews"][0]))
        bad = data["reviews"][1]
        bad["subjects"] = ["p"]
        bad["frames"][2]["ordinal"] = 1
        env = self.assert_rejected(data, "ordinal")
        self.assertEqual(source_evidence(env)["issues"][0]["review"], 1)

    def test_an_unsupported_reading_is_not_a_missing_kernel(self):
        with patch(
            "semantic_guard.audit.formal_claims.run_kernel", side_effect=KernelUnavailableError("offline")
        ):
            env = audit_claim_scope_v2({"text": TEXT})
            self.assertEqual(env["disposition"], "warn")
            self.assertEqual(env["obligations"][0]["state"], "unproved")
            self.assertEqual(source_evidence(env)["reviews"][0]["frames"][2]["ordinal"], 2)
            data = withdrawal()
            data["reviews"][0]["frames"][2]["ordinal"] = 1
            self.assert_rejected(data, "ordinal")

    def test_no_malformed_json_fallback(self):
        for raw in ('{"text":"提案pを採る。"', '{"text":"p","text":"q"}', "[]", "null", "42", "true", ""):
            with self.subTest(raw=raw):
                code, out, err = cli("--text", raw)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err)
                self.assertNotIn("Traceback", err)

    def test_adjacent_sources_cannot_strip_a_preface_or_a_condition(self):
        self.assert_rejected(two_sources(PREFACE, VOTE), "voice")
        removed = two_sources(VOTE, CONDITION)
        removed["reviews"][0]["frames"].pop()
        self.assert_rejected(removed, "frame_count")

    def test_a_negated_withdrawal_cannot_become_a_positive_one(self):
        data = withdrawal()
        review = data["reviews"][0]
        tail = "二つ目の決定を撤回しない。"
        review["sources"][0]["text"] = PAIR + tail
        review["frames"][2].update(exact=tail, stop=len(PAIR + tail))
        self.assert_rejected(data, "op")

    def test_questions_cannot_be_trimmed_into_votes(self):
        data = withdrawal()
        rev = data["reviews"][0]
        rev["sources"][0]["text"] = TEXT.replace("採る。", "採る？", 1)
        rev["frames"][0].update(stop=6, exact="提案pを採る")
        self.assert_rejected(data, "op")

    def test_reported_speaker_and_later_adoption(self):
        data = two_sources(
            ("部長は「提案pを採らない」と言った。", "quote", "quotation", "p", "exclude"),
            ("私は同じ結論だ。", "adopt", "self", "p", "exclude"),
        )
        frames = data["reviews"][0]["frames"]
        frames[0]["reported_by"] = {"start": 0, "stop": 2, "exact": "部長"}
        for f in frames:
            f["sign"] = "support"
        self.assert_rejected(data, "sign")
        for f in frames:
            f["sign"] = "exclude"
        frames[0]["reported_by"]["start"] = False
        self.assert_rejected(data, "reported_by")

    def test_parser_fault_is_independently_observable(self):
        # Challenge the extraction path, without supplying an annotated input.
        frames = withdrawal()["reviews"][0]["frames"]
        for field, value, index in [("ordinal", 1, 2), ("sign", "exclude", 1), ("subject", "q", 0)]:
            bad = copy.deepcopy(frames)
            bad[index][field] = value
            with (
                self.subTest(field=field),
                patch("semantic_guard.nlp.japanese_decisions.parse", return_value=bad),
                patch("semantic_guard.audit.formal_claims.run_kernel") as replay,
            ):
                self.assert_rejected({"text": TEXT}, field)
                replay.assert_not_called()
        with patch("semantic_guard.nlp.japanese_decisions.parse", return_value=frames[:2]):
            self.assert_rejected({"text": TEXT}, "frame_count")

    def test_earlier_context_and_missing_correction_cannot_be_dropped(self):
        data = withdrawal()
        data["reviews"][0]["sources"][0]["text"] += "訂正する。提案pを採らない。"
        self.assert_rejected(data, "frame_count")

    def test_invalid_inputs_do_not_reach_lean(self):
        for bad in (
            {"text": ""},
            {"text": 2},
            {"text": "あ" * 1201},
            {"text": TEXT, "reviews": []},
            {"reviews": []},
            {"reviews": [{"sources": []}]},
            {"reviews": [[]]},
        ):
            with (
                self.subTest(keys=bad.keys()),
                patch("semantic_guard.audit.formal_claims.run_kernel") as replay,
            ):
                with self.assertRaises(ValueError):
                    audit_claim_scope_v2(bad)
                replay.assert_not_called()

    def test_no_coercion_of_boolean_index(self):
        data = withdrawal()
        data["reviews"][0]["frames"][0]["source"] = False
        self.assert_rejected(data, "source")

    def test_mcp_and_cli_detect_tampering_without_compiler(self):
        data = withdrawal()
        data["reviews"][0]["frames"][-1]["ordinal"] = 1
        with patch("semantic_guard.audit.formal_claims.run_kernel") as replay:
            code, out, err = cli("--text", json.dumps(data), "--fail-on", "block")
            self.assertEqual((code, err), (3, ""))
            _, reply = asyncio.run(mcp.call_tool("audit_claims", {"kind": "claim_scope", "payload": data}))
            replay.assert_not_called()
        self.assertEqual(reply["disposition"], "block")
        self.assertEqual(source_evidence(json.loads(out)), source_evidence(reply))

    def test_extraction_to_lean_is_a_separate_observation(self):
        with patch(
            "semantic_guard.audit.formal_claims.run_kernel", side_effect=KernelUnavailableError()
        ) as replay:
            code, out, err = cli("--text", TEXT, "--fail-on", "warn")
            self.assertEqual((code, err), (3, ""))
            env = json.loads(out)
            validate_audit_envelope(env)
            self.assertEqual(replay.call_args.args[0], "claim_scope")
            reviews = replay.call_args.args[1]["reviews"]
            self.assertEqual(reviews[0]["frames"], withdrawal()["reviews"][0]["frames"])
            self.assertEqual(reviews[0]["sources"][0]["text"], TEXT)
            self.assertEqual(env["obligations"][0]["reason"], "formal_kernel_unavailable")
            self.assertEqual(env["evidence"][0]["tier"], "nlp_signal")
            self.assertNotIn(TEXT, out)

    def test_structured_input_without_decision_frames_is_preserved(self):
        for payload in ({"text": "開いてる", "rows": [], "edits": []}, {"events": [], "through_end": True}):
            with patch(
                "semantic_guard.audit.formal_claims.run_kernel", side_effect=KernelUnavailableError()
            ) as replay:
                audit_claim_scope_v2(payload)
                self.assertEqual(replay.call_args.args[1], payload)


class NativeDecisionChecks(unittest.TestCase):
    """The real kernel is built in the Lean job. Python-only jobs keep the checks above."""

    @classmethod
    def setUpClass(cls):
        from semantic_guard.formal import (
            build_native_kernel,
            cache_destination,
            find_lean_toolchain,
            kernel_fingerprint,
        )

        if not cache_destination(kernel_fingerprint()).is_dir():
            if find_lean_toolchain() is None:
                raise unittest.SkipTest("Native decision replay requires Lean 4.36.0")
            build_native_kernel()

    def replay(self, text, expected="pass"):
        env = audit_claim_scope_v2({"text": text})
        validate_audit_envelope(env)
        self.assertEqual(env["disposition"], expected, (text, env["findings"], env["unknowns"]))
        self.assertEqual(env["acceptance"]["status"], "pending")
        self.assertEqual([e["tier"] for e in env["evidence"]], ["formal_lean", "nlp_signal"])
        self.assertEqual(env["obligations"][0]["required_min_tier"], "formal_lean")
        self.assertEqual(env["obligations"][1]["required_min_tier"], "nlp_signal")
        return result(env)

    def test_cli_text_file_and_mcp_real_replay(self):
        _, reply = asyncio.run(
            mcp.call_tool("audit_claims", {"kind": "claim_scope", "payload": {"text": TEXT}})
        )
        for args in (
            ("--text", TEXT),
            ("--file", str(EXAMPLES / "withdrawal.json")),
            ("--text", json.dumps({"text": TEXT})),
        ):
            code, out, err = cli(*args)
            self.assertEqual((code, err), (0, ""))
            env = json.loads(out)
            validate_audit_envelope(env)
            self.assertEqual(env["disposition"], "pass")
            self.assertEqual(result(env), result(reply))
            self.assertEqual(decisions(result(env)), {"p": "support", "q": None})
            self.assertEqual(result(env)["links"][-1]["basis"], [1])
        self.assertEqual(source_evidence(reply)["mode"], "extracted")

    def test_ordinal_changes_and_retired_occurrences_keep_their_number(self):
        for ordinal in ("二つ目", "２番目", "第2", "二件目"):
            view = self.replay(PAIR + ordinal + "の決定を撤回する。")
            self.assertEqual(decisions(view), {"p": "support", "q": None})
        self.assertEqual(
            decisions(self.replay(TEXT.replace("二つ目", "一つ目"))), {"p": None, "q": "support"}
        )
        view = self.replay(
            "提案pを採る。提案qを採らない。提案rを採る。一つ目の決定を撤回する。２番目の決定を撤回する。"
        )
        self.assertEqual(decisions(view), {"p": None, "q": None, "r": "support"})
        self.assertEqual(view["links"][-1]["basis"], [1])

    def test_position_and_version_even_when_final_sign_is_identical(self):
        view = self.replay("提案pの第1版を採る。提案pの第2版を採る。二つ目の決定を撤回する。")
        self.assertEqual(decisions(view), {"p": "support"})
        self.assertEqual(
            [(s["version"], s["state"]) for s in view["slots"]], [(1, "current"), (2, "withdrawn")]
        )
        self.assertEqual(view["links"][-1]["basis"], [1])
        again = self.replay(TEXT.replace("q", "p"))
        self.assertEqual([s["state"] for s in again["slots"]], ["current", "withdrawn"])

    def test_quotation_attribution_negation_and_questions(self):
        view = self.replay("部長は「提案pを採る」と言った。提案qを採る。一つ目の決定を撤回する。")
        self.assertEqual([(s["subject"], s["state"]) for s in view["slots"]], [("q", "withdrawn")])
        self.assertEqual(view["links"][-1]["basis"], [1])
        self.assertEqual(
            decisions(self.replay("部長は「提案pを採らない」と言った。私は同じ結論だ。")), {"p": "exclude"}
        )
        self.assertEqual(decisions(self.replay("提案pを採らない。その決定を撤回しない。")), {"p": "exclude"})
        for phrase in (
            "二つ目の決定を撤回しない。",
            "二つ目の決定を撤回する？",
            "「二つ目の決定を撤回する」と彼が言った。",
        ):
            self.assertEqual(decisions(self.replay(PAIR + phrase)), {"p": "support", "q": "support"})

    def test_correction_and_independent_labels(self):
        view = self.replay("提案pを採る。訂正する。提案pを採らない。")
        self.assertEqual(decisions(view), {"p": "exclude"})
        self.assertEqual(view["links"][-1]["basis"], [0])
        separate = self.replay("提案pを採る。提案p2を採らない。提案p2についての判断を取り消す。")
        self.assertEqual(decisions(separate), {"p": "support", "p2": None})
        mapped = self.replay("青い札はp案で、赤い札はq案だ。今回は青い札を採る。もう一方は外す。")
        self.assertEqual(decisions(mapped), {"p": "support", "q": "exclude"})

    def test_relative_references_and_holds(self):
        group = self.replay(
            "提案rを採る。提案pと提案qは、前者を採用し、後者を不採用にする。後者の決定を撤回する。"
        )
        self.assertEqual(decisions(group), {"r": "support", "p": "support", "q": None})
        self.assertEqual(group["links"][-1]["basis"], [2])
        for s in (
            "三つ目の決定を撤回する。",
            "どちらかの決定を撤回する。",
            "やっぱり後のほうはナシで。",
            "提案rを採る。後者を撤回する。",
        ):
            unknown = self.replay(PAIR + s, "warn")
            self.assertTrue(unknown["held"])
            self.assertNotIn("withdrawn", [x["state"] for x in unknown["slots"]])
            self.assertTrue(all(x["sign"] is None for x in unknown["decisions"]))

    def test_other_event_protocol(self):
        data = json.loads((EXAMPLES / "dependent-claims.json").read_text(encoding="utf-8"))
        env = audit_claim_scope_v2(data)
        self.assertEqual(env["disposition"], "pass")
        self.assertEqual(len(env["evidence"]), 1)
        self.assertEqual(env["evidence"][0]["metadata"]["kernel_output"]["changes"][0]["chosen"], "near")

    def test_ambiguous_retraction_of_a_retraction(self):
        history = self.replay(TEXT + "いや、撤回しない。", "warn")
        self.assertTrue(history["held"])
        self.assertEqual(history["links"][-1]["effect"], "unresolved")
        self.assertEqual(history["slots"][1]["state"], "withdrawn")

    def test_no_ordinal_renumbering_after_an_earlier_quotation(self):
        view = self.replay("「提案pを採る」と彼が言った。提案qを採る。二つ目の決定を撤回する。", "warn")
        self.assertEqual([s["state"] for s in view["slots"]], ["current"])
        self.assertTrue(view["held"])

    def test_restart_withdraws_the_matching_old_sign_only(self):
        view = self.replay("提案pを採る。提案pの採用を取り消し、今回は不採用にする。")
        self.assertEqual(decisions(view), {"p": "exclude"})
        self.assertEqual([row["state"] for row in view["slots"]], ["withdrawn", "current"])
        self.assertEqual([row["basis"] for row in view["links"]], [[], [0], [1]])
        held = self.replay("提案pを採らない。提案pの採用を取り消し、今回は不採用にする。", "warn")
        self.assertTrue(held["held"])

    def test_conflict_is_not_an_ordinary_withdrawal(self):
        env = audit_claim_scope_v2({"text": "提案pを採る。提案pを採らない。"})
        self.assertEqual(env["disposition"], "warn")
        self.assertIn("unknown.claim-scope.conflicting-votes", {x["unknown_id"] for x in env["unknowns"]})
        self.assertEqual(decisions(result(env)), {"p": None})
        self.assertEqual(decisions(self.replay("提案pを採る。その決定を撤回する。")), {"p": None})

    def test_same_actor_context_ends_at_speaker_change(self):
        report = two_sources(PREFACE, ("提案pを採る。", "report", "other", "", ""))
        held = two_sources(VOTE, CONDITION)
        for data in (report, held):
            env = audit_claim_scope_v2(data)
            self.assertEqual(env["disposition"], "warn")
            self.assertEqual(decisions(result(env)), {"p": None})
        independent = two_sources(PREFACE, VOTE, actors=("external", "user"))
        env = audit_claim_scope_v2(independent)
        self.assertEqual(env["disposition"], "pass")
        self.assertEqual(decisions(result(env)), {"p": "support"})
        other = two_sources(VOTE, ("ただし提案qは予算が下りた場合だけだ。", "hold", "self", "q", ""))
        self.assertEqual(decisions(result(audit_claim_scope_v2(other))), {"p": "support"})

    def test_terminal_full_stop_can_be_omitted_but_not_the_occurrence(self):
        data = withdrawal()
        frame = data["reviews"][0]["frames"][2]
        frame.update(stop=25, exact="二つ目の決定を撤回する")
        env = audit_claim_scope_v2(data)
        self.assertEqual(env["disposition"], "pass")
        self.assertEqual(source_evidence(env)["reviews"][0]["frames"][2]["stop"], 25)
        self.assertEqual(decisions(result(env)), {"p": "support", "q": None})
