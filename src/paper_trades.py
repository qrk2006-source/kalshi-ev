"""Simple file-backed paper trading tracker.

Trades are stored in ``data/paper_trades.json`` relative to the project root.
All prices are in *cents* (same unit as Kalshi's API).

P&L formula (direction-agnostic):
    pnl = (exit_price - entry_price) * size / 100   (in dollars)

For a YES trade:
    entry_price = yes_ask at signal time
    exit_price  = whatever the YES contract is worth when you close

For a NO trade:
    entry_price = no_ask (= 100 - yes_bid) at signal time
    exit_price  = whatever the NO contract is worth when you close
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_PATH = os.path.join(_PROJECT_ROOT, "data", "paper_trades.json")


# ── Internal helpers ──────────────────────────────────────────────────────────

def _load(path: str = DEFAULT_PATH) -> Dict:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        return {"trades": [], "next_id": 1}
    with open(path) as f:
        return json.load(f)


def _save(db: Dict, path: str = DEFAULT_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(db, f, indent=2)


# ── Public API ────────────────────────────────────────────────────────────────

def add_trade(
    ticker: str,
    title: str,
    direction: str,   # "YES" or "NO"
    entry_price: int, # cents
    size: int = 10,   # number of $1 contracts
    path: str = DEFAULT_PATH,
) -> int:
    """Record a new paper trade and return its auto-incremented ID."""
    db = _load(path)
    trade_id: int = db["next_id"]
    db["trades"].append(
        {
            "id": trade_id,
            "ticker": ticker,
            "title": title,
            "direction": direction,
            "entry_price": entry_price,
            "size": size,
            "status": "open",
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "closed_at": None,
            "exit_price": None,
            "pnl": None,
        }
    )
    db["next_id"] = trade_id + 1
    _save(db, path)
    return trade_id


def close_trade(
    trade_id: int,
    exit_price: int,
    path: str = DEFAULT_PATH,
) -> Optional[Dict]:
    """Mark an open trade as closed and calculate P&L.

    Returns the updated trade dict, or None if the trade doesn't exist /
    is already closed.
    """
    db = _load(path)
    for t in db["trades"]:
        if t["id"] == trade_id and t["status"] == "open":
            t["status"] = "closed"
            t["exit_price"] = exit_price
            t["closed_at"] = datetime.now(timezone.utc).isoformat()
            t["pnl"] = round(
                (exit_price - t["entry_price"]) * t["size"] / 100, 2
            )
            _save(db, path)
            return t
    return None


def get_summary(path: str = DEFAULT_PATH) -> Dict:
    """Return a summary dict with open/closed trades and total realized P&L."""
    db = _load(path)
    trades: List[Dict] = db.get("trades", [])
    open_trades = [t for t in trades if t["status"] == "open"]
    closed_trades = [t for t in trades if t["status"] == "closed"]
    realized_pnl = sum(t["pnl"] or 0.0 for t in closed_trades)
    return {
        "open": open_trades,
        "closed": closed_trades,
        "realized_pnl": round(realized_pnl, 2),
        "total_trades": len(trades),
    }
