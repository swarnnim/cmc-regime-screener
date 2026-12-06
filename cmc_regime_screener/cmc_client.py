"""Dual-mode CoinMarketCap API client (standard library only).

Two modes:

* **Keyless (default)** — CoinMarketCap's Keyless Public API at
  ``https://pro-api.coinmarketcap.com/public-api``. No key or header is
  needed; a rate-limited subset of endpoints is available.
* **Keyed** — when the ``CMC_API_KEY`` environment variable is set, calls go
  to ``https://pro-api.coinmarketcap.com`` with the ``X-CMC_PRO_API_KEY``
  header (Free Basic plan: 15,000 credits/month, 50 requests/minute).

Endpoints used (named explicitly, as the hackathon requires):

* ``/v1/global-metrics/quotes/latest`` — market-wide regime inputs
* ``/v3/cryptocurrency/listings/latest`` — ranked listings for screening
* ``/v3/cryptocurrency/quotes/latest`` — watchlist quotes by symbol
* ``/v1/cryptocurrency/map`` — symbol/id resolution

Every response is checked twice: the HTTP status and the CMC ``status``
block (``error_code`` / ``error_message``). The ``credit_count`` from the
status block is surfaced on every result so callers can budget credits.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

KEYLESS_BASE = "https://pro-api.coinmarketcap.com/public-api"
KEYED_BASE = "https://pro-api.coinmarketcap.com"
API_KEY_ENV = "CMC_API_KEY"

# Endpoint paths used by this project (single source of truth).
EP_GLOBAL_METRICS = "/v1/global-metrics/quotes/latest"
EP_LISTINGS = "/v3/cryptocurrency/listings/latest"
EP_QUOTES = "/v3/cryptocurrency/quotes/latest"
EP_MAP = "/v1/cryptocurrency/map"

ENDPOINTS_USED = [EP_GLOBAL_METRICS, EP_LISTINGS, EP_QUOTES, EP_MAP]

USER_AGENT = "cmc-regime-screener/1.0 (Build with CMC hackathon)"


class CMCError(Exception):
    """A CoinMarketCap API failure with a human-readable reason."""

    def __init__(self, message: str, *, http_status: Optional[int] = None,
                 error_code: Optional[int] = None):
        super().__init__(message)
        self.http_status = http_status
        self.error_code = error_code


@dataclass
class CMCResult:
    """One API call's outcome: payload plus the status-block facts."""

    endpoint: str
    data: Any
    credit_count: Optional[int]
    status_timestamp: Optional[str]
    http_status: int
    raw_status: dict = field(default_factory=dict)
    request_url: str = ""  # full URL incl. params; the key is a header, never here


# Transport signature: (url, headers) -> (http_status, body_text).
Transport = Callable[[str, dict], tuple]


def _urllib_transport(url: str, headers: dict) -> tuple:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise CMCError(f"Network error reaching CoinMarketCap: {exc.reason}") from exc


class CMCClient:
    """CoinMarketCap client. Keyless unless CMC_API_KEY is set (or passed)."""

    def __init__(self, api_key: Optional[str] = None,
                 transport: Optional[Transport] = None):
        if api_key is None:
            api_key = os.environ.get(API_KEY_ENV) or None
        if api_key is not None and not str(api_key).strip():
            api_key = None  # empty key means keyless
        self.api_key = api_key
        self.keyed = api_key is not None
        self.base = KEYED_BASE if self.keyed else KEYLESS_BASE
        self._transport = transport or _urllib_transport

    @property
    def mode(self) -> str:
        return "keyed" if self.keyed else "keyless"

    def _headers(self) -> dict:
        headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
        if self.keyed:
            headers["X-CMC_PRO_API_KEY"] = self.api_key
        return headers

    def get(self, endpoint: str, params: Optional[dict] = None) -> CMCResult:
        """GET one endpoint; raises CMCError on any failure."""
        url = self.base + endpoint
        if params:
            url += "?" + urllib.parse.urlencode(params)
        http_status, body = self._transport(url, self._headers())
        try:
            payload = json.loads(body)
        except (ValueError, TypeError) as exc:
            raise CMCError(
                f"{endpoint}: response was not valid JSON (HTTP {http_status})",
                http_status=http_status,
            ) from exc
        status = payload.get("status") or {}
        error_code = status.get("error_code")
        # The keyless public API returns error_code as the string "0".
        try:
            error_code = int(error_code) if error_code is not None else None
        except (TypeError, ValueError):
            pass
        if http_status != 200 or error_code not in (0, None):
            message = (status.get("error_message") or "").strip() \
                or f"HTTP {http_status} (error_code={error_code})"
            raise CMCError(
                f"{endpoint}: {message}",
                http_status=http_status,
                error_code=error_code,
            )
        return CMCResult(
            endpoint=endpoint,
            data=payload.get("data"),
            credit_count=status.get("credit_count"),
            status_timestamp=status.get("timestamp"),
            http_status=http_status,
            raw_status=status,
            request_url=url,
        )

    # -- Endpoint wrappers -------------------------------------------------

    def global_metrics(self) -> CMCResult:
        """GET /v1/global-metrics/quotes/latest (1 credit flat)."""
        return self.get(EP_GLOBAL_METRICS)

    def listings(self, limit: int = 250, convert: str = "USD") -> CMCResult:
        """GET /v3/cryptocurrency/listings/latest (1 credit per 250 assets)."""
        return self.get(EP_LISTINGS, {"limit": limit, "convert": convert})

    def quotes(self, symbols: list, convert: str = "USD") -> CMCResult:
        """GET /v3/cryptocurrency/quotes/latest (1 credit per 250 assets)."""
        joined = ",".join(s.strip().upper() for s in symbols if s.strip())
        if not joined:
            raise CMCError("quotes: no symbols given")
        return self.get(EP_QUOTES, {"symbol": joined, "convert": convert})

    def map(self, limit: int = 100) -> CMCResult:
        """GET /v1/cryptocurrency/map (1 credit)."""
        return self.get(EP_MAP, {"limit": limit})


def best_by_symbol(data) -> dict:
    """Map symbol -> entry, keeping the best-ranked asset per symbol.

    v3 quotes can return several assets sharing one symbol; the lowest
    cmc_rank is the canonical one (e.g. BTC rank 1, not a namesake token).
    """
    entries = []
    if isinstance(data, list):
        entries = [e for e in data if isinstance(e, dict)]
    elif isinstance(data, dict):
        for value in data.values():
            if isinstance(value, dict):
                entries.append(value)
            elif isinstance(value, list):
                # v2-style shape: {symbol: [entry, entry, ...]}
                entries.extend(e for e in value if isinstance(e, dict))
    best = {}
    for entry in entries:
        symbol = (entry.get("symbol") or "").upper()
        if not symbol:
            continue
        rank = entry.get("cmc_rank")
        rank = rank if isinstance(rank, int) else 10 ** 9
        if symbol not in best or rank < best[symbol][0]:
            best[symbol] = (rank, entry)
    return {symbol: entry for symbol, (_, entry) in best.items()}


def usd_quote(entry: dict) -> dict:
    """Extract the USD quote dict from a v3 listings/quotes entry.

    v3 returns ``quote`` as a list of per-currency objects; older shapes use
    a dict keyed by currency. Both are handled.
    """
    quote = entry.get("quote")
    if isinstance(quote, list):
        for item in quote:
            if isinstance(item, dict) and item.get("symbol") == "USD":
                return item
        return quote[0] if quote and isinstance(quote[0], dict) else {}
    if isinstance(quote, dict):
        usd = quote.get("USD")
        return usd if isinstance(usd, dict) else {}
    return {}
