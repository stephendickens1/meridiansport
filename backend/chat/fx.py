"""Cached currency conversion to GBP.

Uses static fallback rates; if FX_URL is set (default: open.er-api.com, no key) rates are refreshed every 6h.
"""
from __future__ import annotations

import logging
import os
import time

import httpx

log = logging.getLogger("sports_desk.fx")

# units of currency per 1 GBP (approximate fallbacks)
FALLBACK = {"GBP": 1.0, "USD": 1.27, "EUR": 1.18, "CAD": 1.75, "AUD": 1.93, "NZD": 2.12, "JPY": 190.0, "INR": 107.0,
            "BRL": 7.0, "MXN": 23.0, "TRY": 44.0, "KRW": 1750.0, "SEK": 13.5, "NOK": 13.8, "DKK": 8.8, "CHF": 1.12,
            "PLN": 5.1, "ZAR": 23.0, "SAR": 4.8, "AED": 4.67, "HKD": 9.9, "SGD": 1.7, "ARS": 1250.0, "PHP": 73.0}
TTL = 6 * 3600


class FXConverter:
    def __init__(self) -> None:
        self.rates = dict(FALLBACK)
        self.fetched_at = 0.0
        self.url = os.environ.get("FX_URL", "https://open.er-api.com/v6/latest/GBP")
        self.enabled = os.environ.get("FX_LIVE", "0") == "1"

    async def refresh(self) -> None:
        if not self.enabled or time.time() - self.fetched_at < TTL:
            return
        self.fetched_at = time.time()
        try:
            async with httpx.AsyncClient(timeout=8) as c:
                data = (await c.get(self.url)).json()
            self.rates.update({k.upper(): float(v) for k, v in data.get("rates", {}).items() if v})
        except Exception as e:
            log.warning("FX refresh failed, using cached rates: %s", e)

    async def to_gbp(self, amount: float, currency: str) -> float:
        await self.refresh()
        rate = self.rates.get(currency.upper())
        if not rate:
            log.warning("Unknown currency %s, treating as GBP", currency)
            rate = 1.0
        return round(amount / rate, 2)
