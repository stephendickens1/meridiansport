"""Currency -> GBP using a daily cached rate from Frankfurter (ECB reference rates, no key).

GET https://api.frankfurter.app/latest?from=<CUR>&to=GBP, cached for 24h per currency.
Currencies Frankfurter doesn't publish (e.g. ARS, SAR, AED) and network failures fall back to static rates.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Optional

import httpx

log = logging.getLogger("sports_desk.fx")

URL = os.environ.get("FX_URL", "https://api.frankfurter.app/latest")
TTL = 24 * 3600

# GBP per 1 unit of currency (approximate fallbacks)
FALLBACK_TO_GBP = {"GBP": 1.0, "USD": 0.79, "EUR": 0.85, "CAD": 0.57, "AUD": 0.52, "NZD": 0.47, "JPY": 0.0053,
                   "INR": 0.0093, "BRL": 0.14, "MXN": 0.043, "TRY": 0.0227, "KRW": 0.00057, "SEK": 0.074, "NOK": 0.072,
                   "DKK": 0.114, "CHF": 0.89, "PLN": 0.196, "ZAR": 0.043, "SAR": 0.21, "AED": 0.214, "HKD": 0.101,
                   "SGD": 0.59, "ARS": 0.0008, "PHP": 0.0137}


class FXConverter:
    def __init__(self, live: Optional[bool] = None) -> None:
        self.cache: dict[str, tuple[float, float]] = {}   # currency -> (gbp_per_unit, fetched_at)
        self.live = os.environ.get("FX_LIVE", "1") != "0" if live is None else live
        self.last_fetch_at: Optional[float] = None
        self.last_error: Optional[str] = None

    async def _fetch(self, cur: str) -> Optional[float]:
        try:
            async with httpx.AsyncClient(timeout=8, follow_redirects=True) as c:
                r = await c.get(URL, params={"from": cur, "to": "GBP"})
                r.raise_for_status()
                rate = float(r.json()["rates"]["GBP"])
            self.last_fetch_at = time.time()
            return rate
        except Exception as e:
            self.last_error = f"{cur}: {e}"
            log.warning("FX fetch failed for %s, using fallback: %s", cur, e)
            return None

    async def rate(self, currency: str) -> float:
        cur = (currency or "GBP").upper()[:3]
        if cur == "GBP":
            return 1.0
        hit = self.cache.get(cur)
        if hit and time.time() - hit[1] < TTL:
            return hit[0]
        rate = await self._fetch(cur) if self.live else None
        if rate is None:
            rate = FALLBACK_TO_GBP.get(cur)
            if rate is None:
                log.warning("Unknown currency %s, treating as GBP", cur)
                rate = 1.0
        self.cache[cur] = (rate, time.time())
        return rate

    async def to_gbp(self, amount: float, currency: str) -> float:
        return round(amount * await self.rate(currency), 2)

    def status(self) -> dict:
        return {"source": "frankfurter" if self.live else "static", "cached_currencies": sorted(self.cache),
                "last_error": self.last_error}
