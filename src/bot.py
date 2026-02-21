#!/usr/bin/env python3
"""Kalshi EV scanner — find value on prediction markets.

Usage:
    python src/bot.py              # single scan, then exit
    python src/bot.py --loop       # scan every 15 min until Ctrl+C
    python src/bot.py --summary    # print paper-trade portfolio
    python src/bot.py --close 3 80 # close paper trade #3 at 80 cents
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone

# Allow `python src/bot.py` from the project root
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

import kalshi
import notifier
import paper_trades as pt
import signals as sig_mod

load_dotenv()

# ── Config from env ───────────────────────────────────────────────────────────
PAPER_TRADE_SIZE = int(os.environ.get("PAPER_TRADE_SIZE", "10"))
MIN_STRENGTH = int(os.environ.get("MIN_SIGNAL_STRENGTH", "1"))
MAX_SIGNALS = int(os.environ.get("MAX_SIGNALS_PER_SCAN", "5"))
LOOP_INTERVAL = 15 * 60  # seconds


# ── Display helpers ───────────────────────────────────────────────────────────

def _stars(n: int, cap: int = 5) -> str:
    return "★" * n + "☆" * max(0, cap - n)


def _print_signal(sig: dict, trade_id: int | None = None) -> None:
    direction = sig["direction"]
    entry = sig["yes_ask"] if direction == "YES" else sig["no_ask"]
    print(f"\n{'=' * 62}")
    print(f"  [{direction}]  {sig['ticker']}")
    print(f"  {sig['title'][:70]}")
    print(
        f"  Entry: {entry}¢  |  mid: {sig['mid']}¢  |  "
        f"spread: {sig['spread']}¢  |  {_stars(sig['strength'])}"
    )
    if sig["hours_to_close"] is not None:
        print(f"  Resolves in: {sig['hours_to_close']:.1f} h")
    print(f"  Vol 24 h: {sig['volume_24h']:,} contracts")
    print("  Reasons:")
    for tag in sig["tags"]:
        print(f"    • {tag}")
    if trade_id is not None:
        print(
            f"  → Paper trade #{trade_id} opened  "
            f"({PAPER_TRADE_SIZE} contracts @ {entry}¢)"
        )
    print(f"{'=' * 62}")


def _print_summary() -> None:
    s = pt.get_summary()
    sep = "─" * 62
    print(f"\n{sep}")
    print("  PAPER TRADING PORTFOLIO")
    print(sep)
    print(f"  Total trades : {s['total_trades']}")
    print(f"  Realized P&L : ${s['realized_pnl']:+.2f}")
    print()

    if s["open"]:
        print(f"  OPEN  ({len(s['open'])})")
        for t in s["open"]:
            print(
                f"    #{t['id']:>3}  {t['direction']:3}  "
                f"{t['ticker'][:32]:<32}  "
                f"entry={t['entry_price']}¢  size={t['size']}"
            )
    else:
        print("  No open positions.")

    print()
    if s["closed"]:
        print(f"  CLOSED  ({len(s['closed'])})")
        for t in s["closed"]:
            pnl = f"${t['pnl']:+.2f}" if t["pnl"] is not None else "n/a"
            print(
                f"    #{t['id']:>3}  {t['direction']:3}  "
                f"{t['ticker'][:32]:<32}  "
                f"entry={t['entry_price']}¢  "
                f"exit={t['exit_price']}¢  P&L={pnl}"
            )
    print(f"{sep}\n")


# ── Core scan ─────────────────────────────────────────────────────────────────

def run_scan() -> list:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"\n[{now}] Fetching Kalshi markets…")

    client = kalshi.KalshiClient()
    markets = client.get_open_markets()
    print(f"  Fetched {len(markets)} open markets.")

    all_signals = sig_mod.scan(markets)
    strong = [s for s in all_signals if s["strength"] >= MIN_STRENGTH][:MAX_SIGNALS]

    if not strong:
        print("  No signals above threshold.")
        return []

    print(f"  {len(strong)} signal(s) found:")

    for sig in strong:
        direction = sig["direction"]
        entry = sig["yes_ask"] if direction == "YES" else sig["no_ask"]

        trade_id = pt.add_trade(
            ticker=sig["ticker"],
            title=sig["title"],
            direction=direction,
            entry_price=entry,
            size=PAPER_TRADE_SIZE,
        )

        # Attach size for notifier formatting
        sig["size"] = PAPER_TRADE_SIZE

        _print_signal(sig, trade_id)

        msg = notifier.format_signal(sig, trade_id)
        if notifier.notify(msg):
            print("  ✓ Telegram alert sent.")

    return strong


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Kalshi EV scanner — find value on prediction markets.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Run every 15 minutes until Ctrl+C",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print the paper-trade portfolio and exit",
    )
    parser.add_argument(
        "--close",
        nargs=2,
        metavar=("TRADE_ID", "PRICE"),
        help="Close paper trade TRADE_ID at PRICE cents  (e.g. --close 3 80)",
    )
    args = parser.parse_args()

    # ── --summary ────────────────────────────────────────────────────────────
    if args.summary:
        _print_summary()
        return

    # ── --close ──────────────────────────────────────────────────────────────
    if args.close:
        trade_id = int(args.close[0])
        exit_price = int(args.close[1])
        trade = pt.close_trade(trade_id, exit_price)
        if trade:
            print(
                f"Trade #{trade_id} closed at {exit_price}¢.  "
                f"P&L: ${trade['pnl']:+.2f}  ({trade['size']} contracts)"
            )
        else:
            print(f"Trade #{trade_id} not found or already closed.")
        return

    # ── --loop ───────────────────────────────────────────────────────────────
    if args.loop:
        print(f"Loop mode — scanning every {LOOP_INTERVAL // 60} min.  Ctrl+C to stop.")
        try:
            while True:
                run_scan()
                print(f"\nSleeping {LOOP_INTERVAL // 60} min…")
                time.sleep(LOOP_INTERVAL)
        except KeyboardInterrupt:
            print("\nStopped.")
        return

    # ── Default: single scan ─────────────────────────────────────────────────
    run_scan()


if __name__ == "__main__":
    main()
