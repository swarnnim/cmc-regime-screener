"""Market-regime classifier built on CoinMarketCap global metrics.

The classifier is a transparent rule table over three inputs from
``/v1/global-metrics/quotes/latest``:

1. **Total market-cap 24h change** (``total_market_cap_yesterday_percentage_change``)
   — the market's own momentum.
2. **BTC dominance** (``btc_dominance``) and its 24h change — capital
   rotating into BTC signals defence; dominance falling while the market
   rises signals broadening risk appetite.
3. **Stablecoin share of market cap** (``stablecoin_market_cap /
   total_market_cap``) — a rising stablecoin share means capital is
   parked, not deployed.

Rule table (each signal votes; the majority decides, ties break toward
Neutral):

===================  ======================  =====================
Signal               Risk-On vote            Risk-Off vote
===================  ======================  =====================
Mcap 24h change      >= +2.0%                <= -2.0%
BTC dom 24h change   <= -0.3 pts (broadening) >= +0.5 pts (flight to BTC)
Stablecoin share     < 12%                   > 16%
===================  ======================  =====================

Anything between the bands votes Neutral. The verdict is Risk-On only
with at least two Risk-On votes and no Risk-Off vote (and symmetrically
for Risk-Off); otherwise Neutral. This is a descriptive market-state
label for screening context — not a trading signal and not financial
advice.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

RISK_ON = "Risk-On"
NEUTRAL = "Neutral"
RISK_OFF = "Risk-Off"

# Rule-table thresholds (single place to tune; tests pin them).
MCAP_RISK_ON_PCT = 2.0
MCAP_RISK_OFF_PCT = -2.0
BTC_DOM_RISK_ON_PTS = -0.3   # dominance falling = broadening
BTC_DOM_RISK_OFF_PTS = 0.5   # dominance rising fast = flight to BTC
STABLE_SHARE_RISK_ON = 0.12
STABLE_SHARE_RISK_OFF = 0.16


@dataclass
class RegimeReport:
    regime: str
    votes: dict           # signal name -> RISK_ON / NEUTRAL / RISK_OFF
    inputs: dict          # extracted numeric inputs
    confidence: str       # "high" | "medium" | "low"
    notes: list

    def summary_lines(self) -> list:
        lines = [f"Regime: {self.regime} (confidence: {self.confidence})"]
        for name, vote in self.votes.items():
            lines.append(f"  - {name}: {vote}")
        lines.extend(f"  * {note}" for note in self.notes)
        return lines


def extract_inputs(global_data: dict) -> dict:
    """Pull the classifier inputs out of a global-metrics payload."""
    usd = ((global_data or {}).get("quote") or {}).get("USD") or {}
    total_mcap = usd.get("total_market_cap")
    stable_mcap = usd.get("stablecoin_market_cap")
    stable_share = None
    if total_mcap and stable_mcap is not None and total_mcap > 0:
        stable_share = stable_mcap / total_mcap
    return {
        "total_market_cap_usd": total_mcap,
        "mcap_24h_change_pct": usd.get("total_market_cap_yesterday_percentage_change"),
        "btc_dominance_pct": (global_data or {}).get("btc_dominance"),
        "btc_dominance_24h_change_pts": (global_data or {}).get(
            "btc_dominance_24h_percentage_change"),
        "stablecoin_share": stable_share,
        "active_cryptocurrencies": (global_data or {}).get("active_cryptocurrencies"),
    }


def _vote_mcap(pct: Optional[float]) -> str:
    if pct is None:
        return NEUTRAL
    if pct >= MCAP_RISK_ON_PCT:
        return RISK_ON
    if pct <= MCAP_RISK_OFF_PCT:
        return RISK_OFF
    return NEUTRAL


def _vote_btc_dominance(change_pts: Optional[float]) -> str:
    if change_pts is None:
        return NEUTRAL
    if change_pts <= BTC_DOM_RISK_ON_PTS:
        return RISK_ON
    if change_pts >= BTC_DOM_RISK_OFF_PTS:
        return RISK_OFF
    return NEUTRAL


def _vote_stablecoin_share(share: Optional[float]) -> str:
    if share is None:
        return NEUTRAL
    if share < STABLE_SHARE_RISK_ON:
        return RISK_ON
    if share > STABLE_SHARE_RISK_OFF:
        return RISK_OFF
    return NEUTRAL


def classify(inputs: dict) -> RegimeReport:
    """Classify a regime from extracted inputs (pure function)."""
    votes = {
        "market-cap 24h change": _vote_mcap(inputs.get("mcap_24h_change_pct")),
        "BTC dominance 24h change": _vote_btc_dominance(
            inputs.get("btc_dominance_24h_change_pts")),
        "stablecoin share": _vote_stablecoin_share(inputs.get("stablecoin_share")),
    }
    on = sum(1 for v in votes.values() if v == RISK_ON)
    off = sum(1 for v in votes.values() if v == RISK_OFF)

    notes = []
    if on >= 2 and off == 0:
        regime = RISK_ON
    elif off >= 2 and on == 0:
        regime = RISK_OFF
    else:
        regime = NEUTRAL
        if on and off:
            notes.append("Signals conflict — no directional majority.")

    # Confidence: unanimity is high; a 2-0 majority medium; anything else low.
    if on == 3 or off == 3:
        confidence = "high"
    elif (on == 2 and off == 0) or (off == 2 and on == 0):
        confidence = "medium"
    else:
        confidence = "low"

    missing = [k for k, v in inputs.items()
               if v is None and k in ("mcap_24h_change_pct",
                                      "btc_dominance_24h_change_pts",
                                      "stablecoin_share")]
    if missing:
        notes.append(f"Missing inputs treated as Neutral: {', '.join(missing)}.")
        if confidence == "high":
            confidence = "medium"
    notes.append("Descriptive market-state label only — not financial advice.")
    return RegimeReport(regime=regime, votes=votes, inputs=inputs,
                        confidence=confidence, notes=notes)


def classify_global_metrics(global_data: dict) -> RegimeReport:
    """Classify directly from a /v1/global-metrics/quotes/latest payload."""
    return classify(extract_inputs(global_data))
