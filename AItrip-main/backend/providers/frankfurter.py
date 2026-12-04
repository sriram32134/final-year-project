"""
Frankfurter Currency Provider for AITrip.
Provides ECB published foreign exchange reference rates via Frankfurter API
with explicit conversion rate & date provenance (never misrepresented as tick-by-tick FX).
"""

import httpx
import logging
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any

logger = logging.getLogger(__name__)


class FrankfurterCurrencyProvider:
    _CACHE: Dict[str, Dict[str, Any]] = {}

    @classmethod
    async def get_rates_with_date(cls, base: str = "USD") -> Dict[str, Any]:
        base = base.upper()
        if base in cls._CACHE:
            return cls._CACHE[base]

        try:
            url = f"https://api.frankfurter.dev/v1/latest?from={base}&to=INR,EUR,GBP,JPY,USD"
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(url)
            if resp.status_code == 200:
                payload = resp.json()
                rates = dict(payload.get("rates", {}))
                rates[base] = 1.0
                result = {
                    "rates": rates,
                    "date": payload.get("date"),
                    "source": "frankfurter_ecb_reference",
                    "available": True,
                }
                cls._CACHE[base] = result
                return result
        except Exception as e:
            logger.warning(f"Frankfurter currency rates error: {e}")

        return {
            "rates": {base: 1.0},
            "date": None,
            "source": "unavailable",
            "available": False,
        }

    @classmethod
    async def get_rates(cls, base: str = "USD") -> Dict[str, float]:
        res = await cls.get_rates_with_date(base)
        return res["rates"]

    @classmethod
    async def convert(cls, amount: float, from_curr: str, to_curr: str) -> float:
        meta = await cls.convert_with_metadata(amount, from_curr, to_curr)
        return meta["converted_amount"] if meta["converted_amount"] is not None else amount

    @classmethod
    async def convert_with_metadata(cls, amount: float, from_curr: str, to_curr: str) -> Dict[str, Any]:
        fc = from_curr.upper()
        tc = to_curr.upper()
        orig = Decimal(str(amount))
        if fc == tc:
            return {
                "original_amount": float(orig),
                "original_currency": fc,
                "target_currency": tc,
                "conversion_rate": 1.0,
                "conversion_date": None,
                "converted_amount": float(orig),
                "source": "identity",
            }
        data = await cls.get_rates_with_date(fc)
        rate = data["rates"].get(tc)
        if rate is None:
            return {
                "original_amount": float(orig),
                "original_currency": fc,
                "target_currency": tc,
                "conversion_rate": None,
                "conversion_date": data.get("date"),
                "converted_amount": None,
                "source": "unavailable",
            }
        converted = (orig * Decimal(str(rate))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return {
            "original_amount": float(orig),
            "original_currency": fc,
            "target_currency": tc,
            "conversion_rate": float(rate),
            "conversion_date": data.get("date"),
            "converted_amount": float(converted),
            "source": data["source"],
        }
