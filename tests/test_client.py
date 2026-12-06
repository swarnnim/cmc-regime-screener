"""Client parsing + dual-mode tests (offline, fixture transport)."""

import json
import unittest
from pathlib import Path

from cmc_regime_screener.cmc_client import (
    CMCClient, CMCError, KEYED_BASE, KEYLESS_BASE, best_by_symbol, usd_quote)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fixture_transport(routes):
    """Transport that serves fixture bodies by endpoint suffix."""
    calls = []

    def transport(url, headers):
        calls.append((url, headers))
        for suffix, body in routes.items():
            if suffix in url:
                return 200, json.dumps(body)
        return 404, json.dumps({"status": {"error_code": 404,
                                           "error_message": "not found"}})

    transport.calls = calls
    return transport


class ClientModeTests(unittest.TestCase):
    def test_keyless_is_default(self):
        client = CMCClient(api_key=None, transport=fixture_transport({}))
        # No key passed and env unset in tests -> keyless base.
        if client.keyed:
            self.skipTest("CMC_API_KEY set in environment")
        self.assertEqual(client.base, KEYLESS_BASE)
        self.assertEqual(client.mode, "keyless")

    def test_keyed_mode_sets_header_and_base(self):
        transport = fixture_transport(
            {"/v1/global-metrics/quotes/latest": load("global_metrics_risk_on.json")})
        client = CMCClient(api_key="TESTKEY-NOT-REAL", transport=transport)
        self.assertEqual(client.base, KEYED_BASE)
        client.global_metrics()
        url, headers = transport.calls[0]
        self.assertTrue(url.startswith(KEYED_BASE + "/v1/global-metrics"))
        self.assertEqual(headers.get("X-CMC_PRO_API_KEY"), "TESTKEY-NOT-REAL")

    def test_keyless_sends_no_key_header(self):
        transport = fixture_transport(
            {"/v1/global-metrics/quotes/latest": load("global_metrics_risk_on.json")})
        client = CMCClient(api_key="", transport=transport)
        client.global_metrics()
        _, headers = transport.calls[0]
        self.assertNotIn("X-CMC_PRO_API_KEY", headers)


class ClientParsingTests(unittest.TestCase):
    def setUp(self):
        self.transport = fixture_transport({
            "/v1/global-metrics/quotes/latest": load("global_metrics_risk_on.json"),
            "/v3/cryptocurrency/listings/latest": load("listings.json"),
            "/v3/cryptocurrency/quotes/latest": load("quotes.json"),
            "/v1/cryptocurrency/map": load("map.json"),
        })
        self.client = CMCClient(api_key="", transport=self.transport)

    def test_global_metrics_surfaces_credit_count(self):
        result = self.client.global_metrics()
        self.assertEqual(result.credit_count, 1)
        self.assertEqual(result.http_status, 200)
        self.assertEqual(result.data["btc_dominance"], 48.2)

    def test_listings_returns_data_list(self):
        result = self.client.listings(limit=250)
        self.assertEqual(len(result.data), 8)
        url, _ = self.transport.calls[-1]
        self.assertIn("limit=250", url)

    def test_quotes_joins_symbols_uppercase(self):
        self.client.quotes(["btc", "eth"])
        url, _ = self.transport.calls[-1]
        self.assertIn("symbol=BTC%2CETH", url)

    def test_quotes_rejects_empty(self):
        with self.assertRaises(CMCError):
            self.client.quotes([])

    def test_map(self):
        result = self.client.map(limit=5)
        self.assertEqual(result.data[0]["symbol"], "BTC")

    def test_error_code_raises_with_message(self):
        def bad_transport(url, headers):
            return 400, json.dumps({"status": {
                "error_code": 400, "error_message": "Invalid value for limit"}})
        client = CMCClient(api_key="", transport=bad_transport)
        with self.assertRaises(CMCError) as ctx:
            client.listings()
        self.assertIn("Invalid value for limit", str(ctx.exception))
        self.assertEqual(ctx.exception.error_code, 400)

    def test_non_json_raises(self):
        client = CMCClient(api_key="", transport=lambda u, h: (502, "<html>bad</html>"))
        with self.assertRaises(CMCError):
            client.global_metrics()

    def test_usd_quote_v3_list_shape(self):
        entry = load("listings.json")["data"][0]
        self.assertEqual(usd_quote(entry)["price"], 46227.96)

    def test_best_by_symbol_picks_lowest_rank_on_collision(self):
        data = [
            {"symbol": "BTC", "cmc_rank": 1, "name": "Bitcoin"},
            {"symbol": "BTC", "cmc_rank": 9000, "name": "Namesake Token"},
            {"symbol": "ETH", "cmc_rank": None, "name": "Unranked"},
            {"symbol": "ETH", "cmc_rank": 2, "name": "Ethereum"},
        ]
        best = best_by_symbol(data)
        self.assertEqual(best["BTC"]["name"], "Bitcoin")
        self.assertEqual(best["ETH"]["name"], "Ethereum")

    def test_best_by_symbol_dict_list_shape(self):
        # v2-style shape: {symbol: [entry, ...]} must still resolve.
        data = {"BTC": [{"symbol": "BTC", "cmc_rank": 9000, "name": "Namesake"},
                        {"symbol": "BTC", "cmc_rank": 1, "name": "Bitcoin"}],
                "ETH": {"symbol": "ETH", "cmc_rank": 2, "name": "Ethereum"}}
        best = best_by_symbol(data)
        self.assertEqual(best["BTC"]["name"], "Bitcoin")
        self.assertEqual(best["ETH"]["name"], "Ethereum")

    def test_result_carries_request_url_without_key(self):
        transport = fixture_transport(
            {"/v3/cryptocurrency/listings/latest": load("listings.json")})
        client = CMCClient(api_key="TESTKEY-NOT-REAL", transport=transport)
        result = client.listings(limit=250)
        self.assertIn("limit=250", result.request_url)
        self.assertNotIn("TESTKEY-NOT-REAL", result.request_url)

    def test_usd_quote_dict_shape_and_empty(self):
        self.assertEqual(usd_quote({"quote": {"USD": {"price": 1.5}}})["price"], 1.5)
        self.assertEqual(usd_quote({"quote": []}), {})
        self.assertEqual(usd_quote({}), {})


if __name__ == "__main__":
    unittest.main()
