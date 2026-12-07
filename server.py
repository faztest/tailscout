#!/usr/bin/env python3
"""
TailScout — Solana Long-Tail Due-Diligence + Scout Agent.
Superteam Earn / CoinGecko Long Tail hackathon, AI Agents track.
Built from scratch 7 Dec 2026 (hackathon window 1-15 Dec 2026).

Zero third-party dependencies: Python 3.11+ standard library only.
Run:  python3 server.py        (then open http://localhost:8080)

Config (env, see .env.example — never commit a real key):
  COINGECKO_API_KEY   Pro/Analyst key. When set, requests go to
                      pro-api.coingecko.com with x-cg-pro-api-key and unlock
                      the key-gated endpoints (pools list, token info,
                      megafilter, top gainers/losers, coin insights).
                      When unset, the public demo API (api.coingecko.com)
                      is used: token price, single-token onchain data,
                      new pools, search and trending all work without a key.
                      Locally, when no key is set and the Muse
                      custom.coingecko connector is available, the stored
                      key is used through its surrogate exchange instead
                      (never written to .env or to a file).
  SOLANA_RPC_URL      Default https://api.mainnet-beta.solana.com
  PORT                Default 8080
  TAILSCOUT_FIXTURE   1 = serve captured fixture memos (labelled FIXTURE,
                      local UI testing only — never real results)
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "static")
FIXTURE_DIR = os.path.join(HERE, "fixtures")

PORT = int(os.environ.get("PORT", "8080"))
CG_KEY = os.environ.get("COINGECKO_API_KEY", "").strip()
# Surrogate fallback: when no env key is set, use the stored
# custom.coingecko connector credential through its surrogate exchange.
# This only works on the author's machine; a fresh clone without the
# connector simply falls back to the public demo API below.
try:
    if not CG_KEY:
        import sys as _sys
        _sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import add_surrogate_to_request as _add_surrogate
        _SURROGATE = True
    else:
        _add_surrogate = None
        _SURROGATE = False
except Exception:
    _add_surrogate = None
    _SURROGATE = False
# KEYED is true when CoinGecko calls go to the Pro API, either with an
# env key or through the stored connector credential.
KEYED = bool(CG_KEY or _SURROGATE)
CG_BASE = os.environ.get(
    "COINGECKO_API_BASE",
    "https://pro-api.coingecko.com/api/v3" if (CG_KEY or _SURROGATE)
    else "https://api.coingecko.com/api/v3",
)
SOLANA_RPC = os.environ.get(
    "SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
FIXTURE_MODE = os.environ.get("TAILSCOUT_FIXTURE", "") == "1"
CACHE_TTL = int(os.environ.get("TAILSCOUT_CACHE_TTL", "60"))
# Public demo tier is heavily rate-limited; space calls out when no key.
CG_MIN_INTERVAL = 0.3 if (CG_KEY or _SURROGATE) else 1.0

WSOL = "So11111111111111111111111111111111111111112"
B58 = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

# Fallback mint -> CoinGecko coin id, used ONLY when the onchain token
# endpoint refuses the request without a key (observed Dec 2026: the
# endpoint works for some mints and 401s for others on the public tier).
# This is metadata, not data: every figure still comes from the API.
KNOWN_MINTS = {
    WSOL: "solana",
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": "bonk",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "usd-coin",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "tether",
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": "jupiter",
    "4k3Dyjzvzp8eMZWUXbBCjEvwSkfaVKKuhzvN9L5P3r4p": "raydium",
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm": "dogwifcoin",
}

_cache = {}
_cache_lock = threading.Lock()
_cg_lock = threading.Lock()
_cg_last = [0.0]


def cg_get(path, params=None):
    """GET a CoinGecko endpoint. Returns (data, error_dict_or_None).

    Results are cached for CACHE_TTL seconds. On 401/403 the caller is
    told the endpoint is key-gated so it can degrade gracefully instead
    of failing the whole memo.
    """
    qs = urllib.parse.urlencode(params or {})
    url = CG_BASE + path + ("?" + qs if qs else "")
    now = time.time()
    with _cache_lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1], None
    with _cg_lock:
        wait = CG_MIN_INTERVAL - (time.time() - _cg_last[0])
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={
            "Accept": "application/json",
            "User-Agent": "TailScout/1.0 (Superteam Long Tail hackathon)",
        })
        if CG_KEY:
            req.add_header("x-cg-pro-api-key", CG_KEY)
        elif _SURROGATE:
            _add_surrogate(req, "custom.coingecko",
                           allowed_hosts=["pro-api.coingecko.com",
                                          "api.coingecko.com"])
        # The public tier answers bursts with 401 ("without API key") and
        # then works again after a pause — retry twice with backoff.
        data, err = None, None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = json.loads(r.read().decode("utf-8"))
                err = None
                break
            except urllib.error.HTTPError as e:
                try:
                    body = json.loads(e.read().decode("utf-8"))
                    msg = body.get("status", {}).get("error_message", str(body))
                except Exception:
                    msg = f"HTTP {e.code}"
                err = {"status": e.code, "message": msg,
                       "key_gated": e.code in (401, 403)
                       or "PRO API" in msg or "API key" in msg,
                       "endpoint": path}
                if not CG_KEY and e.code in (401, 429) and attempt < 2:
                    time.sleep(5 * (attempt + 1))
                    continue
                break
            except Exception as e:  # network error / timeout
                err = {"status": 0, "message": str(e), "key_gated": False,
                       "endpoint": path}
                break
        _cg_last[0] = time.time()
    if err:
        return None, err
    with _cache_lock:
        _cache[url] = (now, data)
    return data, None


def sol_rpc(method, params):
    """One Solana JSON-RPC call. Returns (result, error_str_or_None)."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1,
                       "method": method, "params": params}).encode()
    req = urllib.request.Request(SOLANA_RPC, data=body, headers={
        "Content-Type": "application/json",
        "User-Agent": "TailScout/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return None, str(e)
    if payload.get("error"):
        return None, str(payload["error"])
    return payload.get("result"), None


def mint_authority(mint):
    """Onchain mint/freeze authority via Solana RPC. Returns dict."""
    result, err = sol_rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    if err or not result or not result.get("value"):
        return {"checked": False, "error": err or "account not found"}
    info = result["value"]["data"]["parsed"]["info"]
    return {"checked": True,
            "mint_authority": info.get("mintAuthority"),
            "freeze_authority": info.get("freezeAuthority"),
            "decimals": info.get("decimals"),
            "supply": info.get("supply"),
            "program": result["value"]["owner"]}


def source(label, endpoint, url=None):
    return {"label": label, "endpoint": endpoint,
            "url": url or ("https://docs.coingecko.com/reference" + endpoint)}


# ---------------------------------------------------------------- token data

def fetch_token_core(mint):
    """Core onchain token data (public endpoint) + top pools (key-gated)."""
    data, err = cg_get(f"/onchain/networks/solana/tokens/{mint}")
    core, gaps = {}, []
    if err:
        gaps.append({"endpoint": f"/onchain/networks/solana/tokens/{{mint}}",
                     "reason": err["message"], "key_gated": err["key_gated"]})
        return core, gaps
    a = (data or {}).get("data", {}).get("attributes", {})
    rel = (data or {}).get("data", {}).get("relationships", {})
    core = {
        "mint": mint, "name": a.get("name"), "symbol": a.get("symbol"),
        "decimals": a.get("decimals"),
        "price_usd": _f(a.get("price_usd")),
        "fdv_usd": _f(a.get("fdv_usd")),
        "market_cap_usd": _f(a.get("market_cap_usd")),
        "volume_24h_usd": _f((a.get("volume_usd") or {}).get("h24")),
        "total_supply": _f(a.get("normalized_total_supply")),
        "coingecko_coin_id": a.get("coingecko_coin_id"),
        "image_url": a.get("image_url"),
        "top_pool_ids": [p.get("id", "").replace("solana_", "")
                         for p in (rel.get("top_pools") or {}).get("data", [])],
    }
    return core, gaps


def fetch_top_pool(mint, core):
    """Best-effort top-pool detail: liquidity, age, price changes, txns.

    With a key: /tokens/{mint}/pools. Without: the single-pool endpoint
    for the first top-pool id (public). Either may fail — caller degrades.
    """
    pools, err = cg_get(f"/onchain/networks/solana/tokens/{mint}/pools",
                        {"page": 1})
    if not err and pools and pools.get("data"):
        return _pool_attrs(pools["data"][0]), None
    if core.get("top_pool_ids"):
        pool, perr = cg_get(
            f"/onchain/networks/solana/pools/{core['top_pool_ids'][0]}")
        if not perr and pool and pool.get("data"):
            return _pool_attrs(pool["data"]), None
        return None, (perr or err)
    return None, (err or {"message": "no top pools returned"})


def _pool_attrs(p):
    a = p.get("attributes", {})
    chg = a.get("price_change_percentage") or {}
    txn = a.get("transactions") or {}
    return {
        "address": a.get("address"),
        "name": a.get("name"),
        "dex": (a.get("dex") or {}).get("name") if isinstance(a.get("dex"), dict)
               else a.get("dex_id"),
        "reserve_usd": _f(a.get("reserve_in_usd")),
        "fdv_usd": _f(a.get("fdv_usd")),
        "market_cap_usd": _f(a.get("market_cap_usd")),
        "created_at": a.get("pool_created_at"),
        "price_change": {k: _f(v) for k, v in chg.items()},
        "txns_24h": txn.get("h24") or {},
        "volume_24h_usd": _f((a.get("volume_usd") or {}).get("h24")),
        "base_token": (p.get("relationships", {}).get("base_token") or {})
                      .get("data", {}).get("id", "").replace("solana_", ""),
    }


def fetch_token_info(mint):
    """Token Info endpoint (holders / security / links). KEY-GATED."""
    data, err = cg_get(f"/onchain/networks/solana/tokens/{mint}/info")
    if err:
        return None, err
    return (data or {}).get("data", {}).get("attributes", {}), None


def fetch_coin_market(coin_id):
    """Coin market data + categories (public) and 7d history (public)."""
    data, err = cg_get(f"/coins/{coin_id}", {
        "localization": "false", "tickers": "false",
        "market_data": "true", "community_data": "false",
        "developer_data": "false", "sparkline": "false"})
    out = {}
    if not err and data:
        md = data.get("market_data", {})
        out = {
            "market_cap_rank": data.get("market_cap_rank"),
            "categories": data.get("categories") or [],
            "price_usd": _f((md.get("current_price") or {}).get("usd")),
            "change_24h_pct": _f((md.get("price_change_percentage_24h_in_currency") or {}).get("usd")),
            "change_7d_pct": _f((md.get("price_change_percentage_7d_in_currency") or {}).get("usd")),
            "ath_usd": _f((md.get("ath") or {}).get("usd")),
            "atl_usd": _f((md.get("atl") or {}).get("usd")),
            "total_volume_usd": _f(md.get("total_volume", {}).get("usd")) if isinstance(md.get("total_volume"), dict) else None,
        }
    hist, herr = cg_get(f"/coins/{coin_id}/market_chart",
                        {"vs_currency": "usd", "days": "7"})
    points = []
    if not herr and hist:
        prices = hist.get("prices") or []
        step = max(1, len(prices) // 28)
        points = [[p[0], p[1]] for p in prices[::step]]
    return out, points, err


def resolve_query(q):
    """Ticker/name -> Solana mint via CoinGecko search + coin platforms."""
    q = (q or "").strip()
    if B58.match(q):
        return {"mint": q, "via": "mint address"}, None
    data, err = cg_get("/search", {"query": q})
    if err:
        return None, err
    for c in (data or {}).get("coins", []):
        if c.get("symbol", "").lower() == q.lower() or \
           c.get("name", "").lower() == q.lower():
            coin, cerr = cg_get(f"/coins/{c['id']}", {
                "localization": "false", "tickers": "false",
                "market_data": "false", "community_data": "false",
                "developer_data": "false"})
            mint = None
            if not cerr and coin:
                mint = (coin.get("platforms") or {}).get("solana")
            if mint:
                return {"mint": mint, "via": f"ticker {q} -> {c['id']}",
                        "coin_id": c["id"]}, None
            return {"mint": None, "via": f"ticker {q} -> {c['id']}",
                    "coin_id": c["id"],
                    "note": "CoinGecko lists this coin but with no Solana "
                            "contract address — memo uses CEX/coin market "
                            "data only."}, None
    return None, {"message": f"No coin matching '{q}' found in CoinGecko search."}


def _f(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- risk score

def risk_score(core, pool, authority, holders_top10_pct=None):
    """Deterministic 0-100 score. Every deduction is listed with a reason."""
    score, reasons = 100, []

    def deduct(n, reason):
        nonlocal score
        score -= n
        reasons.append({"deduction": n, "reason": reason})

    if authority.get("checked"):
        if authority.get("mint_authority"):
            deduct(35, "Mint authority is still live — new supply can be "
                       "minted at any time.")
        else:
            reasons.append({"deduction": 0, "reason": "Mint authority is "
                            "renounced (null) — no new supply can be minted."})
        if authority.get("freeze_authority"):
            deduct(15, "Freeze authority is still live — holders' tokens "
                       "can be frozen.")
    else:
        deduct(5, "Mint/freeze authority could not be verified onchain "
                  "(Solana RPC unavailable).")
    liq = (pool or {}).get("reserve_usd")
    if liq is not None:
        if liq < 10_000:
            deduct(25, f"Top-pool liquidity is only ${liq:,.0f} — thin, "
                       "easy to move and hard to exit.")
        elif liq < 50_000:
            deduct(15, f"Top-pool liquidity is ${liq:,.0f} — thin for its size.")
        elif liq < 200_000:
            deduct(5, f"Top-pool liquidity is ${liq:,.0f} — modest.")
    else:
        deduct(5, "Top-pool liquidity unknown (pool detail needs a "
                  "CoinGecko API key).")
    created = (pool or {}).get("created_at")
    if created:
        age_h = (time.time() - _parse_ts(created)) / 3600
        if age_h < 24:
            deduct(10, f"Top pool is only {age_h:.1f}h old — brand-new pool.")
        elif age_h < 168:
            deduct(5, f"Top pool is {age_h/24:.1f} days old — very young.")
    if holders_top10_pct is not None and holders_top10_pct > 50:
        deduct(15, f"Top 10 holders own {holders_top10_pct:.1f}% of supply.")
    chg = (pool or {}).get("price_change", {}).get("h24")
    if chg is not None and abs(chg) > 50:
        deduct(5, f"24h price move is {chg:+.1f}% — extreme volatility.")
    score = max(0, min(100, score))
    verdict = ("Low" if score >= 80 else "Moderate" if score >= 60
               else "Elevated" if score >= 40 else "High")
    # Confidence is about coverage, not about the score: without pool
    # detail (key-gated) the score rests on authority + price only.
    if pool and authority.get("checked"):
        confidence = "high"
    elif authority.get("checked") and core.get("price_usd"):
        confidence = "medium — top-pool liquidity/age unknown without a key"
    else:
        confidence = "low — key figures missing, see data gaps"
    return {"score": score, "verdict": verdict + " risk",
            "confidence": confidence, "reasons": reasons}


def _parse_ts(s):
    try:
        return time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
    except Exception:
        return time.time()


# ---------------------------------------------------------------- builders

def build_memo(query):
    """Due-diligence memo. Every figure carries its source endpoint."""
    resolved, rerr = resolve_query(query)
    if rerr:
        return {"ok": False, "query": query, "error": rerr.get("message", rerr),
                "mode": "live", "key_present": KEYED}
    mint = resolved.get("mint")
    sources, gaps = [], []
    memo = {"ok": True, "query": query, "mode": "live",
            "key_present": KEYED, "resolved_via": resolved.get("via"),
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "sources": sources, "data_gaps": gaps}
    if resolved.get("note"):
        gaps.append({"endpoint": "coin platforms", "reason": resolved["note"],
                     "key_gated": False})
    if not mint:
        coin_id = resolved.get("coin_id")
        market, points, _ = fetch_coin_market(coin_id) if coin_id else ({}, [], None)
        memo.update({"mint": None, "coin_id": coin_id, "market": market,
                     "history_7d": points})
        memo["risk"] = {"score": None, "verdict": "Not scored",
                        "reasons": [{"deduction": 0, "reason":
                                     "No Solana mint address — onchain "
                                     "checks do not apply."}]}
        sources.append(source("Coin market data", f"/coins/{coin_id}"))
        return memo

    core, cgaps = fetch_token_core(mint)
    gaps.extend(cgaps)
    memo["mint"] = mint
    memo["token"] = core
    sources.append(source("Onchain token (price, FDV, volume)",
                          "/onchain/networks/solana/tokens/{mint}",
                          f"https://www.coingecko.com/en/coins/{core.get('coingecko_coin_id') or ''}"))
    # Fallback price path: the onchain token endpoint 401s for some mints
    # on the public tier (observed Dec 2026). /simple/price is public and
    # reliable, so fill price / 24h change / market cap / volume from it
    # whenever the onchain call did not return a price.
    coin_id = (core.get("coingecko_coin_id") or resolved.get("coin_id")
               or KNOWN_MINTS.get(mint))
    if not core.get("price_usd") and coin_id:
        sp, sperr = cg_get("/simple/price", {
            "ids": coin_id, "vs_currencies": "usd",
            "include_24hr_change": "true", "include_market_cap": "true",
            "include_24hr_vol": "true"})
        if not sperr and sp and sp.get(coin_id):
            row = sp[coin_id]
            core["price_usd"] = _f(row.get("usd"))
            core["market_cap_usd"] = _f(row.get("usd_market_cap"))
            core["volume_24h_usd"] = _f(row.get("usd_24h_vol"))
            core["change_24h_pct"] = _f(row.get("usd_24h_change"))
            core["symbol"] = core.get("symbol") or coin_id.upper()
            sources.append(source("Simple price (fallback, public)",
                                  "/simple/price?ids=" + coin_id))
    memo["coin_id"] = coin_id
    pool, perr = fetch_top_pool(mint, core)
    memo["top_pool"] = pool
    if pool:
        sources.append(source("Top pool (liquidity, age, price changes)",
                              "/onchain/networks/solana/tokens/{mint}/pools"))
    elif perr:
        gaps.append({"endpoint": "/onchain/networks/solana/tokens/{mint}/pools",
                     "reason": perr.get("message"), "key_gated": perr.get("key_gated")})
    authority = mint_authority(mint)
    memo["authority"] = authority
    sources.append(source("Mint/freeze authority (onchain)",
                          "Solana RPC getAccountInfo",
                          f"https://solscan.io/token/{mint}"))
    holders_top10 = None
    info, ierr = fetch_token_info(mint)
    memo["token_info"] = info
    if info:
        sources.append(source("Token info (holders, security, links)",
                              "/onchain/networks/solana/tokens/{mint}/info"))
        # Live shape (verified 7 Dec 2026): holders is a dict with
        # distribution_percentage.top_10 as a string percent. Keep the
        # list shape as a fallback for older responses.
        holders = info.get("holders")
        if isinstance(holders, dict):
            dist = holders.get("distribution_percentage") or {}
            try:
                holders_top10 = float(dist.get("top_10"))
            except (TypeError, ValueError):
                holders_top10 = None
        elif isinstance(holders, list) and holders:
            try:
                holders_top10 = sum(float(h.get("percentage", 0))
                                    for h in holders[:10])
            except Exception:
                holders_top10 = None
        else:
            top = info.get("top_holders") or []
            if isinstance(top, list) and top:
                try:
                    holders_top10 = sum(float(h.get("percentage", 0))
                                        for h in top[:10])
                except Exception:
                    holders_top10 = None
    elif ierr:
        gaps.append({"endpoint": "/onchain/networks/solana/tokens/{mint}/info",
                     "reason": ierr.get("message"), "key_gated": ierr.get("key_gated")})
    memo["holders_top10_pct"] = holders_top10
    if coin_id:
        market, points, _ = fetch_coin_market(coin_id)
        memo["market"] = market
        memo["history_7d"] = points
        sources.append(source("Coin market data + 7d history",
                              f"/coins/{coin_id}"))
        # Same-category comparables (public markets endpoint). The
        # /coins/{id} categories are display names, but /coins/markets
        # wants a category id slug, so slugify each name in turn and
        # take the first one that returns rows (verified 7 Dec 2026:
        # "Crypto-Backed Tokens" returns nothing, "solana-ecosystem"
        # returns rows).
        cats = market.get("categories") or []
        memo["comparables"] = []
        for cat in cats[:4]:
            slug = re.sub(r"[^a-z0-9]+", "-",
                          cat.lower()).strip("-")
            comp, _ = cg_get("/coins/markets", {
                "vs_currency": "usd", "category": slug,
                "order": "market_cap_desc", "per_page": 4, "page": 1,
                "sparkline": "false",
                "price_change_percentage": "24h"})
            if isinstance(comp, list) and comp:
                memo["comparables"] = [{
                    "id": c.get("id"), "symbol": (c.get("symbol") or "").upper(),
                    "price_usd": c.get("current_price"),
                    "change_24h_pct": c.get("price_change_percentage_24h"),
                    "market_cap_usd": c.get("market_cap")} for c in comp]
                sources.append(source(f"Same-category comparables ({cat})",
                                      "/coins/markets?category=" + slug))
                break
    memo["risk"] = risk_score(core, pool, authority, holders_top10)
    return memo


def build_scout(min_liquidity=5000, max_age_hours=48, limit=10):
    """Screen newest Solana pools; drop obvious risks, brief the rest."""
    out = {"ok": True, "mode": "live", "key_present": KEYED,
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "filters": {"min_liquidity_usd": min_liquidity,
                       "max_age_hours": max_age_hours, "limit": limit},
           "passed": [], "dropped": [], "data_gaps": [], "sources": []}
    if KEYED:
        # Correct path (verified 7 Dec 2026 against CoinGecko docs):
        # /onchain/pools/megafilter with networks=solana. The old path
        # /onchain/networks/solana/pools/megafilter 404s.
        data, err = cg_get("/onchain/pools/megafilter", {
            "include": "base_token,quote_token",
            "networks": "solana",
            "pool_created_hour_max": max_age_hours,
            "reserve_in_usd_min": min_liquidity,
            "page": 1, "limit": 20})
        pools = (data or {}).get("data", []) if not err else []
        out["sources"].append(source("Megafilter (new pools, Analyst plan)",
                                     "/onchain/pools/megafilter?networks=solana"))
        if err:
            out["data_gaps"].append({"endpoint": "megafilter",
                                     "reason": err.get("message"),
                                     "key_gated": err.get("key_gated")})
            # Fall back to the public new-pools feed instead of an
            # empty brief.
            data, err = cg_get("/onchain/networks/solana/new_pools",
                               {"page": 1})
            pools = (data or {}).get("data", []) if not err else []
            out["sources"].append(source("New pools (public fallback)",
                                         "/onchain/networks/solana/new_pools"))
    else:
        data, err = cg_get("/onchain/networks/solana/new_pools", {"page": 1})
        pools = (data or {}).get("data", []) if not err else []
        out["sources"].append(source("New pools (public, no key needed)",
                                     "/onchain/networks/solana/new_pools"))
        if err:
            out["ok"] = False
            out["error"] = err.get("message")
            return out
    now = time.time()
    checked = 0
    for p in pools:
        if len(out["passed"]) >= limit and checked >= limit * 2:
            break
        a = p.get("attributes", {})
        rel = p.get("relationships", {})
        base_id = (rel.get("base_token") or {}).get("data", {}).get("id", "")
        mint = base_id.replace("solana_", "")
        created = a.get("pool_created_at")
        age_h = (now - _parse_ts(created)) / 3600 if created else None
        liq = _f(a.get("reserve_in_usd"))
        if liq is None:
            liq = _f(a.get("fdv_usd"))
        item = {"pool": a.get("address"), "name": a.get("name"),
                "mint": mint or None, "price_usd": _f(a.get("base_token_price_usd")),
                "fdv_usd": _f(a.get("fdv_usd")), "liquidity_usd": liq,
                "age_hours": round(age_h, 1) if age_h is not None else None,
                "created_at": created}
        if age_h is not None and age_h > max_age_hours:
            continue
        if liq is not None and liq < min_liquidity:
            item["drop_reason"] = f"Liquidity ${liq:,.0f} below ${min_liquidity:,.0f} floor."
            out["dropped"].append(item)
            continue
        if mint and checked < 12:
            checked += 1
            auth = mint_authority(mint)
            item["mint_authority"] = auth.get("mint_authority")
            item["freeze_authority"] = auth.get("freeze_authority")
            if auth.get("checked") and auth.get("mint_authority"):
                item["drop_reason"] = "Mint authority still live."
                out["dropped"].append(item)
                continue
            if auth.get("checked") and auth.get("freeze_authority"):
                item["drop_reason"] = "Freeze authority still live."
                out["dropped"].append(item)
                continue
        out["passed"].append(item)
    out["sources"].append(source("Mint/freeze authority (onchain)",
                                 "Solana RPC getAccountInfo"))
    return out


def build_why_moved(query):
    """Explain a sharp move with price action + market context. No invention."""
    memo = build_memo(query)
    if not memo.get("ok"):
        return memo
    pool = memo.get("top_pool") or {}
    chg = (pool.get("price_change") or {}).get("h24")
    if chg is None:
        chg = (memo.get("market") or {}).get("change_24h_pct")
    if chg is None:
        chg = (memo.get("token") or {}).get("change_24h_pct")
    out = {"ok": True, "query": query, "mode": "live",
           "key_present": KEYED,
           "change_24h_pct": chg, "memo": memo,
           "sources": list(memo.get("sources", [])),
           "data_gaps": list(memo.get("data_gaps", [])),
           "explanation": [], "context": {}}
    trend, terr = cg_get("/search/trending")
    if not terr and trend:
        out["context"]["trending"] = [
            {"id": c["item"]["id"], "symbol": c["item"]["symbol"],
             "rank": c["item"]["market_cap_rank"]}
            for c in (trend.get("coins") or [])[:10]]
        out["sources"].append(source("Trending coins", "/search/trending"))
    if KEYED:
        gl, gerr = cg_get("/coins/top_gainers_losers",
                          {"vs_currency": "usd", "duration": "24h"})
        if not gerr and gl:
            out["context"]["top_gainers_24h"] = [
                {"id": c.get("id"), "symbol": (c.get("symbol") or "").upper(),
                 "change_pct": c.get("usd_24h_change")}
                for c in (gl.get("top_gainers") or [])[:5]]
            out["sources"].append(source("Top gainers/losers 24h (Pro)",
                                         "/coins/top_gainers_losers"))
        else:
            out["data_gaps"].append({"endpoint": "/coins/top_gainers_losers",
                                     "reason": (gerr or {}).get("message"),
                                     "key_gated": True})
    else:
        out["data_gaps"].append(
            {"endpoint": "/coins/top_gainers_losers",
             "reason": "Pro-only endpoint — needs a CoinGecko API key.",
             "key_gated": True})
    ex = out["explanation"]
    if chg is None:
        ex.append("No 24h price-change figure was available from CoinGecko, "
                  "so no move can be explained — insufficient data.")
    elif abs(chg) < 5:
        ex.append(f"24h move is only {chg:+.1f}% — no sharp move to explain.")
    else:
        direction = "up" if chg > 0 else "down"
        ex.append(f"Price moved {chg:+.1f}% in 24h ({direction}).")
        vol = (memo.get("token") or {}).get("volume_24h_usd")
        liq = pool.get("reserve_usd")
        if vol and liq:
            ex.append(f"24h volume ${vol:,.0f} against top-pool liquidity "
                      f"${liq:,.0f} (volume/liquidity {vol/liq:.2f}x) — "
                      f"{'heavy trading for the pool size' if vol/liq > 1 else 'thin trading for the pool size'}.")
        txns = (pool.get("txns_24h") or {})
        if txns:
            ex.append(f"Top pool saw {txns.get('buys', 0)} buys / "
                      f"{txns.get('sells', 0)} sells in 24h.")
        trending = out["context"].get("trending") or []
        sym = (memo.get("token") or {}).get("symbol", "")
        if any(t["symbol"].lower() == (sym or "").lower() for t in trending):
            ex.append(f"{sym} is in CoinGecko's trending list — attention, "
                      "not necessarily a fundamental driver.")
        cats = (memo.get("market") or {}).get("categories") or []
        if cats:
            ex.append(f"Token category: {', '.join(cats[:3])}. Category-level "
                      "moves are not separated out here — check the "
                      "comparables in the memo before attributing the move "
                      "to the category.")
        ex.append("No Coin Insights narrative is attached: that endpoint is "
                  "key-gated and, even with a key, an insight is a summary, "
                  "not proof of causation.")
    return out


def build_wallet(address):
    """Wallet holdings context: Solana RPC balances + CoinGecko prices."""
    if not B58.match(address or ""):
        return {"ok": False, "error": "Not a valid Solana wallet address."}
    result, err = sol_rpc("getTokenAccountsByOwner", [
        address, {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"},
        {"encoding": "jsonParsed"}])
    if err or result is None:
        return {"ok": False, "error": err or "Solana RPC returned nothing."}
    holdings, total = [], 0.0
    for acc in result.get("value", []):
        info = acc["account"]["data"]["parsed"]["info"]
        amt = info.get("tokenAmount", {})
        ui = _f(amt.get("uiAmount"))
        if not ui:
            continue
        holdings.append({"mint": info.get("mint"), "amount": ui,
                         "decimals": amt.get("decimals")})
    holdings.sort(key=lambda h: h["amount"], reverse=True)
    holdings = holdings[:15]
    mints = ",".join(h["mint"] for h in holdings)
    prices = {}
    if mints:
        data, perr = cg_get(
            "/onchain/simple/networks/solana/token_price/" + mints,
            {"include_24hr_price_change": "true"})
        if not perr and data:
            prices = (data.get("data") or {}).get("attributes", {}) \
                if isinstance(data.get("data"), dict) else {}
            # API returns {data: {attributes: {token_prices: {...}}}}
            tp = prices.get("token_prices") or {}
            if isinstance(data.get("data"), dict):
                tp = data["data"].get("attributes", {}).get("token_prices", {}) or tp
            prices = tp
        elif perr:
            prices = {"_error": perr.get("message"),
                      "_key_gated": perr.get("key_gated")}
    for h in holdings:
        p = prices.get(h["mint"]) if isinstance(prices, dict) else None
        if isinstance(p, dict):
            h["price_usd"] = _f(p.get("price_usd"))
            h["change_24h_pct"] = _f(p.get("price_change_percentage_24h"))
            if h["price_usd"]:
                h["value_usd"] = h["amount"] * h["price_usd"]
                total += h["value_usd"]
        else:
            h["price_usd"] = None
    return {"ok": True, "address": address, "holdings": holdings,
            "total_value_usd": round(total, 2) if total else None,
            "priced_holdings": sum(1 for h in holdings if h.get("price_usd")),
            "price_note": "Token prices via CoinGecko onchain simple price. "
                          "Unpriced holdings are shown with amount only — "
                          "no value is invented for them.",
            "sources": [source("Token accounts (onchain)",
                               "Solana RPC getTokenAccountsByOwner"),
                        source("Token prices",
                               "/onchain/simple/networks/solana/token_price/{mints}")]}


def load_fixture(name):
    path = os.path.join(FIXTURE_DIR, name + ".json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------- HTTP layer

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, status=200):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _fixture(self, kind, query):
        name = "sol" if query == WSOL or (query or "").lower() in ("sol", "solana") \
            else "bonk"
        data = load_fixture(f"{kind}_{name}") or load_fixture(f"{kind}_sol")
        if not data:
            return {"ok": False, "error": "Fixture not found. Run "
                    "python3 capture_fixtures.py first."}
        data = dict(data)
        data["fixture"] = True
        data["fixture_note"] = ("FIXTURE — captured real CoinGecko/Solana "
                                "data on 2026-12-07, for local UI testing "
                                "only. Not a live result.")
        return data

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        get = lambda k, d=None: (q.get(k, [d])[0])
        if u.path in ("/", "/index.html"):
            self._serve_static("index.html", "text/html")
        elif u.path.startswith("/static/"):
            name = u.path[len("/static/"):]
            ctype = "text/javascript" if name.endswith(".js") else \
                "text/css" if name.endswith(".css") else "text/plain"
            self._serve_static(name, ctype)
        elif u.path == "/api/health":
            self._send({"ok": True, "key_present": KEYED,
                        "coingecko_base": CG_BASE, "fixture_mode": FIXTURE_MODE,
                        "solana_rpc": SOLANA_RPC})
        elif u.path == "/api/memo":
            query = get("mint") or get("ticker") or get("q") or ""
            if not query:
                self._send({"ok": False, "error": "Pass ?mint=<address> or ?ticker=<symbol>."}, 400)
            elif get("fixture") == "1" or FIXTURE_MODE:
                self._send(self._fixture("memo", query))
            else:
                self._send(build_memo(query))
        elif u.path == "/api/scout":
            if get("fixture") == "1" or FIXTURE_MODE:
                self._send(self._fixture("scout", ""))
            else:
                self._send(build_scout(
                    min_liquidity=_f(get("min_liquidity_usd", "5000")) or 5000,
                    max_age_hours=_f(get("max_age_hours", "48")) or 48,
                    limit=int(_f(get("limit", "10")) or 10)))
        elif u.path == "/api/why-moved":
            query = get("mint") or get("ticker") or get("q") or ""
            if not query:
                self._send({"ok": False, "error": "Pass ?mint=<address> or ?ticker=<symbol>."}, 400)
            elif get("fixture") == "1" or FIXTURE_MODE:
                self._send(self._fixture("why_moved", query))
            else:
                self._send(build_why_moved(query))
        elif u.path == "/api/wallet":
            self._send(build_wallet(get("address") or ""))
        else:
            self._send({"ok": False, "error": "Not found."}, 404)

    def _serve_static(self, name, ctype):
        path = os.path.join(STATIC_DIR, name)
        if not os.path.exists(path):
            self.send_response(404)
            self.end_headers()
            return
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    print(f"TailScout on http://localhost:{PORT}")
    print(f"CoinGecko base: {CG_BASE}  key_present={KEYED}  "
          f"fixture_mode={FIXTURE_MODE}")
    print("Open http://localhost:8080 in a browser. Ctrl-C to stop.")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
