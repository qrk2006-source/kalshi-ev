"""Telegram notification helper.

If TELEGRAM_TOKEN / TELEGRAM_CHAT_ID are not set the functions are no-ops —
the bot still works, it just doesn't send messages.
"""
from __future__ import annotations

import os
from typing import Optional

import requests


def _send(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        r = requests.post(
            url,
            json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            timeout=10,
        )
        r.raise_for_status()
        return True
    except requests.RequestException as exc:
        print(f"[telegram] Send failed: {exc}")
        return False


def notify(text: str) -> bool:
    """Send *text* via Telegram if credentials are configured.

    Returns True if the message was sent, False otherwise.
    """
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False
    return _send(token, chat_id, text)


def format_signal(sig: dict, trade_id: Optional[int] = None) -> str:
    """Render a signal dict as a Markdown string suitable for Telegram."""
    direction = sig["direction"]
    entry_price = sig["yes_ask"] if direction == "YES" else sig["no_ask"]

    lines = [
        f"*Kalshi Signal — {direction}*",
        f"Market: {sig['title']}",
        f"`{sig['ticker']}`",
        f"Price: ask={sig['yes_ask']}¢  bid={sig['yes_bid']}¢  spread={sig['spread']}¢",
        f"Vol 24 h: {sig['volume_24h']:,} contracts",
    ]
    if sig.get("hours_to_close") is not None:
        lines.append(f"Resolves in: {sig['hours_to_close']:.1f} h")
    lines.append(f"Strength: {'★' * sig['strength']}{'☆' * max(0, 5 - sig['strength'])}")
    lines.append("Reasons:")
    for tag in sig["tags"]:
        lines.append(f"  • {tag}")
    if trade_id is not None:
        lines.append(
            f"\n_Paper trade \\#{trade_id} opened — "
            f"{sig['size'] if 'size' in sig else '?'} contracts @ {entry_price}¢_"
        )
    return "\n".join(lines)
