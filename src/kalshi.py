"""Thin wrapper around the Kalshi public REST API (v2)."""
from __future__ import annotations

import time
from typing import Dict, List, Optional

import requests

KALSHI_BASE = "https://trading-api.kalshi.com/trade-api/v2"


class KalshiClient:
    """Fetches public market data from Kalshi (no auth required)."""

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def get_open_markets(self, max_pages: int = 25) -> List[Dict]:
        """Paginate through all open markets and return them as a flat list.

        Each market dict includes at minimum:
          ticker, title, yes_ask, yes_bid, volume_24h, close_time, status
        """
        markets: List[Dict] = []
        cursor: Optional[str] = None

        for page in range(max_pages):
            params: Dict = {"status": "open", "limit": 200}
            if cursor:
                params["cursor"] = cursor

            try:
                r = self.session.get(
                    f"{KALSHI_BASE}/markets", params=params, timeout=30
                )
                r.raise_for_status()
                data = r.json()
            except requests.RequestException as exc:
                print(f"[kalshi] API error (page {page + 1}): {exc}")
                break

            batch: List[Dict] = data.get("markets", [])
            markets.extend(batch)

            cursor = data.get("cursor") or ""
            if not cursor or not batch:
                break

            time.sleep(0.25)  # polite rate limiting

        return markets
