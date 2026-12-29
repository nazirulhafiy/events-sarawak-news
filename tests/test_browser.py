"""Real-browser checks for Kuching date rollover, links, and no-JS HTML."""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import build  # noqa: E402
from chrome_cdp import launch, wait_http  # noqa: E402

MYT = build.MYT
BUILD_NOW = dt.datetime(2026, 12, 29, 12, 0, tzinfo=MYT)


class BrowserFixture(unittest.TestCase):
    dist: Path
    http: subprocess.Popen
    port: int
    debug_port: int

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls._tmp.name) / "dist"
        build.build(cls.dist, BUILD_NOW)
        cls.port = 4181
        cls.debug_port = 9231
        cls.http = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(cls.port), "-d", str(cls.dist)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{cls.port}/")

    @classmethod
    def tearDownClass(cls):
        cls.http.terminate()
        try:
            cls.http.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.http.kill()
        cls._tmp.cleanup()

    def open_page(self, clock_utc: str | None, disable_js: bool = False):
        page = launch(self.debug_port)
        if disable_js:
            page.disable_javascript()
        elif clock_utc:
            page.freeze_clock(clock_utc)
        return page

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"


# 29 Dec 2026 12:00 Kuching = 04:00 UTC
CLOCK_29_DEC = "2026-12-29T04:00:00Z"
# 31 Dec 2026 12:00 Kuching
CLOCK_31_DEC = "2026-12-31T04:00:00Z"
# 1 Jan 2027 00:30 Kuching = 31 Dec 2026 16:30 UTC
CLOCK_1_JAN_2027 = "2026-12-31T16:30:00Z"
# 1 Jan 2028 12:00 Kuching
CLOCK_1_JAN_2028 = "2028-01-01T04:00:00Z"
# 31 Dec 2026 23:30 Kuching still 2026
CLOCK_31_DEC_LATE = "2026-12-31T15:30:00Z"


class BrowserRolloverTests(BrowserFixture):
    def test_build_dated_29_dec_viewed_on_1_jan_2027(self):
        page = self.open_page(CLOCK_1_JAN_2027)
        try:
            page.goto(self.url("/"))
            state = page.eval(
                """
                (() => {
                  const tabs = [...document.querySelectorAll('[data-ym]')].map(b => b.dataset.ym);
                  const heading = document.querySelector('[data-month-heading]')?.textContent;
                  const countdown = !!document.querySelector('[data-event-id="sarawak-countdown-2027-2026"]');
                  const luna = [...document.querySelectorAll('[data-event-id="luna-lights-wonderland-miri-2026"]')]
                    .map(c => c.closest('[data-panel]')?.dataset.panel);
                  const sea = document.querySelector('[data-event-id="sea-games-2027-roadshow-and-torch-run-2027"]');
                  return {tabs, heading, countdown, luna, seaMonth: sea && sea.closest('[data-panel]')?.dataset.panel,
                          ready: document.documentElement.classList.contains('events-ready')};
                })()
                """
            )
            self.assertTrue(state["ready"])
            self.assertEqual(state["heading"], "January 2027")
            self.assertEqual(state["tabs"][0], "2027-01")
            self.assertGreaterEqual(len(state["tabs"]), 12)
            self.assertFalse(state["countdown"])
            self.assertEqual(state["luna"], ["2027-01", "2027-02"])
            self.assertEqual(state["seaMonth"], "2027-03")
            page.goto(self.url("/past.html"))
            past = page.eval(
                """
                (() => {
                  const groups = [...document.querySelectorAll('[data-past-month]')].map(s => s.dataset.pastMonth);
                  const countdown = !!document.getElementById('sarawak-countdown-2027-2026');
                  const luna = !!document.getElementById('luna-lights-wonderland-miri-2026');
                  return {groups, countdown, luna, first: groups[0]};
                })()
                """
            )
            self.assertEqual(past["first"], "2026-12")
            self.assertTrue(past["countdown"])
            self.assertFalse(past["luna"])
        finally:
            page.close()

    def test_build_dated_29_dec_viewed_on_1_jan_2028(self):
        page = self.open_page(CLOCK_1_JAN_2028)
        try:
            page.goto(self.url("/"))
            state = page.eval(
                """
                (() => {
                  const tabs = [...document.querySelectorAll('[data-ym]')].map(b => b.dataset.ym);
                  const heading = document.querySelector('[data-month-heading]')?.textContent;
                  const cards = document.querySelectorAll('.event-card').length;
                  const empty = document.querySelector('.event-empty')?.textContent;
                  return {tabs, heading, cards, empty};
                })()
                """
            )
            self.assertEqual(state["heading"], "January 2028")
            self.assertEqual(state["tabs"][0], "2028-01")
            self.assertEqual(state["tabs"][-1], "2028-12")
            self.assertEqual(state["cards"], 0)
            self.assertIn("January 2028", state["empty"])
            page.goto(self.url("/past.html"))
            past = page.eval(
                """
                (() => ({
                  cards: [...document.querySelectorAll('.event-card')].filter(c => !c.hidden).length,
                  luna: !!document.getElementById('luna-lights-wonderland-miri-2026'),
                  sea: !!document.getElementById('sea-games-2027-roadshow-and-torch-run-2027'),
                  first: document.querySelector('[data-past-month]')?.dataset.pastMonth
                }))()
                """
            )
            self.assertEqual(past["cards"], 172)
            self.assertTrue(past["luna"])
            self.assertTrue(past["sea"])
            self.assertEqual(past["first"], "2027-09")
        finally:
            page.close()

    def test_last_day_versus_day_after_in_browser(self):
        page = self.open_page(CLOCK_31_DEC)
        try:
            page.goto(self.url("/"))
            on_last = page.eval(
                """!!document.querySelector('[data-event-id="sarawak-countdown-2027-2026"]')"""
            )
            self.assertTrue(on_last)
        finally:
            page.close()
        page = self.open_page(CLOCK_1_JAN_2027)
        try:
            page.goto(self.url("/"))
            day_after = page.eval(
                """!!document.querySelector('[data-event-id="sarawak-countdown-2027-2026"]')"""
            )
            self.assertFalse(day_after)
        finally:
            page.close()

    def test_kuching_midnight_edge_in_browser(self):
        page = self.open_page(CLOCK_31_DEC_LATE)
        try:
            page.goto(self.url("/"))
            heading = page.eval("document.querySelector('[data-month-heading]')?.textContent")
            self.assertEqual(heading, "December 2026")
        finally:
            page.close()
        page = self.open_page(CLOCK_1_JAN_2027)
        try:
            page.goto(self.url("/"))
            heading = page.eval("document.querySelector('[data-month-heading]')?.textContent")
            self.assertEqual(heading, "January 2027")
        finally:
            page.close()

    def test_month_query_type_filter_and_invalid_month(self):
        page = self.open_page(CLOCK_29_DEC)
        try:
            page.goto(self.url("/?month=3"))
            selected = page.eval(
                """document.querySelector('[data-ym][aria-selected="true"]')?.dataset.ym"""
            )
            heading = page.eval("document.querySelector('[data-month-heading]')?.textContent")
            self.assertEqual(selected, "2027-03")
            self.assertEqual(heading, "March 2027")
            page.goto(self.url("/?month=99"))
            selected = page.eval(
                """document.querySelector('[data-ym][aria-selected="true"]')?.dataset.ym"""
            )
            self.assertEqual(selected, "2026-12")
            page.goto(self.url("/?event_type=concert&month=1"))
            state = page.eval(
                """
                (() => {
                  const selected = document.querySelector('[data-ym][aria-selected="true"]')?.dataset.ym;
                  const visible = [...document.querySelectorAll('#panel-' + selected + ' .event-card')]
                    .filter(c => !c.hidden)
                    .map(c => c.dataset.eventType);
                  return {selected, visible};
                })()
                """
            )
            self.assertEqual(state["selected"], "2027-01")
            self.assertTrue(state["visible"])
            self.assertTrue(all(kind == "concert" for kind in state["visible"]))
            page.goto(self.url("/past.html?event_type=sports"))
            kinds = page.eval(
                """
                [...document.querySelectorAll('.event-card')].filter(c => !c.hidden)
                  .map(c => c.dataset.eventType)
                """
            )
            self.assertTrue(kinds)
            self.assertTrue(all(kind == "sports" for kind in kinds))
        finally:
            page.close()

    def test_old_hash_links_reach_past_events(self):
        page = self.open_page(CLOCK_29_DEC)
        try:
            page.goto(self.url("/#bukit-sadok-expedition-2026"), wait=1.2)
            href = page.eval("location.pathname + location.hash")
            self.assertIn("past.html", href)
            self.assertIn("bukit-sadok-expedition-2026", href)
            found = page.eval("!!document.getElementById('bukit-sadok-expedition-2026')")
            self.assertTrue(found)
            page.goto(self.url("/#luna-lights-wonderland-miri-2026"), wait=1.0)
            home = page.eval(
                """
                (() => {
                  const card = document.getElementById('luna-lights-wonderland-miri-2026');
                  return {found: !!card, month: card && card.closest('[data-panel]')?.dataset.panel};
                })()
                """
            )
            self.assertTrue(home["found"])
            self.assertEqual(home["month"], "2026-12")
        finally:
            page.close()

    def test_keyboard_arrows_and_no_town_search(self):
        page = self.open_page(CLOCK_29_DEC)
        try:
            page.goto(self.url("/"))
            page.eval(
                """
                document.querySelector('[data-months]').dispatchEvent(
                  new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true})
                )
                """
            )
            selected = page.eval(
                """document.querySelector('[data-ym][aria-selected="true"]')?.dataset.ym"""
            )
            self.assertEqual(selected, "2027-01")
            search = page.eval(
                """
                ({
                  town: !!document.querySelector('[data-town], [name=town], input[type=search]'),
                  division: !!document.querySelector('[data-division]')
                })
                """
            )
            self.assertFalse(search["town"])
            self.assertFalse(search["division"])
        finally:
            page.close()

    def test_no_js_pages_match_build_date(self):
        page = self.open_page(None, disable_js=True)
        try:
            page.goto(self.url("/"))
            home = page.eval(
                """
                (() => ({
                  heading: document.querySelector('[data-month-heading]')?.textContent,
                  firstTab: document.querySelector('[data-ym]')?.dataset.ym,
                  countdown: !!document.getElementById('sarawak-countdown-2027-2026')
                    || !!document.querySelector('[data-event-id="sarawak-countdown-2027-2026"]'),
                  jsClass: document.documentElement.classList.contains('js'),
                  pastLink: !!document.querySelector('a[href="past.html"]')
                }))()
                """
            )
            # With script execution disabled, even the inline theme/js class
            # script does not run, so the build-time HTML is what a no-JS
            # visitor sees.
            self.assertEqual(home["heading"], "December 2026")
            self.assertEqual(home["firstTab"], "2026-12")
            self.assertTrue(home["countdown"])
            self.assertTrue(home["pastLink"])
            page.goto(self.url("/past.html"))
            past = page.eval(
                """
                (() => ({
                  heading: document.querySelector('h1')?.textContent,
                  bukit: !!document.getElementById('bukit-sadok-expedition-2026'),
                  lunaVisible: (() => {
                    const card = document.querySelector('[data-event-id="luna-lights-wonderland-miri-2026"]');
                    return !!(card && !card.hidden && !card.closest('[hidden]'));
                  })()
                }))()
                """
            )
            self.assertEqual(past["heading"], "Past events")
            self.assertTrue(past["bukit"])
            self.assertFalse(past["lunaVisible"])
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
