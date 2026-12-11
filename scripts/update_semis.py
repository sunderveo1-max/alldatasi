#!/usr/bin/env python3
"""Refresh semis/data/semis.json from TradingView's public US stock scanner.

Runs on trading days in GitHub Actions. Uses only the Python standard library.
The tracked stock list and Morningstar segment tags live in scripts/semis_tickers.json.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TICKERS_FILE = ROOT / "scripts" / "semis_tickers.json"
OUT_FILE = ROOT / "semis" / "data" / "semis.json"

SCANNER_URL = "https://scanner.tradingview.com/america/scan"
EXCHANGES = ["NASDAQ", "NYSE", "AMEX"]
ASSET_TYPES = ["stock", "dr"]
COLUMNS = ["name", "close", "change", "market_cap_basic", "volume", "type"]


def post_json(url: str, payload: dict, tries: int = 4) -> dict:
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "text/plain",
        "User-Agent": "AllDataSI semis tracker (https://www.alldatasi.com)",
    }
    for attempt in range(tries):
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise
        except urllib.error.URLError:
            if attempt < tries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise
    raise RuntimeError("unreachable")


def fetch_quotes(symbols: list[str]) -> dict[str, dict]:
    payload = {
        "filter": [
            {"left": "name", "operation": "in_range", "right": symbols},
            {"left": "exchange", "operation": "in_range", "right": EXCHANGES},
            {"left": "type", "operation": "in_range", "right": ASSET_TYPES},
        ],
        "options": {"lang": "en"},
        "markets": ["america"],
        "columns": COLUMNS,
        "range": [0, max(500, len(symbols) * 3)],
    }
    data = post_json(SCANNER_URL, payload)
    quotes: dict[str, dict] = {}
    for item in data.get("data", []):
        vals = item.get("d", [])
        if len(vals) != len(COLUMNS):
            continue
        sym, last, chg_pct, mcap, vol, asset_type = vals
        if not sym:
            continue
        candidate = {
            "last": None if last is None else round(float(last), 4),
            "pct_change": None if chg_pct is None else round(float(chg_pct) / 100.0, 6),
            "market_cap": None if mcap is None else round(float(mcap), 1),
            "volume": None if vol is None else int(round(float(vol))),
            "_rank": (1 if asset_type == "stock" else 0, float(vol or 0), float(mcap or 0)),
        }
        prev = quotes.get(sym)
        if prev is None or candidate["_rank"] > prev["_rank"]:
            quotes[sym] = candidate
    return quotes


def main() -> int:
    stocks = json.loads(TICKERS_FILE.read_text(encoding="utf-8"))["stocks"]
    symbols = [s["symbol"] for s in stocks]
    quotes = fetch_quotes(symbols)

    rows = []
    missing = []
    for s in stocks:
        sym = s["symbol"]
        q = quotes.get(sym)
        if not q or q["last"] is None:
            missing.append(sym)
            continue
        rows.append({
            "symbol": sym,
            "name": s["name"],
            "seg": s["seg"],
            "last": q["last"],
            "pct_change": q["pct_change"],
            "market_cap": q["market_cap"],
            "volume": q["volume"],
        })

    min_required = max(50, int(len(stocks) * 0.75))
    if len(rows) < min_required:
        print(
            f"Only {len(rows)}/{len(stocks)} stocks returned; refusing to write a short snapshot.",
            file=sys.stderr,
        )
        return 1

    rows.sort(key=lambda r: (r["market_cap"] is None, -(r["market_cap"] or 0), r["symbol"]))

    if OUT_FILE.exists():
        try:
            prev = json.loads(OUT_FILE.read_text(encoding="utf-8"))
            if prev.get("rows") == rows:
                print(f"No quote changes ({len(rows)} stocks); keeping existing timestamp {prev.get('updated')}.")
                return 0
        except Exception:
            pass

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    snapshot = {
        "updated": now,
        "source": "TradingView market data (delayed)",
        "rows": rows,
    }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(snapshot, separators=(",", ":")), encoding="utf-8")

    msg = f"Updated {len(rows)}/{len(stocks)} stocks at {now}."
    if missing:
        msg += f" Missing ({len(missing)}): {', '.join(missing)}"
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
