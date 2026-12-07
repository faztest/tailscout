# TailScout — build report (7 Dec 2026, ~10:15–11:00 WIB)

Entry: Superteam Earn, Long Tail: AI Agents with Coingecko Data.
Submit deadline: 15 Dec 2026 23:59 UTC / 16 Dec 06:59 WIB. Results 22 Dec.
Concept (locked): TailScout — Solana long-tail due-diligence + scout agent.
Location: `~/workspace/superteam-long-tail/ai-agents-tailscout/`

## What works (tested end-to-end, live, no API key)

- **Server**: `python3 server.py`, stdlib only, zero dependencies, runs on
  http://localhost:8080. Health endpoint OK.
- **Due-diligence memo, SOL (live)**: price $61.21 from CoinGecko onchain
  endpoint, mint/freeze authority verified via Solana RPC (both renounced),
  risk 95/100 Low with "medium" confidence, data gaps listed honestly.
- **Due-diligence memo, BONK (live)**: price $0.00000192, +8.08% 24h,
  $23.6M volume, market-cap rank 159, 29-point 7d history, same-category
  comparables — via the `/simple/price` + `/coins` fallback (see below).
- **Scout (live)**: newest Solana pools screened; fixture run passed 2,
  dropped 18, each drop with a reason (thin liquidity / live mint authority
  checked onchain).
- **Why did it move? (live)**: BONK +8.08% explained with volume/liquidity,
  buy/sell counts, trending context; refuses to invent a narrative where
  data is missing.
- **Wallet check (structural)**: RPC `getTokenAccountsByOwner` path works;
  holdings listed, pricing per-token.
- **Dashboard**: 4 tabs render correctly (screenshots verified visually:
  memo BONK + scout brief + landing). Fixture banner is prominent.
  Deep links work: `?tab=scout&fixture=1&autorun=1` (used for screenshots).

## What is blocked on the API key (Analyst plan)

Without a key these endpoints 401 and the product degrades gracefully
(shows a Data gap, never invents):
- Top pools for a token (liquidity, pool age, price changes, txns) — memo
  shows "—" for liquidity/age and risk confidence drops to medium.
- Token info (holders / security / links) — top-10 holder concentration
  unavailable, so that risk rule never fires.
- Megafilter (scout uses the public new-pools feed instead — works).
- Top gainers/losers 24h (why-moved context).
- Onchain simple token price (wallet holdings show amounts but no USD value).

With the key, all of the above unlock (code paths already written and
branched on `COINGECKO_API_KEY`; base switches to `pro-api.coingecko.com`).

## Key finding about the public tier (documented in README)

The no-key demo tier is quota-flaky, not cleanly gated: bursts of onchain
calls get `401 "Requests without API key are not allowed"`, then work again
after a pause; the onchain token endpoint 401s for BONK while working for
wrapped SOL. Mitigations built in: retry-with-backoff on 401/429 (no key
only), `/simple/price` fallback for price data, honest Data gaps. A judge
running without a key will still get a working memo; a judge with the key
gets the full one. Memo latency without a key is ~20–35s (rate spacing +
retries); with a key it should be a few seconds.

## Verified with the Analyst key — 7 Dec 2026, 18:03 WIB (keyed retest)

- CoinGecko Analyst key connected via the stored `custom.coingecko`
  connector (key never pasted in chat, never written to a file).
  `server.py` now uses the stored key through its surrogate exchange
  when no `COINGECKO_API_KEY` env var is set; a fresh clone without
  the connector falls back to the public demo API unchanged.
- Connector proof: `ping` returned `(V3) To the Moon!`; `/simple/price`
  returned SOL $62.03 (+3.56% 24h, $4.27B vol) and BONK $0.00000195
  (+9.03% 24h, $24.87M vol).
- Memo SOL: `data_gaps` empty, holders top 10 now 59.72% (was missing),
  risk 75/100 Moderate with high confidence (was 90 Low, medium),
  comparables WSTETH/WBETH/WBTC/CBBTC (was empty), top pool
  MONERO/SOL reserve $1.92B created 2026-12-06.
- Memo BONK: `data_gaps` empty, holders top 10 now 40.80%, risk
  95/100 Low with high confidence, comparables USDT/USDC/SOL/USDS,
  top pool Bonk/SOL reserve $191,482 created 2026-05-01.
- Why-moved BONK: `data_gaps` empty, top gainers now populated
  (POWER +123%, WOJAK +64%, UMXM +54%).
- Scout: megafilter path was wrong (`/onchain/networks/solana/pools/megafilter`
  404s); correct path is `/onchain/pools/megafilter?networks=solana`
  per CoinGecko docs, plus a public new-pools fallback. After the fix:
  10 passed, 0 dropped, no gaps (e.g. Blip/WBTC $65,916 at 22.7h,
  LAURA/SOL $145,828 at 10.3h, mint authority renounced on all shown).
- Two parsing bugs found by the keyed test and fixed: token-info
  holders arrive as a dict (`distribution_percentage.top_10`), not a
  list; `/coins/markets` wants a category id slug, not the display
  name, so comparables now try slugified categories in turn.
- Wallet pricing with key was not retested in this run; the wallet
  endpoint path is unchanged and was verified structurally before.

## What still needs the user (nothing I can do from here)

1. **Analyst API key — DONE 7 Dec 18:02 WIB.** Key connected via the
   secure connector (see keyed retest above). No `.env` file with a
   real key exists in the tree.
2. **Superteam Earn profile — DONE 7 Dec.** @quickraven,
   M Fajrul Falah, Based in Indonesia, skills Python / Blockchain /
   Research / Data Analytics.
   Link: https://superteam.fun/earn/t/quickraven
3. **Demo video ≤3 min** — script + recording plan in `DEMO_SCRIPT.md`.
   Now recordable with the key set (live pool/holder data on screen).
   Optional 4th screenshot: live SOL memo with key.
4. **GitHub repo (public) + submit** — repo contents are ready in this
   folder. DO NOT push / create the remote / post on X without main-agent
   approval (per task instructions).
5. **KYC if it wins** — Superteam pays winners after human claim + KYC,
   as established earlier. Nothing to do now.

## Deviations / corrections vs the brief

- **Builder Kit**: studied, not copied. TailScout is a different product
  (due-diligence memo + scout vs the recipe's 24/7 market agent); only
  endpoint shapes from the docs were reused.
- **Stack**: chose Python stdlib only over FastAPI — a judge runs it with
  one command and no `pip install`. Pinned versions are therefore N/A
  (stdlib); README says Python 3.11+.
- **Wallet test**: tested structurally with the system-program address
  (empty-holder path); pricing is key-gated, so USD values were null in
  the no-key test. The public RPC also returned odd repeated balances for
  that address — treated as untrusted, not shown anywhere in the UI.
- **No money spent, nothing submitted, no remote created, nothing posted.**
