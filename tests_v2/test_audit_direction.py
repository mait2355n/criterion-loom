from __future__ import annotations

import re
import unittest

from semantic_guard.audit import audit_direction_binding_v2
from semantic_guard.core import validate_audit_envelope
from semantic_guard.nlp import (
    AnalysisAttempt,
    NormalizedMorphologyProvider,
    ProviderAuthority,
    ProviderRequest,
    TokenCandidate,
)

RECORDED_AT = "2026-12-20T00:00:00Z"
NON_SCALAR_BOUND = "横一列を左から右へ辿るとき、Aの次の項目はどれですか？"
NON_SCALAR_MISSING = "横一列で、Aの次の項目はどれですか？"
OUTSIDE_REGISTRY = "手続の手順で、Aの次の項目はどれですか？"


class _FakeMorphologyProvider:
    stage = "morphology"
    provider_id = "fake-sudachi"
    provider_version = "1.0"
    resource_version = "dict-fixture"
    split_mode = "C"

    def __init__(self) -> None:
        self.last_text = ""

    def analyze(self, request: ProviderRequest) -> AnalysisAttempt:
        self.last_text = request.text
        tokens = []
        for match in re.finditer(r"左から右|右から左|横一列|体重|重い|軽い|\s+|.", request.text, re.DOTALL):
            surface = match.group(0)
            tokens.append(
                TokenCandidate(
                    surface=surface,
                    lemma=surface,
                    normalized=surface,
                    part_of_speech=("名詞", "普通名詞", "一般"),
                    start=match.start(),
                    end=match.end(),
                    features={"split_mode": self.split_mode},
                )
            )
        return AnalysisAttempt(
            stage=self.stage,
            provider_id=self.provider_id,
            provider_version=self.provider_version,
            resource_version=self.resource_version,
            status="ok",
            authority=ProviderAuthority(),
            requested_capabilities=request.requested_capabilities,
            fulfilled_capabilities=request.requested_capabilities,
            covered_spans=request.target_spans,
            tokens=tuple(tokens),
        )


class TestAuditDirectionV2(unittest.TestCase):
    def test_explicit_direction_bound_passes_with_pending_acceptance(self) -> None:
        provider = NormalizedMorphologyProvider(_FakeMorphologyProvider())
        env = audit_direction_binding_v2(
            NON_SCALAR_BOUND,
            morphology_provider=provider,
            recorded_at=RECORDED_AT,
        )
        validate_audit_envelope(env)
        self.assertEqual(env["audit_kind"], "direction-binding")
        self.assertEqual(env["disposition"], "pass")
        self.assertEqual(env["acceptance"]["status"], "pending")
        self.assertEqual(env["obligations"][0]["state"], "satisfied")
        tiers = {item["tier"] for item in env["evidence"]}
        self.assertIn("nlp_signal", tiers)

    def test_missing_direction_reports_gap_warn_and_human_decision(self) -> None:
        provider = NormalizedMorphologyProvider(_FakeMorphologyProvider())
        env = audit_direction_binding_v2(
            NON_SCALAR_MISSING,
            morphology_provider=provider,
            recorded_at=RECORDED_AT,
        )
        validate_audit_envelope(env)
        self.assertEqual(env["disposition"], "warn")
        self.assertEqual(env["obligations"][0]["state"], "refuted")
        self.assertTrue(env["findings"])
        self.assertTrue(env["human_decisions_required"])
        for span in env["findings"][0]["spans"]:
            self.assertEqual(NON_SCALAR_MISSING[span["start"] : span["end"]], span["excerpt"])

    def test_unregistered_successor_is_indeterminate_warn(self) -> None:
        provider = NormalizedMorphologyProvider(_FakeMorphologyProvider())
        env = audit_direction_binding_v2(
            OUTSIDE_REGISTRY,
            morphology_provider=provider,
            recorded_at=RECORDED_AT,
        )
        validate_audit_envelope(env)
        self.assertEqual(env["disposition"], "warn")
        self.assertEqual(env["obligations"][0]["state"], "unproved")
        self.assertTrue(env["unknowns"])

    def test_without_morphology_provider_fails_closed(self) -> None:
        env = audit_direction_binding_v2(NON_SCALAR_BOUND, recorded_at=RECORDED_AT)
        validate_audit_envelope(env)
        self.assertEqual(env["disposition"], "warn")
        self.assertEqual(env["obligations"][0]["state"], "unproved")

    def test_bom_and_zwsp_do_not_break_bound_or_gap_spans(self) -> None:
        fake = _FakeMorphologyProvider()
        provider = NormalizedMorphologyProvider(fake)

        bom_bound = "\ufeff横一列を左から\u200b右へ辿るとき、Aの次の項目はどれですか？"
        env_bound = audit_direction_binding_v2(
            bom_bound,
            morphology_provider=provider,
            recorded_at=RECORDED_AT,
        )
        validate_audit_envelope(env_bound)
        self.assertNotIn("\ufeff", fake.last_text)
        self.assertNotIn("\u200b", fake.last_text)
        self.assertEqual(env_bound["disposition"], "pass")
        self.assertEqual(env_bound["obligations"][0]["state"], "satisfied")
        self.assertTrue(env_bound["evidence"][0]["metadata"]["normalization_applied"])

        bom_missing = "\ufeff横一列\u200bで、Aの次の項目はどれですか？"
        env_missing = audit_direction_binding_v2(
            bom_missing,
            morphology_provider=provider,
            recorded_at=RECORDED_AT,
        )
        validate_audit_envelope(env_missing)
        self.assertEqual(env_missing["disposition"], "warn")
        self.assertEqual(env_missing["obligations"][0]["state"], "refuted")
        for span in env_missing["findings"][0]["spans"]:
            self.assertEqual(bom_missing[span["start"] : span["end"]], span["excerpt"])


if __name__ == "__main__":
    unittest.main()
