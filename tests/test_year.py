"""Year-aware upcoming/past listing, Kuching dates, and no-JS HTML."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import event_dates  # noqa: E402

MYT = build.MYT
UTC = dt.timezone.utc


def at(year, month, day, hour=12, minute=0, tz=MYT):
    return dt.datetime(year, month, day, hour, minute, tzinfo=tz)


def card_ids(page: str) -> list[str]:
    return re.findall(r'<li class="event-card" id="([^"]+)"', page)


def event_ids_on(page: str) -> set[str]:
    return set(re.findall(r'data-event-id="([^"]+)"', page))


def visible_past_ids(page: str) -> set[str]:
    ids = set()
    for match in re.finditer(r'<li class="event-card" id="([^"]+)"([^>]*)>', page):
        if " hidden" not in match.group(2):
            ids.add(match.group(1))
    return ids


class DateRuleTests(unittest.TestCase):
    def setUp(self):
        self.events = {ev["id"]: ev for ev in build.load_events()}

    def test_last_day_is_still_upcoming(self):
        ev = self.events["sarawak-countdown-2027-2026"]
        self.assertEqual(event_dates.last_day(ev).isoformat(), "2026-12-31")
        self.assertTrue(event_dates.is_upcoming(ev, dt.date(2026, 12, 31)))
        self.assertTrue(event_dates.is_past(ev, dt.date(2027, 1, 1)))

    def test_running_event_stays_upcoming(self):
        ev = self.events["luna-lights-wonderland-miri-2026"]
        self.assertEqual(
            event_dates.listed_year_months(ev),
            [(2026, 12), (2027, 1), (2027, 2)],
        )
        self.assertTrue(event_dates.is_upcoming(ev, dt.date(2027, 1, 15)))
        self.assertTrue(event_dates.is_upcoming(ev, dt.date(2027, 2, 7)))
        self.assertTrue(event_dates.is_past(ev, dt.date(2027, 2, 8)))

    def test_undated_year_comes_from_id(self):
        sea = self.events["sea-games-2027-roadshow-and-torch-run-2027"]
        sadok = self.events["bukit-sadok-expedition-2026"]
        self.assertEqual(event_dates.tbc_year(sea), 2027)
        self.assertEqual(event_dates.listed_year_months(sea), [(2027, 3)])
        self.assertEqual(event_dates.last_day(sea).isoformat(), "2027-03-31")
        self.assertTrue(event_dates.is_upcoming(sea, dt.date(2027, 3, 31)))
        self.assertTrue(event_dates.is_past(sea, dt.date(2027, 4, 1)))
        self.assertEqual(event_dates.tbc_year(sadok), 2026)
        self.assertEqual(event_dates.listed_year_months(sadok), [(2026, 5)])
        self.assertTrue(event_dates.is_past(sadok, dt.date(2026, 6, 1)))

    def test_kuching_midnight_edge(self):
        before = at(2026, 12, 31, 15, 59, tz=UTC)
        after = at(2026, 12, 31, 16, 0, tz=UTC)
        self.assertEqual(event_dates.kuching_today(before), dt.date(2026, 12, 31))
        self.assertEqual(event_dates.kuching_today(after), dt.date(2027, 1, 1))
        html_before = build.render_index(build.load_events(), before)
        html_after = build.render_index(build.load_events(), after)
        self.assertIn('data-month-heading>December 2026</h2>', html_before)
        self.assertIn('data-month-heading>January 2027</h2>', html_after)


class ListingHtmlTests(unittest.TestCase):
    def setUp(self):
        self.events = build.load_events()

    def assert_partition(self, now):
        today = event_dates.kuching_today(now)
        home = build.render_index(self.events, now)
        past = build.render_past(self.events, now)
        upcoming_ids = {ev["id"] for ev in self.events if event_dates.is_upcoming(ev, today)}
        past_ids = {ev["id"] for ev in self.events if event_dates.is_past(ev, today)}
        self.assertEqual(upcoming_ids | past_ids, {ev["id"] for ev in self.events})
        self.assertFalse(upcoming_ids & past_ids)
        home_ids = event_ids_on(home)
        past_visible = visible_past_ids(past)
        self.assertEqual(home_ids, upcoming_ids)
        self.assertEqual(past_visible, past_ids)
        self.assertFalse(home_ids & past_visible)
        home_card_ids = card_ids(home)
        self.assertEqual(len(home_card_ids), len(set(home_card_ids)))
        past_card_ids = card_ids(past)
        self.assertEqual(len(past_card_ids), len(set(past_card_ids)))
        return home, past

    def test_key_kuching_dates(self):
        for stamp in (
            at(2026, 12, 29),
            at(2026, 12, 31),
            at(2027, 1, 1),
            at(2028, 1, 1),
        ):
            with self.subTest(stamp=stamp.isoformat()):
                self.assert_partition(stamp)

    def test_home_window_starts_at_current_month_and_covers_twelve(self):
        now = at(2026, 12, 29)
        home = build.render_index(self.events, now)
        tabs = re.findall(r'data-ym="([^"]+)"', home)
        self.assertGreaterEqual(len(tabs), 12)
        self.assertEqual(tabs[0], "2026-12")
        self.assertEqual(tabs[11], "2027-11")
        self.assertIn('data-month-heading>December 2026</h2>', home)
        self.assertIn("Past events", home)
        self.assertIn('href="past.html"', home)

    def test_luna_lights_lists_in_every_running_month(self):
        home = build.render_index(self.events, at(2026, 12, 29))
        self.assertIn('id="luna-lights-wonderland-miri-2026"', home)
        self.assertIn('id="luna-lights-wonderland-miri-2026--2027-01"', home)
        self.assertIn('id="luna-lights-wonderland-miri-2026--2027-02"', home)
        for key, heading in (
            ("2026-12", "December 2026"),
            ("2027-01", "January 2027"),
            ("2027-02", "February 2027"),
        ):
            panel = home.split(f'id="panel-{key}"', 1)[1].split("</ol>", 1)[0]
            self.assertIn("luna-lights-wonderland-miri-2026", panel, heading)
            cards = re.findall(r'class="event-card"', panel)
            tab = re.search(
                rf'data-ym="{key}"[^>]*aria-label="[^"]+, (\d+) events?"',
                home,
            )
            self.assertIsNotNone(tab, key)
            self.assertEqual(int(tab.group(1)), len(cards), key)

    def test_ended_earlier_in_current_month_leave_home(self):
        # Cat festival ended 4 Oct 2026, so on 15 Oct it is past.
        now = at(2026, 10, 15)
        home, past = self.assert_partition(now)
        self.assertNotIn("kuching-international-cat-festival-2026", event_ids_on(home))
        self.assertIn("kuching-international-cat-festival-2026", visible_past_ids(past))

    def test_undated_events_on_the_right_pages(self):
        home_dec = build.render_index(self.events, at(2026, 12, 29))
        past_dec = build.render_past(self.events, at(2026, 12, 29))
        self.assertNotIn("bukit-sadok-expedition-2026", event_ids_on(home_dec))
        self.assertIn("bukit-sadok-expedition-2026", visible_past_ids(past_dec))
        self.assertIn("sea-games-2027-roadshow-and-torch-run-2027", event_ids_on(home_dec))
        march = home_dec.split('id="panel-2027-03"', 1)[1].split("</ol>", 1)[0]
        self.assertIn("sea-games-2027-roadshow-and-torch-run-2027", march)
        self.assertIn('class="event-when">TBC<', march)
        ids = re.findall(r'data-event-id="([^"]+)"', march)
        self.assertEqual(ids[-1], "sea-games-2027-roadshow-and-torch-run-2027")

    def test_past_page_groups_newest_month_first_and_lists_once(self):
        past = build.render_past(self.events, at(2026, 12, 29))
        groups = re.findall(r'data-past-month="([^"]+)"', past)
        self.assertEqual(groups, sorted(groups, reverse=True))
        self.assertEqual(groups[0], "2026-12")
        self.assertIn('href="./">Upcoming events</a>', past)
        self.assertEqual(len(visible_past_ids(past)), 130)
        # Hidden upcoming store keeps JS rollover possible without a rebuild.
        self.assertIn("data-past-store", past)
        self.assertIn('data-event-id="luna-lights-wonderland-miri-2026"', past)

    def test_no_js_html_matches_build_date(self):
        now = at(2026, 12, 29)
        home = build.render_index(self.events, now)
        past = build.render_past(self.events, now)
        # Build HTML must not pre-apply events-ready; the fail-open timeout
        # script may mention the class name without adding it to <html>.
        self.assertNotRegex(home, r"<html\b[^>]*\bevents-ready\b")
        self.assertIn('classList.add("events-ready")', home)
        self.assertIn('data-build-date="2026-12-29"', home)
        self.assertIn('id="panel-2026-12"', home)
        self.assertNotRegex(home, r'id="panel-2026-12"[^>]* hidden')
        self.assertIn("No events listed for", home)
        self.assertIn("<h1>Past events</h1>", past)
        self.assertIn("December 2026", past)

    def test_empty_month_keeps_existing_empty_style(self):
        home = build.render_index(self.events, at(2028, 1, 1))
        self.assertIn('class="event-empty">No events listed for January 2028 yet.</li>', home)
        self.assertEqual(home.count('class="event-card"'), 0)

    def test_build_can_inject_now_without_a_visitor_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dist"
            build.build(out, at(2026, 12, 29))
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-build-date="2026-12-29"', home)
            js = (out / "events.js").read_text(encoding="utf-8")
            self.assertNotIn("EVENTS_NOW", js)
            self.assertNotIn("now=", js)
            self.assertNotRegex(js, r"params\.get\([\"']now[\"']\)")

    def test_sitemap_includes_past_page(self):
        xml = build.render_sitemap(self.events, at(2026, 12, 29))
        self.assertIn("<loc>https://events.sarawak.news/past.html</loc>", xml)
        self.assertEqual(xml.count("<url>"), 3)


if __name__ == "__main__":
    unittest.main()
