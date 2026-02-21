"""EV signal detection for Kalshi markets.

Each signal is a heuristic that flags markets where the current price may
not reflect the true probability.  Multiple tags can fire on the same market;
the more that do, the higher the ``strength`` score.

Thresholds are intentionally conservative — tune them via the constants below
or subclass / monkey-patch for your own edge.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

# ── Tunable thresholds ────────────────────────────────────────────────────────

# Flag YES as potentially underpriced when ask price is at or below this
YES_CHEAP_THRESHOLD = 30      # cents  (implied prob ≤ 30 %)

# Flag NO as potentially underpriced when yes_bid is at or above this
NO_CHEAP_THRESHOLD = 70       # cents  (NO implied prob ≤ 30 %)

# "Resolving soon" window
NEAR_EXPIRY_HOURS = 6

# Ignore markets thinner than this (too wide / no real price discovery)
MIN_VOLUME_24H = 100          # contracts

# High activity threshold — possible informed-money signal
VOLUME_SPIKE_THRESHOLD = 5_000  # contracts in 24 h

# Unusually wide spread relative to price
WIDE_SPREAD_CENTS = 12        # cents

# ─────────────────────────────────────────────────────────────────────────────


def _hours_until(iso_str: str) -> Optional[float]:
    """Parse an ISO-8601 timestamp and return hours until that moment."""
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return (dt - datetime.now(timezone.utc)).total_seconds() / 3600
    except ValueError:
        return None


def scan(markets: List[Dict]) -> List[Dict]:
    """Evaluate every market and return signals sorted by strength (desc)."""
    results = [_evaluate(m) for m in markets]
    signals = [s for s in results if s is not None]
    return sorted(signals, key=lambda s: s["strength"], reverse=True)


def _evaluate(m: Dict) -> Optional[Dict]:
    yes_ask: Optional[int] = m.get("yes_ask")
    yes_bid: Optional[int] = m.get("yes_bid")

    # Need both sides of the book
    if yes_ask is None or yes_bid is None:
        return None
    if yes_ask <= 0 or yes_bid <= 0:
        return None

    vol24: int = m.get("volume_24h") or 0
    if vol24 < MIN_VOLUME_24H:
        return None  # illiquid — skip

    spread: int = yes_ask - yes_bid
    mid: float = (yes_ask + yes_bid) / 2
    no_ask: int = 100 - yes_bid   # price to buy NO
    hours: Optional[float] = _hours_until(m.get("close_time", ""))

    tags: List[str] = []
    strength: int = 0
    direction: Optional[str] = None

    # ── Signal 1: YES looks cheap ─────────────────────────────────────────────
    if yes_ask <= YES_CHEAP_THRESHOLD:
        tags.append(f"YES at {yes_ask}¢ (≤ {YES_CHEAP_THRESHOLD}¢ threshold)")
        strength += 1
        direction = "YES"

    # ── Signal 2: NO looks cheap ──────────────────────────────────────────────
    if yes_bid >= NO_CHEAP_THRESHOLD:
        tags.append(
            f"NO at {no_ask}¢ (yes_bid={yes_bid}¢, ≥ {NO_CHEAP_THRESHOLD}¢ threshold)"
        )
        strength += 1
        direction = direction or "NO"

    # ── Signal 3: Resolving soon ──────────────────────────────────────────────
    if hours is not None and 0 < hours <= NEAR_EXPIRY_HOURS:
        tags.append(f"Resolves in {hours:.1f} h")
        strength += 1

    # ── Signal 4: Volume spike (possible informed money) ──────────────────────
    if vol24 >= VOLUME_SPIKE_THRESHOLD:
        tags.append(f"High 24 h volume: {vol24:,} contracts")
        strength += 1

    # ── Signal 5: Unusually wide spread (pricing uncertainty) ─────────────────
    if spread >= WIDE_SPREAD_CENTS:
        tags.append(f"Wide spread: {spread}¢")
        strength += 1
        direction = direction or ("YES" if mid < 50 else "NO")

    if not tags or direction is None:
        return None

    return {
        "ticker": m.get("ticker", "?"),
        "title": m.get("title", "Unknown market"),
        "direction": direction,
        "yes_ask": yes_ask,
        "yes_bid": yes_bid,
        "no_ask": no_ask,
        "mid": round(mid, 1),
        "spread": spread,
        "volume_24h": vol24,
        "hours_to_close": round(hours, 2) if hours is not None else None,
        "strength": strength,
        "tags": tags,
    }
