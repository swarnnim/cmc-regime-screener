"""Screener tests: parsing, filters, ranking, shortlists."""

import json
import unittest
from pathlib import Path

from cmc_regime_screener.screener import (
    format_price, liquid_momentum, parse_listings, passes_filters, top_movers)

FIXTURES = Path(__file__).parent / "fixtures"


def load_assets():
    data = json.loads((FIXTURES / "listings.json").read_text(encoding="utf-8"))
    return parse_listings(data["data"])


def by_symbol(assets):
    return {a.symbol: a for a in assets}


class ParsingTests(unittest.TestCase):
    def test_parses_all_rows_including_broken(self):
        assets = load_assets()
        self.assertEqual(len(assets), 8)
        broken = by_symbol(assets)["BRK"]
        self.assertIsNone(broken.price_usd)
        self.assertIsNone(broken.liquidity_ratio)

    def test_liquidity_ratio_computed(self):
        btc = by_symbol(load_assets())["BTC"]
        self.assertAlmostEqual(btc.liquidity_ratio,
                               50220987468.77 / 930103133874.16, places=6)

    def test_stablecoin_tag_detected(self):
        self.assertTrue(by_symbol(load_assets())["USDT"].is_stablecoin)
        self.assertFalse(by_symbol(load_assets())["BTC"].is_stablecoin)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.assets = by_symbol(load_assets())

    def test_liquid_large_caps_pass(self):
        for symbol in ("BTC", "ETH", "SOL", "DOWN"):
            self.assertTrue(passes_filters(self.assets[symbol]), symbol)

    def test_stablecoin_excluded_by_default(self):
        self.assertFalse(passes_filters(self.assets["USDT"]))
        self.assertTrue(passes_filters(self.assets["USDT"],
                                       exclude_stablecoins=False))

    def test_thin_liquidity_excluded_despite_huge_move(self):
        thin = self.assets["THIN"]  # +80% 24h but vol/mcap = 0.002
        self.assertFalse(passes_filters(thin))

    def test_small_market_cap_excluded(self):
        self.assertFalse(passes_filters(self.assets["SMOL"]))
        self.assertTrue(passes_filters(self.assets["SMOL"], min_mcap=10_000_000,
                                       min_volume_24h=1_000_000,
                                       min_liquidity_ratio=0.02))

    def test_missing_data_fails_filters(self):
        self.assertFalse(passes_filters(self.assets["BRK"]))


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.assets = load_assets()

    def test_top_gainers_ranked_by_24h(self):
        movers = top_movers(self.assets, top=3)
        symbols = [a.symbol for a in movers["gainers_24h"]]
        self.assertEqual(symbols, ["SOL", "BTC", "ETH"])  # 12.5, 10.18, 6.4

    def test_top_losers_ranked_worst_first(self):
        movers = top_movers(self.assets, top=2)
        symbols = [a.symbol for a in movers["losers_24h"]]
        self.assertEqual(symbols[0], "DOWN")

    def test_pool_size_counts_only_filter_passing(self):
        movers = top_movers(self.assets, top=10)
        self.assertEqual(movers["pool_size"], 4)  # BTC, ETH, SOL, DOWN

    def test_liquid_momentum_requires_both_horizons_positive(self):
        shortlist = liquid_momentum(self.assets, top=10)
        symbols = [a.symbol for a in shortlist]
        # BTC is +24h but -7d -> excluded; ETH and SOL qualify.
        self.assertEqual(symbols, ["SOL", "ETH"])

    def test_top_limit_respected(self):
        self.assertEqual(len(liquid_momentum(self.assets, top=1)), 1)

    def test_gainers_and_losers_never_overlap(self):
        # Pool is 4; top=3 would overlap under tail-slicing (2*top > pool).
        movers = top_movers(self.assets, top=3)
        gainers = {a.symbol for a in movers["gainers_24h"]}
        losers = {a.symbol for a in movers["losers_24h"]}
        self.assertFalse(gainers & losers)
        self.assertEqual(losers, {"DOWN"})


class FormatPriceTests(unittest.TestCase):
    def test_large_price_two_decimals(self):
        self.assertEqual(format_price(46648.47), "46,648.47")

    def test_mid_price_four_decimals(self):
        self.assertEqual(format_price(1.259), "1.2590")

    def test_sub_cent_price_keeps_significant_digits(self):
        self.assertEqual(format_price(0.000034), "0.000034")
        self.assertEqual(format_price(0.0636), "0.0636")
        self.assertEqual(format_price(0.06347157), "0.06347")
        self.assertEqual(format_price(0.00000521), "0.00000521")

    def test_tiny_price_scientific(self):
        self.assertEqual(format_price(1.2e-9), "1.200e-09")

    def test_missing_price(self):
        self.assertEqual(format_price(None), "n/a")


if __name__ == "__main__":
    unittest.main()
