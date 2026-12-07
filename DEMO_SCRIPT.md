# TailScout demo video — 3-minute script + recording plan

Target: ≤3:00, one continuous screen recording, no facecam needed.
Record with the Analyst key set if available; otherwise use fixture mode and
say so on screen (the FIXTURE banner is visible — do not hide it, do not
present fixture numbers as live).

## Setup before recording

1. `cp .env.example .env` and put the Analyst key in (if claimed).
2. `python3 server.py` → http://localhost:8080
3. Browser window 1280×800, dashboard open on the Due Diligence tab.
4. Optional: pre-warm the cache with one BONK memo run so the recorded run
   is fast (public tier is rate-limited; the key path has no such issue).

## Script (timestamps are cumulative)

**0:00–0:20 — Problem.** "New Solana tokens launch every minute. Before you
touch one, you want to know: can the dev mint more, can they freeze you, is
there enough liquidity to exit? TailScout answers that in one memo — every
number traced to its source."

**0:20–1:15 — Due-diligence memo (BONK).** Type `BONK`, run. Walk the stats:
price $0.0000019, +8% in 24h, $23.6M volume (captured 7 Dec — read the live
numbers on screen). 7-day chart. Risk 95/100 Low, confidence medium without
a key. Security table: mint authority renounced, freeze authority renounced —
verified onchain, not from a listing. Scroll to Sources: each figure links to
its CoinGecko endpoint. Point at Data gaps: pool detail and holders need the
Analyst key — the product says so instead of guessing.

**1:15–2:00 — Scout.** Switch to Scout New Pools, run with defaults
(liquidity ≥$5,000, age ≤48h). "Two passed, eighteen dropped — each drop has
a reason: thin liquidity, or a live mint authority checked onchain." Show one
dropped row and one passed row.

**2:00–2:30 — Why did it move?** "Why did it move?" tab, BONK: "+8% in 24
hours, volume vs liquidity, buy/sell counts, trending context — and where the
data stops, it says so instead of inventing a narrative."

**2:30–3:00 — How it works + close.** One line on the stack: "Python
standard library only — `python3 server.py`, no install. CoinGecko onchain
data drives everything; Solana RPC verifies authority onchain; nothing
trades, nothing moves funds." End card: repo link + "Data by CoinGecko API".

## Shots to capture (for README/GIFs)

- Memo BONK (already in `screenshots/dashboard-memo-bonk.png`)
- Scout brief (already in `screenshots/dashboard-scout.png`)
- Landing page (already in `screenshots/dashboard-landing.png`)
- Optional 4th: live SOL memo once the Analyst key is set (pool liquidity
  and holders visible — the key-gated columns the fixture shots lack).
