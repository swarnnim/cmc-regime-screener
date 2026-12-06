"""Regime classifier tests: all three regimes + boundary cases."""

import json
import unittest
from pathlib import Path

from cmc_regime_screener.regime import (
    NEUTRAL, RISK_OFF, RISK_ON, classify, classify_global_metrics,
    extract_inputs)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def inputs(mcap_pct=None, btc_dom_change=None, stable_share=None):
    return {"mcap_24h_change_pct": mcap_pct,
            "btc_dominance_24h_change_pts": btc_dom_change,
            "stablecoin_share": stable_share}


class FixtureRegimeTests(unittest.TestCase):
    def test_risk_on_fixture(self):
        report = classify_global_metrics(load("global_metrics_risk_on.json")["data"])
        self.assertEqual(report.regime, RISK_ON)
        self.assertEqual(report.confidence, "high")

    def test_risk_off_fixture(self):
        report = classify_global_metrics(load("global_metrics_risk_off.json")["data"])
        self.assertEqual(report.regime, RISK_OFF)
        self.assertEqual(report.confidence, "high")

    def test_extract_inputs_stable_share(self):
        extracted = extract_inputs(load("global_metrics_risk_on.json")["data"])
        self.assertAlmostEqual(extracted["stablecoin_share"], 0.10)
        self.assertEqual(extracted["mcap_24h_change_pct"], 4.5)


class BoundaryTests(unittest.TestCase):
    def test_mcap_exactly_at_risk_on_threshold_votes_on(self):
        report = classify(inputs(mcap_pct=2.0, btc_dom_change=-0.3, stable_share=0.13))
        self.assertEqual(report.votes["market-cap 24h change"], RISK_ON)
        self.assertEqual(report.votes["BTC dominance 24h change"], RISK_ON)
        self.assertEqual(report.regime, RISK_ON)

    def test_mcap_exactly_at_risk_off_threshold_votes_off(self):
        report = classify(inputs(mcap_pct=-2.0, btc_dom_change=0.5, stable_share=0.13))
        self.assertEqual(report.votes["market-cap 24h change"], RISK_OFF)
        self.assertEqual(report.votes["BTC dominance 24h change"], RISK_OFF)
        self.assertEqual(report.regime, RISK_OFF)

    def test_inside_bands_is_neutral(self):
        report = classify(inputs(mcap_pct=0.5, btc_dom_change=0.1, stable_share=0.14))
        self.assertEqual(report.regime, NEUTRAL)
        self.assertEqual(report.confidence, "low")

    def test_stable_share_boundaries_are_strict(self):
        # Exactly 12% and exactly 16% vote Neutral (strict < and >).
        at_low = classify(inputs(mcap_pct=0.0, btc_dom_change=0.0, stable_share=0.12))
        at_high = classify(inputs(mcap_pct=0.0, btc_dom_change=0.0, stable_share=0.16))
        self.assertEqual(at_low.votes["stablecoin share"], NEUTRAL)
        self.assertEqual(at_high.votes["stablecoin share"], NEUTRAL)

    def test_conflicting_signals_stay_neutral(self):
        report = classify(inputs(mcap_pct=5.0, btc_dom_change=0.9, stable_share=0.10))
        self.assertEqual(report.regime, NEUTRAL)
        self.assertTrue(any("conflict" in n for n in report.notes))

    def test_two_on_one_neutral_is_risk_on_medium(self):
        report = classify(inputs(mcap_pct=3.0, btc_dom_change=-0.5, stable_share=0.14))
        self.assertEqual(report.regime, RISK_ON)
        self.assertEqual(report.confidence, "medium")

    def test_missing_inputs_vote_neutral_and_are_noted(self):
        report = classify(inputs())
        self.assertEqual(report.regime, NEUTRAL)
        self.assertTrue(any("Missing inputs" in n for n in report.notes))

    def test_single_directional_vote_is_not_enough(self):
        report = classify(inputs(mcap_pct=9.0, btc_dom_change=0.0, stable_share=0.14))
        self.assertEqual(report.regime, NEUTRAL)

    def test_disclaimer_always_present(self):
        report = classify(inputs(mcap_pct=3.0, btc_dom_change=-0.5, stable_share=0.10))
        self.assertTrue(any("not financial advice" in n for n in report.notes))


if __name__ == "__main__":
    unittest.main()
