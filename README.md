# CMC Regime Screener

**A market-regime + momentum screening tool built on the CoinMarketCap API.**
Built by **Swarnnim Agnihotri** for *Build with CMC: API Hackathon Round 2* (DoraHacks).

Python 3.10+ standard library only — no installs, no paid services, and it
runs **keyless** out of the box via CoinMarketCap's Keyless Public API. Add
a free Basic-plan key (`CMC_API_KEY`) and the same code switches to the
keyed API automatically.

> Screening context only — not financial advice. This tool describes
> market state and ranks liquid movers; it makes no accuracy or profit
> claims and places no trades.

## The problem

Retail crypto traders drown in raw price lists. Two questions come before
any trade idea:

1. **What regime is the market in right now?** A momentum list means
   something different when capital is broadening across altcoins than
   when it is fleeing into BTC and stablecoins.
2. **Which movers are actually liquid?** The biggest percentage gainers
   are often thin-book tokens where the quoted move is not tradeable at
   any real size.

## The solution

- **Regime classifier** — a transparent rule table over CoinMarketCap
  global metrics (total market-cap 24h change, BTC-dominance 24h change,
  stablecoin share of market cap) that labels the market **Risk-On /
  Neutral / Risk-Off** with a per-signal vote breakdown and a confidence
  note. Every threshold is in one place in `regime.py` and pinned by tests.
- **Momentum screener** — ranks the top 250 listings by 24h/7d change
  after liquidity filters (market cap ≥ $100M, 24h volume ≥ $10M,
  volume/market-cap ≥ 0.02, stablecoins excluded). The headline output is
  a **liquid momentum shortlist**: assets positive on *both* 24h and 7d
  that pass every filter.
- **Watchlist quotes** — any symbols, resolved to the canonical asset
  (v3 quotes can return namesake tokens; the screener keeps the
  best-ranked match per symbol).
- **Evidence mode** — runs every named endpoint live and writes a dated
  JSON + markdown proof (endpoint, full request URL, IST timestamp,
  HTTP status, `credit_count`, CMC status timestamp, sample fields).
  Never contains an API key.
- **Local dashboard** — a stdlib web page at `127.0.0.1:8766` with the
  regime banner, movers tables and watchlist; 60-second in-memory cache
  (capture time always shown) and a clearly labelled snapshot fallback
  when the API is unreachable.

## CoinMarketCap endpoints used

| Endpoint | Used for | Credit cost |
|---|---|---|
| `/v1/global-metrics/quotes/latest` | Regime inputs: total market cap + 24h change, BTC dominance + 24h change, stablecoin market cap | 1 flat |
| `/v3/cryptocurrency/listings/latest` | Top-250 ranked listings with price, % changes, volume, market cap for screening | 1 per 250 assets |
| `/v3/cryptocurrency/quotes/latest` | Watchlist quotes by symbol (BTC, ETH, SOL, …) | 1 per 250 assets |
| `/v1/cryptocurrency/map` | Symbol/id resolution (evidence + identity checks) | 1 |

**Dual-mode client** (`cmc_client.py`):

- *Keyless (default):* `https://pro-api.coinmarketcap.com/public-api` — no
  key, no header. Rate-limited subset; anonymous bursts can hit
  "You've reached the limit for anonymous access" (observed live during
  development — see Honest limits).
- *Keyed:* set `CMC_API_KEY` and calls go to
  `https://pro-api.coinmarketcap.com` with the `X-CMC_PRO_API_KEY`
  header. Free Basic plan: 15,000 credits/month, 50 requests/minute.

Every response is checked on both HTTP status and the CMC `status` block
(`error_code`/`error_message`); `credit_count` is surfaced on every call
so usage is always visible. Rate-limit responses (HTTP 429, CMC error
codes 1008–1011, or the keyless anonymous-access message) are retried
automatically with a visible 15s/30s backoff — validation errors are
never retried.

## How to run

Keyless, one command (no setup, no key):

```bash
cd cmc-regime-screener
PYTHONPATH=. python3 -m cmc_regime_screener.cli regime
PYTHONPATH=. python3 -m cmc_regime_screener.cli screen --top 10
PYTHONPATH=. python3 -m cmc_regime_screener.cli quote BTC ETH SOL
PYTHONPATH=. python3 -m cmc_regime_screener.cli evidence --out evidence
PYTHONPATH=. python3 -m cmc_regime_screener.cli serve   # http://127.0.0.1:8766
```

Keyed (free Basic plan):

```bash
CMC_API_KEY=your-key PYTHONPATH=. python3 -m cmc_regime_screener.cli regime
```

Screen filters are tunable: `--min-mcap`, `--min-volume`, `--min-ratio`,
plus `--limit` (listings fetched, 1–5000) and `--top`.

Tests (fully offline, recorded fixtures in real CMC response shape):

```bash
PYTHONPATH=. python3 -m unittest discover -s tests -v   # 64 tests
```

## Demo walkthrough — live run, 7 Dec 2026, 02:08–02:12 IST (keyless public API)

Verbatim output from one session; the matching evidence files are
`evidence/evidence-20261207-020832.json` / `.md` (same session, values
cross-check: evidence total market cap $1,716,570,494,439, +7.05%,
BTC dominance 54.88%).

`regime`:

```
CMC Regime Screener — market regime  (2026-12-07 02:09:11 IST, keyless mode)
Endpoint: /v1/global-metrics/quotes/latest  |  credit_count: 1
Total market cap: $1,716,570,494,439 (24h +7.05%)
BTC dominance: 54.88% (24h +0.70 pts)
Stablecoin share of market cap: 15.4%
Regime: Neutral (confidence: low)
  - market-cap 24h change: Risk-On
  - BTC dominance 24h change: Risk-Off
  - stablecoin share: Neutral
  * Signals conflict — no directional majority.
  * Descriptive market-state label only — not financial advice.
```

The market cap was up 7.05% in 24h (Risk-On vote) but BTC dominance
rose +0.70 points (flight-to-BTC, Risk-Off vote) — the classifier
honestly reports the conflict instead of forcing a label.

`screen --top 5` (250 listings parsed, 105 passed the liquidity filters):

```
Liquid momentum shortlist (24h>0 AND 7d>0, ranked by 24h):
  #  74 STRK     $       0.06354 24h   +30.59%  7d  +115.94%  mcap $    502,355,987  vol/mcap 1.643
  # 145 XEC      $   0.000005207 24h   +25.67%  7d    +2.58%  mcap $    104,775,871  vol/mcap 0.684
  #  62 KAS      $       0.02611 24h   +21.32%  7d    +0.01%  mcap $    726,994,579  vol/mcap 0.022
  #  40 PEPE     $   0.000003505 24h   +17.07%  7d    +0.24%  mcap $  1,450,359,636  vol/mcap 0.460
  #  58 ARB      $        0.1115 24h   +11.89%  7d    +0.97%  mcap $    780,443,083  vol/mcap 0.164
```

Prices keep four significant figures at any magnitude (XEC and PEPE
above are sub-cent assets — no `$0.0000`).

`quote BTC ETH SOL`:

```
Watchlist quotes  (2026-12-07 02:12:22 IST, keyless mode)
Endpoint: /v3/cryptocurrency/quotes/latest  |  credit_count: 1
  BTC      $     46,745.40  24h   +8.21%  7d  -22.35%  mcap $940,514,013,709
  ETH      $      1,452.15  24h  +10.25%  7d  -12.66%  mcap $177,568,043,371
  SOL      $       62.2319  24h  +10.26%  7d  -13.48%  mcap $36,910,469,565
```

`evidence` writes `evidence/evidence-<timestamp>.json` + `.md` with all
four endpoints at HTTP 200 and `credit_count: 1` each (4 total), the
full request URL per call, CMC's own status timestamps, and sample
fields. Dated evidence from live sessions is committed under
`evidence/`.

## Architecture

```
cmc_regime_screener/
  cmc_client.py   dual-mode CMC client; endpoint constants; error handling
  regime.py       pure regime classifier (rule table + votes + confidence)
  screener.py     pure parsing, liquidity filters, ranking, shortlists
  cli.py          regime / screen / quote / evidence / serve commands
  web.py          stdlib dashboard at 127.0.0.1:8766 (60s cache + snapshot fallback)
tests/            64 unittests; fixtures in real CMC payload shape
evidence/         dated live API-call evidence (JSON + markdown)
```

Design choices worth noting:

- **Pure core, thin I/O.** `regime.py` and `screener.py` are pure
  functions over parsed payloads; all network access lives in
  `cmc_client.py` behind an injectable transport, which is what makes
  the offline test suite possible.
- **Symbol collisions handled.** `/v3/cryptocurrency/quotes/latest` can
  return several assets sharing one symbol; `best_by_symbol()` keeps the
  lowest `cmc_rank` (found live during development — a namesake "BTC"
  token with a $2,392 market cap initially shadowed Bitcoin).
- **Keyless quirks handled.** The public API returns `error_code` as the
  string `"0"`; the client normalises it before judging success.

## Honest limits

- **Keyless rate limits are real.** Back-to-back keyless calls hit CMC's
  anonymous-access limit ("You've reached the limit for anonymous
  access") — observed live in development and in the 7 Dec session
  above. Every command now retries rate limits automatically (15s/30s
  backoff, announced on stderr) and the dashboard caches for 60s and
  falls back to a labelled snapshot, but sustained use wants the free
  Basic key (50 requests/minute, no shared anonymous pool).
- **Credit maths (keyed):** one full `evidence` run costs 4 credits
  (1 + 1 + 1 + 1). A `regime` + `screen` refresh costs 2 credits, so the
  Basic plan's 15,000 credits/month allow ~7,500 refreshes — far beyond
  any sane screening cadence. Listings/quotes cost 1 credit per 250
  assets, so widening `--limit` to 500 costs 2.
- **The regime label is descriptive, not predictive.** It summarises
  three contemporaneous global-metrics signals with fixed thresholds;
  it has not been backtested as a trading signal and makes no return
  claims. Thresholds are documented in `regime.py` so anyone can audit
  or retune them.
- **Snapshot staleness:** the dashboard snapshot is only as fresh as the
  last successful fetch; its capture time is always displayed.

## Author

**Swarnnim Agnihotri** — built for Build with CMC: API Hackathon Round 2
(DoraHacks). MIT licensed (see `LICENSE`).
