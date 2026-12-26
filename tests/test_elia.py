"""Elia as the main source of published prices, with energy-charts as fallback."""

import unittest
from datetime import date
from zoneinfo import ZoneInfo

from evprice.http import SourceError
from evprice.main import Outcome, run
from evprice.sources import elia
from evprice.timeutil import day_bounds, expected_index

from . import test_main                      # also puts scripts/ on sys.path
from .test_main import make_fake_fetcher
from .synth import price_shape

TZ = ZoneInfo("Europe/Brussels")


def elia_day(day: str) -> list[dict]:
    return [{"dateTime": s.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"), "price": price_shape(s), "isVisible": True}
            for s in expected_index(*day_bounds(date.fromisoformat(day), TZ))]


class TestElia(test_main.Harness):
    def go_with(self, now, on_elia, energy_charts_ok=True):
        n = self.at(now)
        base = make_fake_fetcher(self.cfg, n)
        calls = []

        def fetch(url, params):
            calls.append(url)
            if "elia.be" in url:
                return on_elia(url.rsplit("/", 1)[1])
            if "energy-charts" in url and not energy_charts_ok:
                raise SourceError("energy-charts down")
            return base(url, params)
        return run(self.cfg, fetch, n, sender=self.sender), calls

    def test_elia_alone_is_enough(self):
        outcome, calls = self.go_with("2026-12-26T14:20", elia_day, energy_charts_ok=False)
        self.assertEqual(outcome, Outcome.SENT)
        self.assertFalse(any("energy-charts" in c for c in calls))
        self.assertIn(elia.ATTRIBUTION, self.sent[0].get_body(("plain",)).get_content())

    def test_falls_back_to_energy_charts(self):
        def down(day):
            raise SourceError("elia down")
        outcome, _ = self.go_with("2026-12-26T14:20", down)
        self.assertEqual(outcome, Outcome.SENT)
        self.assertIn("energy-charts", self.sent[0].get_body(("plain",)).get_content())

    def test_tomorrow_not_published_waits(self):
        outcome, _ = self.go_with("2026-12-26T14:20", lambda d: [] if d == "2026-12-27" else elia_day(d))
        self.assertEqual(outcome, Outcome.SKIPPED)
        self.assertEqual(self.sent, [])

    def test_dst_days_and_malformed(self):
        for day, slots in (("2026-10-25", 100), ("2026-03-29", 92)):
            self.assertEqual(len(elia.parse({day: elia_day(day)}, TZ)), slots)
        for bad in ({"d": {}}, {"d": [{"price": 1}]}, {"d": []}):
            with self.assertRaises(SourceError):
                elia.parse(bad, TZ)
