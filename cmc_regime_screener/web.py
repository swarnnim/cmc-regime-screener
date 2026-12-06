"""Local dashboard for the CMC Regime Screener (stdlib http.server).

Serves http://127.0.0.1:8766 with a regime banner, top-movers table and
watchlist. Data is fetched live on each page load; if the API is
unreachable, the last successful snapshot is shown instead, clearly
labelled with its capture time. No external assets — one inline page.
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .cmc_client import CMCClient, CMCError, best_by_symbol, usd_quote
from .regime import RISK_OFF, RISK_ON, classify_global_metrics
from .screener import format_price, liquid_momentum, parse_listings, top_movers

IST = timezone(timedelta(hours=5, minutes=30))
SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "snapshot.json"
WATCHLIST = ["BTC", "ETH", "SOL"]
CACHE_SECONDS = 60  # one fetch serves a minute of page loads (keyless-friendly)
_cache = {"data": None, "fetched_monotonic": 0.0}


def _now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def fetch_dashboard_data(client: CMCClient) -> dict:
    """Fetch regime + movers + watchlist; raises CMCError on failure."""
    gm = client.global_metrics()
    report = classify_global_metrics(gm.data)
    listings = client.listings(limit=250)
    assets = parse_listings(listings.data)
    movers = top_movers(assets, top=10)
    momentum = liquid_momentum(assets, top=10)
    quotes = client.quotes(WATCHLIST)
    by_symbol = best_by_symbol(quotes.data)
    watchlist = []
    for symbol in WATCHLIST:
        entry = by_symbol.get(symbol)
        if entry:
            q = usd_quote(entry)
            watchlist.append({
                "symbol": entry["symbol"],
                "price_usd": q.get("price"),
                "pct_24h": q.get("percent_change_24h"),
                "pct_7d": q.get("percent_change_7d"),
            })

    def asset_dict(a):
        return {"rank": a.rank, "symbol": a.symbol, "name": a.name,
                "price_usd": a.price_usd, "pct_24h": a.pct_24h,
                "pct_7d": a.pct_7d, "market_cap_usd": a.market_cap_usd,
                "liquidity_ratio": a.liquidity_ratio}

    return {
        "captured_at_ist": _now_ist(),
        "mode": client.mode,
        "regime": report.regime,
        "confidence": report.confidence,
        "votes": report.votes,
        "inputs": report.inputs,
        "gainers": [asset_dict(a) for a in movers["gainers_24h"]],
        "losers": [asset_dict(a) for a in movers["losers_24h"]],
        "momentum": [asset_dict(a) for a in momentum],
        "watchlist": watchlist,
    }


def save_snapshot(data: dict) -> None:
    try:
        SNAPSHOT_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass  # snapshot is best-effort; the live page still renders


def load_snapshot():
    try:
        return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _fmt_pct(value) -> str:
    if not isinstance(value, (int, float)):
        return "n/a"
    cls = "up" if value >= 0 else "down"
    return f'<span class="{cls}">{value:+.2f}%</span>'


def _asset_rows(assets) -> str:
    rows = []
    for a in assets:
        mcap = a.get("market_cap_usd")
        mcap_txt = f"${mcap:,.0f}" if isinstance(mcap, (int, float)) else "n/a"
        rows.append(
            "<tr>"
            f"<td>{a.get('rank') or '-'}</td>"
            f"<td><strong>{html.escape(str(a.get('symbol')))}</strong></td>"
            f"<td>${format_price(a.get('price_usd'))}</td>"
            f"<td>{_fmt_pct(a.get('pct_24h'))}</td>"
            f"<td>{_fmt_pct(a.get('pct_7d'))}</td>"
            f"<td>{mcap_txt}</td>"
            "</tr>")
    return "\n".join(rows) or '<tr><td colspan="6">No assets.</td></tr>'


def _watchlist_rows(watchlist) -> str:
    rows = []
    for w in watchlist or []:
        rows.append(
            "<tr>"
            f"<td><strong>{html.escape(str(w.get('symbol')))}</strong></td>"
            f"<td>${format_price(w.get('price_usd'))}</td>"
            f"<td>{_fmt_pct(w.get('pct_24h'))}</td>"
            f"<td>{_fmt_pct(w.get('pct_7d'))}</td>"
            "</tr>")
    return "\n".join(rows) or '<tr><td colspan="4">No watchlist data.</td></tr>'


def _fmt_num(value, spec=".2f") -> str:
    return format(value, spec) if isinstance(value, (int, float)) else "n/a"


def render_page(data: dict, stale: bool = False) -> str:
    regime = data.get("regime", "Neutral")
    banner_cls = {RISK_ON: "risk-on", RISK_OFF: "risk-off"}.get(regime, "neutral")
    inputs = data.get("inputs") or {}
    stale_note = (
        f'<p class="stale">Live API unreachable — showing snapshot captured '
        f'{html.escape(str(data.get("captured_at_ist")))}.</p>' if stale else "")
    votes = "".join(
        f"<li>{html.escape(name)}: <strong>{html.escape(str(vote))}</strong></li>"
        for name, vote in (data.get("votes") or {}).items())
    watch_rows = _watchlist_rows(data.get("watchlist"))
    table_head = ("<tr><th>#</th><th>Symbol</th><th>Price</th><th>24h</th>"
                  "<th>7d</th><th>Market cap</th></tr>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>CMC Regime Screener</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem;background:#0f1420;color:#e8ecf4}}
h1{{font-size:1.4rem}} table{{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}}
th,td{{border-bottom:1px solid #2a3350;padding:.4rem .6rem;text-align:left}}
.banner{{padding:1rem;border-radius:.6rem;margin-bottom:1rem}}
.risk-on{{background:#12351f}} .risk-off{{background:#3d1620}} .neutral{{background:#232a3d}}
.up{{color:#4ade80}} .down{{color:#f87171}} .stale{{color:#fbbf24}}
small{{color:#9aa7c2}}
</style></head><body>
<h1>CMC Regime Screener</h1>
{stale_note}
<div class="banner {banner_cls}">
  <strong>Market regime: {html.escape(regime)}</strong>
  (confidence: {html.escape(str(data.get('confidence')))})<br>
  <small>Captured {html.escape(str(data.get('captured_at_ist')))} · {html.escape(str(data.get('mode')))} mode ·
  BTC dominance {_fmt_num(inputs.get('btc_dominance_pct'))}% · total mcap 24h {_fmt_num(inputs.get('mcap_24h_change_pct'), '+.2f')}%</small>
  <ul>{votes}</ul>
</div>
<h2>Liquid momentum shortlist</h2>
<table>{table_head}{_asset_rows(data.get('momentum') or [])}</table>
<h2>Top gainers (24h)</h2>
<table>{table_head}{_asset_rows(data.get('gainers') or [])}</table>
<h2>Top losers (24h)</h2>
<table>{table_head}{_asset_rows(data.get('losers') or [])}</table>
<h2>Watchlist</h2>
<table><tr><th>Symbol</th><th>Price</th><th>24h</th><th>7d</th></tr>{watch_rows}</table>
<p><small>Data: CoinMarketCap API (/v1/global-metrics/quotes/latest,
/v3/cryptocurrency/listings/latest, /v3/cryptocurrency/quotes/latest).
Screening context only — not financial advice.</small></p>
</body></html>"""


def _cached_dashboard_data(client: CMCClient) -> dict:
    """Dashboard data with a short in-memory cache.

    Without this, every page load costs 3 API calls and a few refreshes
    exhaust the keyless anonymous limit. The capture time is shown on the
    page, so cached data is never passed off as fresher than it is.
    """
    import time
    now = time.monotonic()
    if _cache["data"] is not None and now - _cache["fetched_monotonic"] < CACHE_SECONDS:
        return _cache["data"]
    data = fetch_dashboard_data(client)
    _cache["data"] = data
    _cache["fetched_monotonic"] = now
    save_snapshot(data)
    return data


def make_handler(client: CMCClient):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server API)
            if self.path not in ("/", "/index.html"):
                self.send_response(404)
                self.end_headers()
                return
            stale = False
            try:
                data = _cached_dashboard_data(client)
            except CMCError:
                data = load_snapshot()
                stale = True
                if data is None:
                    self.send_response(503)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(
                        b"<h1>CoinMarketCap API unreachable</h1>"
                        b"<p>No snapshot saved yet. Try again when the API responds.</p>")
                    return
            body = render_page(data, stale=stale).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # keep the console quiet
            pass

    return Handler


def serve(client: CMCClient, host: str = "127.0.0.1", port: int = 8766) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(client))
    print(f"CMC Regime Screener dashboard: http://{host}:{port}  ({client.mode} mode)")
    print("Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
