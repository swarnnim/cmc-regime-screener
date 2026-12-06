"""CLI tests: argument validation + retry notice wiring (offline)."""

import unittest

from cmc_regime_screener.cli import _is_rate_limit, _with_rate_limit_retry, main
from cmc_regime_screener.cmc_client import CMCError


class ArgValidationTests(unittest.TestCase):
    def test_screen_rejects_zero_top(self):
        with self.assertRaises(SystemExit):
            main(["screen", "--top", "0"])

    def test_screen_rejects_out_of_range_limit(self):
        with self.assertRaises(SystemExit):
            main(["screen", "--limit", "0"])
        with self.assertRaises(SystemExit):
            main(["screen", "--limit", "5001"])

    def test_screen_rejects_negative_filter(self):
        with self.assertRaises(SystemExit):
            main(["screen", "--min-ratio", "-0.1"])


class RetryTests(unittest.TestCase):
    def test_rate_limit_detection(self):
        self.assertTrue(_is_rate_limit(
            CMCError("You've reached the limit for anonymous access")))
        self.assertTrue(_is_rate_limit(CMCError("slow down", http_status=429)))
        self.assertTrue(_is_rate_limit(CMCError("minute limit", error_code=1008)))
        # Validation errors mentioning "limit" must NOT retry.
        self.assertFalse(_is_rate_limit(CMCError("Invalid value for limit",
                                                 error_code=400)))

    def test_retry_notifies_before_each_wait(self):
        waits = []
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise CMCError("You've reached the limit for anonymous access")
            return "ok"

        result = _with_rate_limit_retry(flaky, sleep=lambda s: None,
                                        notify=waits.append)
        self.assertEqual(result, "ok")
        self.assertEqual(waits, [15.0, 30.0])


if __name__ == "__main__":
    unittest.main()
