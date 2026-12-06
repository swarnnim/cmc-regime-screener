"""Command-line interface for the CMC Regime Screener.

Commands:
  regime            Live market-regime report from global metrics.
  screen            Ranked momentum shortlist from listings.
  quote BTC ETH     Watchlist quotes by symbol.
  evidence          Run every named endpoint live and write a dated
                    evidence JSON + markdown summary (real API-call proof;
                    never includes any API key).
  serve             Start the local dashboard (see web.py).

Run keyless (no setup):
  python3 -m cmc_regime_screener.cli regime

Run keyed (Free Basic plan):
  CMC_API_KEY=... python3 -m cmc_regime_screener.cli regime
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .cmc_client import (CMCClient, CMCError, ENDPOINTS_USED, best_by_symbol,
                         usd_quote)
from .regime import classify_global_metrics
from .screener import (format_asset_row, format_price, liquid_momentum,
                       parse_listings, top_movers)

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_WATCHLIST = ["BTC", "ETH", "SOL"]


def now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def _money(value) -> str:
    return f"${value:,.0f}" if isinstance(value, (int, float)) else "n/a"


def _is_rate_limit(exc: CMCError) -> bool:
    """True only for genuine rate-limit failures (never for 4xx validation).

    CMC signals limits via HTTP 429, error codes 1008-1011 (minute/daily/
    monthly/IP limits), or the keyless message "You've reached the limit
    for anonymous access". A bare "limit" substring would also match
    validation errors like "Invalid value for limit", which must not retry.
    """
    if exc.http_status == 429 or exc.error_code in (1008, 1009, 1010, 1011):
        return True
    text = str(exc).lower()
    return ("anonymous access" in text or "rate limit" in text
            or "too many requests" in text)


def _with_rate_limit_retry(call, attempts: int = 3, base_wait: float = 15.0,
                           sleep=None, notify=None):
    """Retry a call on CMC rate-limit errors (keyless bursts hit these).

    The keyless anonymous limit is per-minute and recovers quickly, so a
    short backoff turns a hard failure into a brief pause. ``notify`` is
    called with the wait seconds before each retry (the CLI prints it to
    stderr so the pause is never silent).
    """
    import time as _time
    sleep = sleep or _time.sleep
    last_exc = None
    for attempt in range(attempts):
        try:
            return call()
        except CMCError as exc:
            if not _is_rate_limit(exc):
                raise
            last_exc = exc
            if attempt < attempts - 1:
                wait = base_wait * (attempt + 1)
                if notify:
                    notify(wait)
                sleep(wait)
    raise last_exc


def _retry_notice(wait: float) -> None:
    print(f"CoinMarketCap rate limit hit — retrying in {wait:.0f}s "
          f"(keyless anonymous limit; a free Basic key avoids this)…",
          file=sys.stderr)


# ---------------------------------------------------------------- commands

def cmd_regime(client: CMCClient, args) -> int:
    result = _with_rate_limit_retry(client.global_metrics, notify=_retry_notice)
    report = classify_global_metrics(result.data)
    print(f"CMC Regime Screener — market regime  ({now_ist()}, {client.mode} mode)")
    print(f"Endpoint: {result.endpoint}  |  credit_count: {result.credit_count}")
    inputs = report.inputs
    print(f"Total market cap: {_money(inputs.get('total_market_cap_usd'))} "
          f"(24h {inputs.get('mcap_24h_change_pct'):+.2f}%)"
          if inputs.get("mcap_24h_change_pct") is not None else
          f"Total market cap: {_money(inputs.get('total_market_cap_usd'))}")
    print(f"BTC dominance: {inputs.get('btc_dominance_pct'):.2f}% "
          f"(24h {inputs.get('btc_dominance_24h_change_pts'):+.2f} pts)"
          if inputs.get("btc_dominance_pct") is not None else "BTC dominance: n/a")
    share = inputs.get("stablecoin_share")
    print(f"Stablecoin share of market cap: {share:.1%}" if share is not None
          else "Stablecoin share: n/a")
    for line in report.summary_lines():
        print(line)
    return 0


def cmd_screen(client: CMCClient, args) -> int:
    result = _with_rate_limit_retry(
        lambda: client.listings(limit=args.limit), notify=_retry_notice)
    assets = parse_listings(result.data)
    filters = {"min_mcap": args.min_mcap,
               "min_volume_24h": args.min_volume,
               "min_liquidity_ratio": args.min_ratio}
    movers = top_movers(assets, top=args.top, **filters)
    momentum = liquid_momentum(assets, top=args.top, **filters)
    print(f"CMC Regime Screener — momentum screen  ({now_ist()}, {client.mode} mode)")
    print(f"Endpoint: {result.endpoint}  |  credit_count: {result.credit_count}  |  "
          f"{len(assets)} listings parsed, {movers['pool_size']} pass filters "
          f"(mcap >= {_money(args.min_mcap)}, vol24h >= {_money(args.min_volume)}, "
          f"vol/mcap >= {args.min_ratio}, stablecoins excluded)")
    print(f"\nTop {args.top} gainers (24h):")
    for asset in movers["gainers_24h"]:
        print("  " + format_asset_row(asset))
    print(f"\nTop {args.top} losers (24h):")
    for asset in movers["losers_24h"]:
        print("  " + format_asset_row(asset))
    print(f"\nLiquid momentum shortlist (24h>0 AND 7d>0, ranked by 24h):")
    for asset in momentum:
        print("  " + format_asset_row(asset))
    if not momentum:
        print("  (none — no filter-passing asset is positive on both horizons)")
    print("\nScreening context only — not financial advice.")
    return 0


def _pct(value) -> str:
    return f"{value:+.2f}%" if isinstance(value, (int, float)) else "n/a"


def cmd_quote(client: CMCClient, args) -> int:
    symbols = args.symbols or DEFAULT_WATCHLIST
    result = _with_rate_limit_retry(
        lambda: client.quotes(symbols), notify=_retry_notice)
    print(f"Watchlist quotes  ({now_ist()}, {client.mode} mode)")
    print(f"Endpoint: {result.endpoint}  |  credit_count: {result.credit_count}")
    by_symbol = best_by_symbol(result.data)
    for symbol in symbols:
        entry = by_symbol.get(symbol.upper())
        if not entry:
            print(f"  {symbol.upper():<8} not returned by the API")
            continue
        q = usd_quote(entry)
        print(f"  {symbol.upper():<8} ${format_price(q.get('price')):>14}  "
              f"24h {_pct(q.get('percent_change_24h')):>8}  "
              f"7d {_pct(q.get('percent_change_7d')):>8}  "
              f"mcap {_money(q.get('market_cap'))}")
    return 0


# ---------------------------------------------------------------- evidence

def build_evidence(client: CMCClient) -> dict:
    """Run every named endpoint once and collect proof-of-call facts.

    The returned dict contains endpoint, IST timestamp, HTTP status,
    credit_count and a small sample of real fields per call. It never
    contains any API key (the key is only ever sent as a header).
    """
    stamp = now_ist()
    calls = []

    def record(result, sample):
        calls.append({
            "endpoint": result.endpoint,
            "request_url": result.request_url,
            "http_status": result.http_status,
            "credit_count": result.credit_count,
            "status_timestamp_utc": result.status_timestamp,
            "sample": sample,
        })

    gm = _with_rate_limit_retry(client.global_metrics)
    report = classify_global_metrics(gm.data)
    record(gm, {
        "btc_dominance_pct": report.inputs.get("btc_dominance_pct"),
        "total_market_cap_usd": report.inputs.get("total_market_cap_usd"),
        "mcap_24h_change_pct": report.inputs.get("mcap_24h_change_pct"),
        "regime_verdict": report.regime,
    })

    listings = _with_rate_limit_retry(lambda: client.listings(limit=250))
    assets = parse_listings(listings.data)
    top = assets[0] if assets else None
    record(listings, {
        "assets_returned": len(assets),
        "rank_1_symbol": top.symbol if top else None,
        "rank_1_price_usd": top.price_usd if top else None,
    })

    quotes = _with_rate_limit_retry(lambda: client.quotes(["BTC", "ETH"]))
    btc_entry = best_by_symbol(quotes.data).get("BTC")
    btc_price = usd_quote(btc_entry).get("price") if btc_entry else None
    record(quotes, {"symbols_requested": ["BTC", "ETH"], "btc_price_usd": btc_price})

    cmap = _with_rate_limit_retry(lambda: client.map(limit=5))
    first = (cmap.data or [{}])[0] if isinstance(cmap.data, list) else {}
    record(cmap, {"first_symbol": first.get("symbol"), "first_id": first.get("id")})

    total_credits = sum(c["credit_count"] or 0 for c in calls)
    return {
        "generated_at_ist": stamp,
        "mode": client.mode,
        "base_url": client.base,
        "endpoints_used": ENDPOINTS_USED,
        "calls": calls,
        "total_credit_count": total_credits,
        "note": "Real live calls. No API key is stored in this file.",
    }


def evidence_markdown(evidence: dict) -> str:
    lines = [
        "# CMC Regime Screener — live API evidence",
        "",
        f"- Generated: **{evidence['generated_at_ist']}**",
        f"- Mode: **{evidence['mode']}** (base `{evidence['base_url']}`)",
        f"- Total credit_count across calls: **{evidence['total_credit_count']}**",
        "",
        "| Endpoint | HTTP | credit_count | Sample (real fields) |",
        "|---|---|---|---|",
    ]
    def _sample_value(value):
        # Markdown is for humans: 6 significant figures. JSON keeps raw values.
        return f"{value:.6g}" if isinstance(value, float) else str(value)

    for call in evidence["calls"]:
        sample = ", ".join(f"{k}={_sample_value(v)}"
                           for k, v in call["sample"].items())
        lines.append(f"| `{call['endpoint']}` | {call['http_status']} | "
                     f"{call['credit_count']} | {sample} |")
    lines += ["", "No API key appears in this file; keyed mode sends the key "
              "only as the `X-CMC_PRO_API_KEY` header.", ""]
    return "\n".join(lines)


def cmd_evidence(client: CMCClient, args) -> int:
    evidence = build_evidence(client)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).strftime("%Y%m%d-%H%M%S")
    json_path = out_dir / f"evidence-{stamp}.json"
    md_path = out_dir / f"evidence-{stamp}.md"
    json_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    md_path.write_text(evidence_markdown(evidence), encoding="utf-8")
    print(f"Evidence written ({evidence['mode']} mode, {evidence['generated_at_ist']}):")
    print(f"  {json_path}")
    print(f"  {md_path}")
    for call in evidence["calls"]:
        print(f"  {call['endpoint']} -> HTTP {call['http_status']}, "
              f"credit_count {call['credit_count']}")
    print(f"  Total credit_count: {evidence['total_credit_count']}")
    return 0


def cmd_serve(client: CMCClient, args) -> int:
    from .web import serve
    serve(client, host="127.0.0.1", port=8766)
    return 0


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="cmc-regime-screener",
        description="Market-regime + momentum screening on the CoinMarketCap API.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("regime", help="live market-regime report")

    p_screen = sub.add_parser("screen", help="ranked momentum shortlist")
    p_screen.add_argument("--top", type=int, default=10,
                          help="rows per list (default 10)")
    p_screen.add_argument("--min-mcap", type=float, default=100_000_000,
                          help="minimum market cap in USD (default $100M)")
    p_screen.add_argument("--min-volume", type=float, default=10_000_000,
                          help="minimum 24h volume in USD (default $10M)")
    p_screen.add_argument("--min-ratio", type=float, default=0.02,
                          help="minimum 24h volume / market cap (default 0.02)")
    p_screen.add_argument("--limit", type=int, default=250,
                          help="listings to fetch, 1-5000 (default 250; "
                               "1 credit per 250)")

    p_quote = sub.add_parser("quote", help="watchlist quotes")
    p_quote.add_argument("symbols", nargs="*", help="e.g. BTC ETH SOL")

    p_evidence = sub.add_parser("evidence", help="write live API-call evidence")
    p_evidence.add_argument("--out", default="evidence")

    sub.add_parser("serve", help="local dashboard at 127.0.0.1:8766")

    args = parser.parse_args(argv)
    if args.command == "screen":
        if args.top < 1:
            parser.error("--top must be at least 1")
        if not 1 <= args.limit <= 5000:
            parser.error("--limit must be between 1 and 5000")
        if args.min_mcap < 0 or args.min_volume < 0 or args.min_ratio < 0:
            parser.error("filter minimums cannot be negative")
    client = CMCClient()
    handlers = {"regime": cmd_regime, "screen": cmd_screen, "quote": cmd_quote,
                "evidence": cmd_evidence, "serve": cmd_serve}
    try:
        return handlers[args.command](client, args)
    except CMCError as exc:
        print(f"CoinMarketCap API error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
