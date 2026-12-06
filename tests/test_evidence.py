"""Evidence-writer shape tests (offline, fixture transport)."""

import json
import unittest
from pathlib import Path

from cmc_regime_screener.cli import (
    _with_rate_limit_retry, build_evidence, evidence_markdown)
from cmc_regime_screener.cmc_client import CMCClient, CMCError, ENDPOINTS_USED

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fixture_client(api_key=""):
    routes = {
        "/v1/global-metrics/quotes/latest": load("global_metrics_risk_on.json"),
        "/v3/cryptocurrency/listings/latest": load("listings.json"),
        "/v3/cryptocurrency/quotes/latest": load("quotes.json"),
        "/v1/cryptocurrency/map": load("map.json"),
    }

    def transport(url, headers):
        for suffix, body in routes.items():
            if suffix in url:
                return 200, json.dumps(body)
        return 404, "{}"

    return CMCClient(api_key=api_key, transport=transport)


class EvidenceTests(unittest.TestCase):
    def test_evidence_covers_every_named_endpoint(self):
        evidence = build_evidence(fixture_client())
        called = [c["endpoint"] for c in evidence["calls"]]
        self.assertEqual(called, ENDPOINTS_USED)

    def test_evidence_shape_and_credit_total(self):
        evidence = build_evidence(fixture_client())
        self.assertIn("generated_at_ist", evidence)
        self.assertTrue(evidence["generated_at_ist"].endswith("IST"))
        self.assertEqual(evidence["mode"], "keyless")
        self.assertEqual(evidence["total_credit_count"], 4)  # 1 per fixture call
        for call in evidence["calls"]:
            self.assertEqual(call["http_status"], 200)
            self.assertIn("sample", call)
            self.assertIn(call["endpoint"], call["request_url"])

    def test_evidence_never_contains_api_key(self):
        evidence = build_evidence(fixture_client(api_key="SECRET-KEY-123"))
        blob = json.dumps(evidence) + evidence_markdown(evidence)
        self.assertNotIn("SECRET-KEY-123", blob)
        self.assertEqual(evidence["mode"], "keyed")

    def test_evidence_regime_sample(self):
        evidence = build_evidence(fixture_client())
        gm_call = evidence["calls"][0]
        self.assertEqual(gm_call["sample"]["regime_verdict"], "Risk-On")

    def test_rate_limit_retry_recovers(self):
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise CMCError("You've reached the limit for anonymous access")
            return "ok"

        result = _with_rate_limit_retry(flaky, sleep=lambda s: None)
        self.assertEqual(result, "ok")
        self.assertEqual(attempts["n"], 3)

    def test_rate_limit_retry_gives_up_and_other_errors_raise(self):
        def always_limited():
            raise CMCError("You've reached the limit for anonymous access")

        with self.assertRaises(CMCError):
            _with_rate_limit_retry(always_limited, attempts=2,
                                   sleep=lambda s: None)

        def hard_error():
            raise CMCError("Invalid value for limit", error_code=400)

        with self.assertRaises(CMCError):
            _with_rate_limit_retry(hard_error, sleep=lambda s: None)

    def test_markdown_lists_endpoints_and_credits(self):
        md = evidence_markdown(build_evidence(fixture_client()))
        for endpoint in ENDPOINTS_USED:
            self.assertIn(endpoint, md)
        self.assertIn("Total credit_count", md)


if __name__ == "__main__":
    unittest.main()
