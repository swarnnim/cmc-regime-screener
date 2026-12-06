"""Dashboard rendering tests (offline; render_page is pure)."""

import re
import unittest

from cmc_regime_screener.web import _watchlist_rows, render_page


def sample_data():
    return {
        "captured_at_ist": "2026-12-07 02:00:00 IST",
        "mode": "keyless",
        "regime": "Neutral",
        "confidence": "low",
        "votes": {"market-cap 24h change": "Risk-On"},
        "inputs": {"btc_dominance_pct": 54.921742113234,
                   "mcap_24h_change_pct": 10.21014215},
        "gainers": [],
        "losers": [],
        "momentum": [{"rank": 145, "symbol": "XEC", "name": "eCash",
                      "price_usd": 0.000034, "pct_24h": 25.8, "pct_7d": 2.7,
                      "market_cap_usd": 104_829_979, "liquidity_ratio": 0.683}],
        "watchlist": [
            {"symbol": "BTC", "price_usd": 46648.47, "pct_24h": 8.14,
             "pct_7d": -22.36},
            {"symbol": "XEC", "price_usd": 0.000034, "pct_24h": 25.8,
             "pct_7d": 2.7},
            {"symbol": "GONE", "price_usd": None, "pct_24h": None,
             "pct_7d": None},
        ],
    }


class WatchlistRowTests(unittest.TestCase):
    def test_row_has_all_cells_and_closes(self):
        rows = _watchlist_rows(sample_data()["watchlist"])
        for row in rows.splitlines():
            self.assertTrue(row.startswith("<tr>"), row)
            self.assertTrue(row.endswith("</tr>"), row)
            self.assertEqual(row.count("<td>"), 4, row)

    def test_sub_cent_price_not_zeroed(self):
        rows = _watchlist_rows(sample_data()["watchlist"])
        self.assertIn("$0.000034", rows)
        self.assertNotIn("$0.0000<", rows)

    def test_missing_price_shows_na(self):
        rows = _watchlist_rows(sample_data()["watchlist"])
        self.assertIn("$n/a", rows)


class RenderPageTests(unittest.TestCase):
    def test_banner_numbers_rounded(self):
        page = render_page(sample_data())
        self.assertIn("BTC dominance 54.92%", page)
        self.assertIn("total mcap 24h +10.21%", page)
        self.assertNotIn("54.921742113234", page)

    def test_watchlist_section_complete(self):
        page = render_page(sample_data())
        section = re.search(r"Watchlist</h2>\s*<table>(.*?)</table>",
                            page, re.S).group(1)
        self.assertIn("BTC", section)
        self.assertIn("+8.14%", section)
        self.assertIn("-22.36%", section)

    def test_stale_snapshot_labelled(self):
        page = render_page(sample_data(), stale=True)
        self.assertIn("showing snapshot captured", page)


if __name__ == "__main__":
    unittest.main()
