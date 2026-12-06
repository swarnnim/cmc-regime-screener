# Build with CMC: API Hackathon Round 2 — DoraHacks submission (paste-ready)

Prepared 7 Dec 2026. Submissions close Thu 10 Dec 2026 05:29 IST.
Submit only after: DoraHacks registration verified + CMC account created
(email on DoraHacks must match the CMC account email: samrock9589@gmail.com).

## Project name

CMC Regime Screener

## Tagline / one-liner

Regime first, then the shortlist: a market-regime verdict plus a
liquidity-filtered momentum screener, powered live by the CoinMarketCap API.

## Description

Most screeners rank coins without asking what kind of market they are in.
CMC Regime Screener answers the regime question first, then screens inside it.

**Market-regime classifier** — reads BTC dominance, total market-cap 24h
change, and stablecoin share from CoinMarketCap global metrics and votes
Risk-On / Neutral / Risk-Off with a documented rule table and a confidence
label. Conflicting signals are reported as Neutral (low confidence) instead
of being forced into a directional call.

**Momentum screener** — parses the top 250 listings, applies liquidity
filters (24h volume floor and volume/market-cap ratio), and ranks gainers,
losers, and a liquid-momentum shortlist. Sub-cent prices render at 4
significant figures, never as $0.0000.

**Dual-mode CMC client** — runs keyless against CoinMarketCap's public API
by default, and keyed (CMC_API_KEY) against the Pro API with identical
outputs. Every command retries rate limits with backoff, so a live demo
never dies mid-run.

**Evidence by design** — the `evidence` command captures each real API call
(endpoint, request URL, HTTP status, credit_count, timestamp IST/UTC, sample
values) into dated JSON + Markdown proof files. Two live evidence runs are
committed in the repo (6 and 7 Dec 2026), all four endpoints HTTP 200.

**Surfaces** — CLI (`regime`, `screen`, `quote`, `evidence`) and a web
dashboard with a 60-second cache and snapshot fallback. Python 3.10+
standard library only, zero cost, 64 unit tests.

Not financial advice — a data tool that shows its work.

## CoinMarketCap API endpoints used

- `/v1/global-metrics/quotes/latest` — regime inputs: BTC dominance, total
  market cap + 24h change, stablecoin share.
- `/v3/cryptocurrency/listings/latest` — top-250 listings for the screener.
- `/v3/cryptocurrency/quotes/latest` — spot quotes (BTC/ETH/SOL default).
- `/v1/cryptocurrency/map` — symbol → CMC id resolution.

Keyless base: `https://pro-api.coinmarketcap.com/public-api`. Keyed mode
uses the same paths on the Pro API with the key sent as a header (never in
the URL). Credit cost at these sizes: 1 credit per endpoint call, verified
against live `credit_count` responses.

## Links

- GitHub repo (public): https://github.com/swarnnim/cmc-regime-screener
- Demo video (99s, in repo): https://github.com/swarnnim/cmc-regime-screener/blob/main/demo/cmc-regime-screener-demo.mp4
- X post (#BuildwithCMC, demo attached): https://x.com/sam10thousand/status/2129704926632968422
- API-call evidence: https://github.com/swarnnim/cmc-regime-screener/tree/main/evidence

## Track

**Markets and Trading Tools** — the track description names screeners,
scanners, and portfolio tools; a regime classifier + momentum screener is
exactly that. (Other tracks: AI Agents and Automation, Data and
Visualisation, Real World Assets.)

## What the API made possible — and where it got in the way

*(Required note, paste into the submission form.)*

CoinMarketCap's keyless public API made this build possible at zero cost:
real global metrics, listings, and quotes with no key meant the regime
classifier and screener could be developed and evidenced against live
production data from the first commit — every number in the demo and the
evidence files is a real API response, not a fixture. The credit_count
field on every response also made the cost of each call auditable, which
shaped the design (one listings call feeds the whole screen; the dashboard
caches for 60 seconds).

Where it got in the way: the anonymous keyless rate limit is tight enough
that a four-command demo run hits it mid-flow. The fix became a feature —
every command now retries rate limits with backoff and precise error
detection (validation errors never retry), and the keyed mode
(CMC_API_KEY, same paths, header auth) removes the limit entirely for
production use. Sub-cent token prices also needed care: naive 4-decimal
formatting renders real assets as $0.0000, so prices print at 4
significant figures at any magnitude.

## Team

Solo — Swarnnim Agnihotri (PDEU, Diploma in Computer Engineering).

## Post-submission X follow-up (required: X post must link the DoraHacks submission)

The hackathon requires the X post to link the DoraHacks submission. The
7 Dec post links the repo; after submitting, post this follow-up (replace
<DORAHACKS URL>, recount — URL counts as 23 weighted chars):

Submitted: CMC Regime Screener #BuildwithCMC
Regime verdict + liquid-momentum shortlist on live CoinMarketCap data.
DoraHacks: <DORAHACKS URL>
Repo: https://github.com/swarnnim/cmc-regime-screener
Demo video in the post above.

## Submission checklist

Order matters (verified on the official page 7 Dec 2026): DoraHacks
registration asks for the email on the CoinMarketCap account and it must
match — so the CMC account comes first, then registration, then submission.

- [ ] CoinMarketCap free account created (samrock9589@gmail.com); API key exists
- [ ] DoraHacks registration completed with the CMC account email
- [x] Public GitHub repo live (30 files, MIT)
- [x] Demo video recorded (99.2s, live keyless captures, 7 Dec 2026)
- [x] X post published with #BuildwithCMC + demo attached (7 Dec 2026 03:59 IST)
- [x] Endpoints named (README, X post, this file)
- [x] Real API-call evidence committed (evidence/ — 6 + 7 Dec runs, all HTTP 200)
- [x] Track chosen: Markets and Trading Tools
- [x] "What the API made possible" note written (above)
- [ ] DoraHacks project submitted before Thu 10 Dec 2026 05:29 IST
- [ ] X follow-up post linking the DoraHacks submission
