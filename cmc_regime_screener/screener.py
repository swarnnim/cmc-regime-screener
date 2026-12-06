"""Momentum screener over CoinMarketCap listings.

Pure functions over parsed ``/v3/cryptocurrency/listings/latest`` entries:

* **Filters** — minimum market cap, minimum 24h volume, and a
  volume/market-cap liquidity ratio floor (thin books are excluded even
  when their percentage moves look exciting).
* **Ranking** — by 24h and 7d percent change.
* **Shortlists** — top movers (either direction) and a "liquid momentum"
  list: assets that pass every filter AND are positive on both 24h and
  7d change, ranked by 24h change.

Stablecoins (tagged ``stablecoin`` by CMC) are excluded from momentum
lists by default — a 0.1% move in a pegged asset is not momentum.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .cmc_client import usd_quote

DEFAULT_MIN_MCAP = 100_000_000        # $100M
DEFAULT_MIN_VOLUME_24H = 10_000_000   # $10M
DEFAULT_MIN_LIQUIDITY_RATIO = 0.02    # 24h volume >= 2% of market cap


@dataclass
class Asset:
    rank: Optional[int]
    name: str
    symbol: str
    price_usd: Optional[float]
    market_cap_usd: Optional[float]
    volume_24h_usd: Optional[float]
    pct_1h: Optional[float]
    pct_24h: Optional[float]
    pct_7d: Optional[float]
    liquidity_ratio: Optional[float]
    is_stablecoin: bool


def parse_listings(data: list) -> list:
    """Parse v3 listings entries into Asset records (skips malformed rows)."""
    assets = []
    for entry in data or []:
        if not isinstance(entry, dict) or not entry.get("symbol"):
            continue
        q = usd_quote(entry)
        mcap = q.get("market_cap")
        vol = q.get("volume_24h")
        ratio = (vol / mcap) if (mcap and vol is not None and mcap > 0) else None
        tags = entry.get("tags") or []
        tag_slugs = [t.get("slug") if isinstance(t, dict) else t for t in tags]
        assets.append(Asset(
            rank=entry.get("cmc_rank"),
            name=entry.get("name") or entry.get("symbol"),
            symbol=entry.get("symbol"),
            price_usd=q.get("price"),
            market_cap_usd=mcap,
            volume_24h_usd=vol,
            pct_1h=q.get("percent_change_1h"),
            pct_24h=q.get("percent_change_24h"),
            pct_7d=q.get("percent_change_7d"),
            liquidity_ratio=ratio,
            is_stablecoin="stablecoin" in tag_slugs,
        ))
    return assets


def passes_filters(asset: Asset, min_mcap: float = DEFAULT_MIN_MCAP,
                   min_volume_24h: float = DEFAULT_MIN_VOLUME_24H,
                   min_liquidity_ratio: float = DEFAULT_MIN_LIQUIDITY_RATIO,
                   exclude_stablecoins: bool = True) -> bool:
    if exclude_stablecoins and asset.is_stablecoin:
        return False
    if asset.market_cap_usd is None or asset.market_cap_usd < min_mcap:
        return False
    if asset.volume_24h_usd is None or asset.volume_24h_usd < min_volume_24h:
        return False
    if asset.liquidity_ratio is None or asset.liquidity_ratio < min_liquidity_ratio:
        return False
    return True


def _ranked(assets: list, key) -> list:
    usable = [a for a in assets if key(a) is not None]
    return sorted(usable, key=key, reverse=True)


def top_movers(assets: list, top: int = 10, **filter_kwargs) -> dict:
    """Biggest 24h gainers and losers among filter-passing assets.

    Losers are drawn from the tail *after* the gainers are removed, so an
    asset never appears in both lists when the pool is smaller than
    ``2 * top``.
    """
    pool = [a for a in assets if passes_filters(a, **filter_kwargs)]
    by_24h = _ranked(pool, lambda a: a.pct_24h)
    gainers = by_24h[:top]
    rest = by_24h[top:]
    losers = list(reversed(rest[-top:])) if rest else []
    return {
        "gainers_24h": gainers,
        "losers_24h": losers,
        "pool_size": len(pool),
    }


def liquid_momentum(assets: list, top: int = 10, **filter_kwargs) -> list:
    """Filter-passing assets positive on BOTH 24h and 7d, ranked by 24h."""
    pool = [a for a in assets
            if passes_filters(a, **filter_kwargs)
            and a.pct_24h is not None and a.pct_24h > 0
            and a.pct_7d is not None and a.pct_7d > 0]
    return _ranked(pool, lambda a: a.pct_24h)[:top]


def format_price(value) -> str:
    """Format a USD price with precision scaled to its magnitude.

    A fixed 4-decimal format renders sub-cent assets (e.g. XEC at
    $0.000034) as ``0.0000``; scale the decimals so every real price
    keeps significant digits.
    """
    if not isinstance(value, (int, float)):
        return "n/a"
    if value >= 1000:
        return f"{value:,.2f}"
    if value >= 1:
        return f"{value:,.4f}"
    if value >= 0.000001:
        # Four significant figures, in plain decimal notation.
        import math
        decimals = 3 - math.floor(math.log10(value))
        return f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    if value > 0:
        return f"{value:.3e}"
    return "0.0000"


def format_asset_row(asset: Asset) -> str:
    def fmt(value, spec):
        return format(value, spec) if value is not None else "n/a"
    return (
        f"#{asset.rank or '-':>4} {asset.symbol:<8} "
        f"${format_price(asset.price_usd):>14} "
        f"24h {fmt(asset.pct_24h, '+.2f'):>8}%  "
        f"7d {fmt(asset.pct_7d, '+.2f'):>8}%  "
        f"mcap ${fmt(asset.market_cap_usd, ',.0f'):>15}  "
        f"vol/mcap {fmt(asset.liquidity_ratio, '.3f')}"
    )
