from __future__ import annotations

import unittest

from semantic_guard.audit import SPEC_MODES, audit_plan_v2, audit_spec_v2
from semantic_guard.core import validate_audit_envelope

RECORDED_AT = "2026-12-20T00:00:00Z"

GOOD_PLAN = """\
目的: 監査出力に実行証跡レシートを統合する。
対象外: 特権ブローカーの導入と本番デプロイ切替は行わない。
変更範囲: src/semantic_guard/audit/completion.py と tests_v2/ のみ。
検証計画: 単体テストで正常・失敗・改ざん・古いコミットを確認する。
完了証拠: unittest の実行レシートと git diff を保存する。
リスクとロールバック: 既存契約を壊さないため新関数追加に留め、git revert で戻す。
未確認事項: Lean 4.36.0 の実ビルドはこの環境では未実施。
"""

WEAK_PLAN = """\
目的: いろいろリファクタして良くする。
"""


class TestAuditSpecAndPlanV2(unittest.TestCase):
    def test_all_spec_modes_return_valid_v2_envelopes(self) -> None:
        sample_by_mode = {
            "explore": "検索を賢くしたい。速くしたい。",
            "understand": "対象: 監査器。目的: 証拠不足を見える化する。対象外: 自動承認。",
            "requirement": "目的: 監査結果を保存する。受入基準: JSON がスキーマに適合する。",
            "document": "# Overview\nThis tool validates audit records.",
            "decision_state": "方針は未決。おそらくA案が良い。",
            "conventions": "CLI outputs JSON on stdout and diagnostics on stderr.",
            "artifact_membership": "公開向けの利用手引。",
            "requirement_relations": (
                "Purpose: Retain audit JSON.\n"
                "User: Developer\n"
                "Scenario: After audit runs\n"
                "Expected result: JSON is emitted.\n"
                "Acceptance criteria: Valid JSON.\n"
                "Verification method: Automated test.\n"
                "Evidence: Test log.\n"
            ),
            "direction_binding": "横一列で、Aの次の項目はどれですか？",
        }
        self.assertEqual(set(sample_by_mode.keys()), set(SPEC_MODES))
        for mode, text in sample_by_mode.items():
            with self.subTest(mode=mode):
                extra = (
                    {"artifact_options": {"artifact_id": "doc.1", "purpose": "usage guide"}}
                    if mode == "artifact_membership"
                    else {}
                )
                env = audit_spec_v2(text, mode=mode, recorded_at=RECORDED_AT, **extra)
                validate_audit_envelope(env)
                self.assertEqual(env["acceptance"]["status"], "pending")

    def test_unknown_spec_mode_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit_spec_v2("hello", mode="nonexistent")

    def test_plan_audit_distinguishes_weak_from_structured(self) -> None:
        good_env = audit_plan_v2(GOOD_PLAN, recorded_at=RECORDED_AT)
        weak_env = audit_plan_v2(WEAK_PLAN, recorded_at=RECORDED_AT)
        validate_audit_envelope(good_env)
        validate_audit_envelope(weak_env)
        self.assertEqual(weak_env["disposition"], "block" if any(f["severity"] == "blocker" for f in weak_env["findings"]) else "warn")
        self.assertTrue(weak_env["findings"] or weak_env["unknowns"])


if __name__ == "__main__":
    unittest.main()
