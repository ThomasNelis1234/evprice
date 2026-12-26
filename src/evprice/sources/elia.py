"""Published Belgian day-ahead prices from Elia (the Belgian TSO), the data behind elia.be's price page.

Verified 2026-12-26:
  GET /auctionresultsqh/<YYYY-MM-DD>   (one Brussels calendar day per request)
  -> [{"dateTime": "2026-12-26T23:00:00Z", "price": 16.44, "isVisible": true}, ...]
  * 15-minute slot starts in UTC, EUR/MWh. A day without published results returns [].
  * Values for 2026-12-23 are identical to energy-charts.
  * No key needed, but undocumented: main.py falls back to energy-charts when it fails.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from ..http import JsonFetcher, SourceError
from ..models import ActualPrices

SOURCE_NAME = "elia.be"
ATTRIBUTION = "Day-aheadprijzen: Elia (elia.be)"


def parse(raw: dict[str, list], tz: ZoneInfo, fetched_at: datetime | None = None) -> ActualPrices:
    """Turn {day: response} into ActualPrices. Raises SourceError on anything malformed."""
    stamps: list[pd.Timestamp] = []
    prices: list[float] = []
    for day, items in raw.items():
        if not isinstance(items, list):
            raise SourceError(f"elia: response for {day} is not a list")
        for item in items:
            try:
                if item["price"] is None or item.get("isVisible") is False:
                    continue   # not published (yet): reported as missing, never filled in
                ts, price = pd.Timestamp(item["dateTime"]), float(item["price"])
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                raise SourceError(f"elia: malformed item {item!r}") from exc
            if ts.tzinfo is None:
                raise SourceError("elia: naive timestamp in response")
            stamps.append(ts.tz_convert("UTC"))
            prices.append(price)
    if not stamps:
        raise SourceError("elia: no prices returned")
    series = pd.Series(prices, index=pd.DatetimeIndex(stamps).tz_convert(tz), dtype="float64", name="price")
    if series.index.has_duplicates:
        raise SourceError("elia: duplicate timestamps")
    return ActualPrices(series, SOURCE_NAME, fetched_at or datetime.now(timezone.utc))


def load(fetcher: JsonFetcher, base_url: str, tz: ZoneInfo, first: date, last: date) -> tuple[ActualPrices, dict]:
    """Fetch every local day from first to last inclusive. Returns (prices, raw per day)."""
    raw = {}
    for n in range((last - first).days + 1):
        day = (first + timedelta(days=n)).isoformat()
        raw[day] = fetcher(f"{base_url}/auctionresultsqh/{day}", {})
    return parse(raw, tz), raw
