#!/usr/bin/env python3
"""Capture fixture memos from LIVE CoinGecko + Solana data.

Run once:  python3 capture_fixtures.py
Writes fixtures/memo_sol.json, fixtures/memo_bonk.json,
fixtures/scout_sol.json, fixtures/why_moved_bonk.json.

Fixtures are snapshots of real API data at capture time, timestamped
inside the JSON. The UI labels them FIXTURE and they are for local UI
testing only — never presented as live results.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
WSOL = "So11111111111111111111111111111111111111112"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def save(name, data):
    data["captured_at"] = server.time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", server.time.gmtime())
    path = os.path.join(HERE, "fixtures", name + ".json")
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print("wrote", path, "ok=", data.get("ok"))


if __name__ == "__main__":
    save("memo_sol", server.build_memo(WSOL))
    save("memo_bonk", server.build_memo(BONK))
    save("scout_sol", server.build_scout())
    save("why_moved_bonk", server.build_why_moved(BONK))
    print("done.")
