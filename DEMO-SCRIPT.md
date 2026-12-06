# CMC Regime Screener — 90-second demo script

For the Build with CMC: API Hackathon Round 2 submission video.
Total target: ~90 seconds. Record the terminal (or the dashboard) full-screen.

## 0:00–0:10 — Hook (voiceover or on-screen text)

"CoinMarketCap lists thousands of coins. Before any trade idea, a retail
trader needs two answers: what regime is the market in, and which movers
are actually liquid? This tool answers both — live, from the CMC API."

## 0:10–0:35 — Regime (25s)

Run:

```bash
PYTHONPATH=. python3 -m cmc_regime_screener.cli regime
```

Point at: the endpoint line (`/v1/global-metrics/quotes/latest`,
credit_count 1), total market cap + 24h change, BTC dominance, stablecoin
share — then the verdict with its three per-signal votes.

Say: "One global-metrics call. Three transparent signals vote — market-cap
momentum, BTC-dominance rotation, stablecoin share. When they conflict,
the tool says Neutral instead of forcing a label."

## 0:35–1:00 — Screen (25s)

Run:

```bash
PYTHONPATH=. python3 -m cmc_regime_screener.cli screen --top 5
```

Point at: "250 listings parsed, N pass filters" — then the liquid
momentum shortlist.

Say: "Listings come from `/v3/cryptocurrency/listings/latest`. Thin-book
movers are filtered out by market cap, volume, and a volume-to-market-cap
liquidity floor. The shortlist keeps only assets positive on both 24
hours and 7 days."

## 1:00–1:15 — Quote (15s)

Run:

```bash
PYTHONPATH=. python3 -m cmc_regime_screener.cli quote BTC ETH SOL
```

Say: "Watchlist quotes from `/v3/cryptocurrency/quotes/latest` — resolved
to the canonical asset even when namesake tokens share a symbol."

## 1:15–1:30 — Evidence + close (15s)

Run:

```bash
PYTHONPATH=. python3 -m cmc_regime_screener.cli evidence --out evidence
```

Point at: four endpoints, HTTP 200, credit_count 1 each, total 4.

Say: "Every run can write dated evidence of the real API calls — full
request URL, timestamp, credit count. Keyless out of the box; a free
Basic key raises the limits. 64 offline tests, stdlib-only Python —
code and docs are in the repo. Not financial advice — screening context
for traders who want the regime first."

## Recording checklist

- [ ] Terminal font large enough to read at 720p.
- [ ] **Record keyed if the free Basic key exists** (`CMC_API_KEY=...`):
      50 requests/minute, no anonymous-limit pauses mid-take. The key is
      only ever an environment variable — it never appears in output.
- [ ] If recording keyless: do NOT warm up with extra runs — every call
      spends the shared anonymous minute-window. Space the four commands
      ~20–30s apart (use the voiceover beats), and know that a rate-limit
      hit now retries automatically after 15s/30s with an on-screen
      notice — keep talking over it or trim in editing.
- [ ] Optional dashboard shot: `serve`, open http://127.0.0.1:8766 —
      regime banner + shortlist in one frame (60s cache keeps refreshes
      cheap; capture time is shown on the page).
- [ ] No API key visible anywhere on screen (keyless mode needs none;
      keyed mode prints only "keyed mode").
- [ ] End card: repo URL + "Built by Swarnnim Agnihotri — #BuildwithCMC".
