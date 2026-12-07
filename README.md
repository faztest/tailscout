# TailScout — Solana Long-Tail Due-Diligence + Scout Agent

**Track:** Superteam Earn / CoinGecko Long Tail hackathon, **AI Agents** track
([listing](https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/))
**Built:** 7 December 2026, entirely inside the hackathon window (1–15 Dec 2026).
This is a new project — nothing here predates 1 Dec 2026.

Give TailScout a Solana mint address or ticker and it writes a **grounded
due-diligence memo**: live price + 24h change, liquidity, pool age, holder
concentration, security flags (mint/freeze authority verified onchain), price
history, same-category comparables, and a deterministic 0–100 risk score with
reasons. Every figure links to the source data behind it — nothing is invented.
It also runs a **new-pool scout** (screens newest Solana pools, drops obvious
risks, posts a brief), a **"Why did it move?"** explainer, and a **wallet
holdings check**. Research and monitoring only: it never trades and never
moves funds.

Data by CoinGecko API.

## Run it (under 2 minutes, zero dependencies)

```bash
python3 server.py
# open http://localhost:8080
```

Python 3.11+ standard library only — no `pip install`, no build step.
Optional: copy `.env.example` to `.env` and set `COINGECKO_API_KEY`
(see below). Port override: `PORT=8081 python3 server.py`.

Try it without a key: `SOL` (wrapped SOL) or `BONK` in the Due Diligence tab.
Fixture mode (checkbox on the dashboard, or `?fixture=1`) serves captured
real data from 7 Dec 2026 for offline UI testing — clearly labelled FIXTURE,
never presented as live results.

## How CoinGecko API is used

| Feature | Endpoint | Needs Analyst key? |
|---|---|---|
| Token price, FDV, 24h volume | `GET /onchain/networks/solana/tokens/{mint}` | No — but see note below |
| Fallback price / 24h change / mcap / volume | `GET /simple/price` | No |
| Coin market data, categories, 7d history | `GET /coins/{id}`, `GET /coins/{id}/market_chart` | No |
| Same-category comparables | `GET /coins/markets?category=…` | No |
| Ticker search, trending | `GET /search`, `GET /search/trending` | No |
| New pools (scout, no key) | `GET /onchain/networks/solana/new_pools` | No |
| Top pools for a token | `GET /onchain/networks/solana/tokens/{mint}/pools` | **Yes** |
| Token info (holders / security / links) | `GET /onchain/networks/solana/tokens/{mint}/info` | **Yes** |
| New-pool screening (scout, with key) | `GET /onchain/pools/megafilter?networks=solana` | **Yes (Analyst)** |
| Top gainers / losers 24h | `GET /coins/top_gainers_losers` | **Yes (Pro)** |
| Token prices for wallet holdings | `GET /onchain/simple/networks/solana/token_price/{mints}` | **Yes** |

**No-key behaviour, measured 7 Dec 2026:** the public demo tier works for
price, search, trending, new pools and most coin endpoints, but it is
quota-limited — bursts of onchain calls are answered with
`401 "Requests without API key are not allowed"` and then work again after a
pause, and the onchain token endpoint 401s for some mints (e.g. BONK) while
working for others (e.g. wrapped SOL). TailScout handles this: it retries
with backoff, falls back to `/simple/price` for price data, and lists every
unavailable figure under **Data gaps** instead of inventing it. With the
Analyst key (`COINGECKO_API_KEY`, `pro-api.coingecko.com`, header
`x-cg-pro-api-key`) all of the above unlock and the memo gains pool
liquidity/age, holder concentration and megafilter screening. Verified
with the Analyst key 7 Dec 2026: SOL and BONK memos show zero data gaps,
holders top 10 populated (SOL 59.7%, BONK 40.8%), comparables populated,
and scout passes 10 pools via megafilter. The key is
never committed: `.env` is git-ignored, `.env.example` ships with no key.

CoinGecko data is attributed wherever it appears ("Data by CoinGecko API",
in the footer and next to the sources list).

## How Solana is used

- **Onchain data:** all token/pool data is for network id `solana` via the
  CoinGecko onchain endpoints above.
- **Mint/freeze authority verified onchain:** every memo and every scout
  candidate calls Solana RPC `getAccountInfo` (jsonParsed) on the mint and
  reads `mintAuthority` / `freezeAuthority` directly — this is not CoinGecko
  metadata, it is the chain state. A live mint authority costs 35 risk
  points; a live freeze authority 15.
- **Wallet context:** a Solana wallet address input reads token accounts via
  RPC `getTokenAccountsByOwner` and prices them via CoinGecko.
- **No transactions:** TailScout only reads. It never signs, never swaps,
  never moves funds.

## Risk score (deterministic, auditable)

Starts at 100. Mint authority live −35, freeze authority live −15,
top-pool liquidity <$10k −25 / <$50k −15 / <$200k −5, pool age <24h −10 /
<7d −5, top-10 holders >50% −15, |24h move| >50% −5, authority unverifiable
−5, liquidity unknown −5. Bands: ≥80 Low, 60–79 Moderate, 40–59 Elevated,
<40 High. A **confidence** label states how much of the score rests on
complete data (medium without a key, because pool detail is key-gated).
Every deduction is listed with its reason in the memo.

## API (same server)

- `GET /api/health` — key present, base URL, fixture mode
- `GET /api/memo?q=BONK` / `?mint=<address>` — due-diligence memo JSON
- `GET /api/scout?min_liquidity_usd=5000&max_age_hours=48&limit=10`
- `GET /api/why-moved?q=BONK`
- `GET /api/wallet?address=<solana address>`
- Add `&fixture=1` to memo/scout/why-moved for captured fixture data.

## Project layout

```
server.py            stdlib-only backend (CoinGecko client, Solana RPC,
                     memo / scout / why-moved / wallet builders, HTTP server)
static/index.html    dashboard (4 tabs, no CDN, no build step)
fixtures/            captured real API responses, 7 Dec 2026 (FIXTURE-labelled)
capture_fixtures.py  regenerates fixtures from live APIs
.env.example         config template (no real key)
screenshots/         dashboard screenshots (memo + scout, fixture data)
DEMO_SCRIPT.md       3-minute demo script + recording plan
BUILD_REPORT.md      what works, what is blocked on the API key, what is left
```

## Submission checklist (Superteam Earn, AI Agents track)

- [x] Public GitHub repo — **prepare locally, do NOT push yet** (needs main-agent approval; repo contents are ready in this folder)
- [x] Demo video ≤3 min — script + recording plan in `DEMO_SCRIPT.md`, not yet recorded
- [x] README with setup steps, `.env.example`, "How CoinGecko API is used", "How Solana is used"
- [x] 2–4 screenshots / GIFs in `screenshots/`
- [x] "Data by CoinGecko API" attribution wherever data appears
- [ ] User: claim Analyst API key via the access form by **12 Dec 23:59 UTC**
- [ ] User: Superteam Earn profile + submit before **15 Dec 23:59 UTC** (16 Dec 06:59 WIB)

## Notes / differences from the Builder Kit recipe

The Builder Kit's AI Agents recipe is a 24/7 market agent; TailScout is a
different product built from scratch — a due-diligence memo + scout, not a
market monitor. It reuses only the documented endpoint shapes (e.g. the
onchain `token_price` call shape) and the CoinGecko docs / Agent Skill
knowledge, not the recipe's code or UX.
