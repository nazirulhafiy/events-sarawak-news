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

MYT = build.MYT


class DataTests(unittest.TestCase):
    def setUp(self):
        self.events = build.load_events()

    def test_count_and_fields(self):
        self.assertEqual(len(self.events), 172)
        for ev in self.events:
            for k in ("id", "name", "month", "division", "summary", "date_tbc"):
                self.assertIn(k, ev)
            self.assertTrue(1 <= ev["month"] <= 12)

    def test_unique_ids(self):
        ids = [ev["id"] for ev in self.events]
        self.assertEqual(len(ids), len(set(ids)))

    def test_dates_valid_and_ordered(self):
        for ev in self.events:
            if ev["start_date"] and not ev["date_tbc"]:
                s = dt.date.fromisoformat(ev["start_date"])
                self.assertIn(s.year, (2026, 2027))
                self.assertEqual(s.month, ev["month"], ev["id"])
                if ev["end_date"]:
                    self.assertGreaterEqual(dt.date.fromisoformat(ev["end_date"]), s)

    def test_month_counts_match_review(self):
        c = build.month_counts(self.events)
        self.assertEqual([c[m] for m in range(1, 13)], [17, 3, 6, 18, 15, 15, 15, 12, 21, 11, 16, 23])


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.events = build.load_events()
        self.now = dt.datetime(2026, 10, 15, 22, 0, tzinfo=MYT)
        self.html = build.render_index(self.events, self.now)

    def test_default_month_uses_myt(self):
        # 16:30 UTC on 31 Oct is already 1 Nov in Kuching.
        utc = dt.datetime(2026, 10, 31, 16, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(build.default_month(utc), (2026, 11))
        self.assertEqual(build.default_month(dt.datetime(2025, 6, 1, tzinfo=MYT)), (2025, 6))
        self.assertEqual(build.default_month(dt.datetime(2027, 6, 1, tzinfo=MYT)), (2027, 6))
        # UTC/Kuching midnight: 16:00 UTC on 31 Dec is already 1 Jan in Kuching.
        self.assertEqual(
            build.default_month(dt.datetime(2026, 12, 31, 16, 0, tzinfo=dt.timezone.utc)),
            (2027, 1),
        )
        self.assertEqual(
            build.default_month(dt.datetime(2026, 12, 31, 15, 59, tzinfo=dt.timezone.utc)),
            (2026, 12),
        )

    def test_tabs_have_counts_and_current_selected(self):
        tabs = re.findall(r'<button type="button" role="tab".*?</button>', self.html)
        self.assertGreaterEqual(len(tabs), 12)
        self.assertIn('aria-selected="true"', tabs[0])
        self.assertIn('data-ym="2026-10"', tabs[0])
        self.assertIn('>Oct 2026 <span class="category-filter-count" aria-hidden="true">9</span>', tabs[0])
        self.assertIn('aria-label="October 2026, 9 events"', tabs[0])
        self.assertEqual(sum('aria-selected="true"' in t for t in tabs), 1)
        self.assertIn("2027", self.html)
        self.assertIn('data-month-heading>October 2026</h2>', self.html)

    def test_only_current_panel_visible(self):
        panels = re.findall(r'<ol class="event-list"[^>]*data-panel="[^"]+"[^>]*>', self.html)
        self.assertGreaterEqual(len(panels), 12)
        visible = [p for p in panels if " hidden" not in p]
        self.assertEqual(len(visible), 1)
        self.assertIn('data-panel="2026-10"', visible[0])

    def test_all_events_rendered(self):
        # Home lists upcoming cards only; a running multi-month event is copied
        # into every listed month, so the card count can exceed unique events.
        self.assertEqual(self.html.count('class="event-card"'), 96)
        self.assertEqual(self.html.count('class="event-type"'), 96)
        past = build.render_past(self.events, self.now)
        self.assertEqual(past.count('class="event-card"'), 172)

    def test_no_event_note_or_division_filter(self):
        self.assertNotIn('class="event-note"', self.html)
        self.assertNotIn("data-division", self.html)
        self.assertNotIn("Browse by division", self.html)

    def test_footer_categories_and_card_type_data(self):
        self.assertIn('site-footer-main site-footer-main--column-stacks', self.html)
        self.assertIn('site-footer-categories site-footer-grid-categories', self.html)
        self.assertIn('site-footer-grid-brand-cell', self.html)
        self.assertIn('site-footer-grid-stack-left', self.html)
        self.assertIn('site-footer-grid-stack-right', self.html)
        self.assertIn('class="site-footer-grid-explore-divider"', self.html)
        self.assertNotIn('site-footer-grid-rule', self.html)
        self.assertIn('<h2>Hub</h2>', self.html)
        self.assertIn('aria-label="Hub"', self.html)
        self.assertNotIn('<h2>Sarawak News</h2>', self.html)
        self.assertIn('class="site-footer-categories-title">Categories</h2>', self.html)
        self.assertIn(
            '<a class="site-footer-link" href="mailto:contact@sarawak.news">Contact</a>',
            self.html,
        )
        self.assertIn('<a class="site-footer-link" href="https://sarawak.news/">', self.html)
        self.assertIn(
            '<a class="site-footer-link" href="https://ai.sarawak.news/">',
            self.html,
        )
        self.assertIn(
            '<a class="site-footer-link" href="https://bantuan.sarawak.news/">'
            f"Bantuan</a>{build.BETA_BADGE_HTML}",
            self.html,
        )
        self.assertNotIn(
            '<a class="site-footer-link" href="https://events.sarawak.news/">',
            self.html,
        )
        # Hub BETA only on Events/Bantuan when present — not Sarawak or AI.
        self.assertNotIn(
            '<a class="site-footer-link" href="https://sarawak.news/">'
            f"Sarawak</a>{build.BETA_BADGE_HTML}",
            self.html,
        )
        self.assertNotIn(
            '<a class="site-footer-link" href="https://ai.sarawak.news/">'
            f"AI</a>{build.BETA_BADGE_HTML}",
            self.html,
        )
        # Header brand BETA + Hub Bantuan BETA (Events self-link omitted).
        self.assertEqual(self.html.count(build.BETA_BADGE_HTML), 2)
        self.assertNotIn("nofollow", self.html)
        for kind, label in (
            ("festival", "Festival"),
            ("sports", "Sports"),
            ("cultural", "Cultural"),
            ("concert", "Concert"),
        ):
            self.assertIn(f'href="/?event_type={kind}">{label}</a>', self.html)
        self.assertEqual(self.html.count('data-event-type="'), 96)
        about = build.render_about(self.events, self.now)
        self.assertIn('href="/?event_type=festival">Festival</a>', about)
        self.assertIn(
            '<a class="site-footer-link" href="mailto:contact@sarawak.news">Contact</a>',
            about,
        )

    def test_cloudflare_and_ga4_in_head(self):
        site = json.loads(build.SITE_CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(site["ga4_measurement_id"], "G-P7Y5Z19Q46")
        for key in ("title", "tagline", "description", "about_lead"):
            self.assertIn(key, site)
            self.assertTrue(isinstance(site[key], str) and site[key].strip())
        registry = build.analytics_registry()
        self.assertEqual(registry.primary_ga4_id(), "G-P7Y5Z19Q46")
        self.assertEqual(registry.primary_cf_token(), "092a061973fc4d899cd2e4b52952af89")
        self.assertEqual(registry.internal_cookie, "sn_internal")
        self.assertEqual(build.assert_site_ga_matches_registry(registry), "G-P7Y5Z19Q46")
        copy = build.load_site()
        self.assertIn(f'<h1>{copy["tagline"]}</h1>', self.html)
        self.assertIn(f'<p class="brief-deck">{copy["description"]}</p>', self.html)
        self.assertIn(
            f'content="{copy["description"].rstrip(".")}, listed by month."',
            self.html,
        )
        self.assertIn(f'property="og:site_name" content="{copy["title"]}"', self.html)
        head, _, body = self.html.partition("</head>")
        self.assertIn(build.ANALYTICS_LOADER_ATTR, head)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", head)
        self.assertIn("092a061973fc4d899cd2e4b52952af89", head)
        self.assertIn("sn_internal", head)
        self.assertIn("traffic_type", head)
        self.assertIn("events.sarawak.news", head)
        self.assertIn('content="index,follow"', head)
        self.assertNotIn("noindex", head)
        self.assertIn('<link rel="canonical" href="https://events.sarawak.news/" />', head)
        self.assertIn("G-P7Y5Z19Q46", head)
        self.assertIn("googletagmanager.com/gtag/js", head)
        self.assertNotIn("googletagmanager", body)
        self.assertIn('data-back-to-top aria-label="Back to top"', self.html)
        about = build.render_about(self.events, self.now)
        about_head, _, _ = about.partition("</head>")
        self.assertIn(build.ANALYTICS_LOADER_ATTR, about_head)
        self.assertIn("G-P7Y5Z19Q46", about_head)
        self.assertIn("static.cloudflareinsights.com/beacon.min.js", about_head)

    def test_404_is_branded_not_about(self):
        page = build.render_404(self.events, self.now)
        head, _, _ = page.partition("</head>")
        copy = build.load_site()
        self.assertIn("<h1>Page not found</h1>", page)
        self.assertIn(f"<title>Page not found · {copy['title']}</title>", page)
        self.assertNotIn("About · Events Sarawak", page)
        self.assertNotIn("<h1>About ", page)
        self.assertIn('content="noindex"', head)
        self.assertIn('href="/style.css"', head)
        self.assertIn('src="/icons/nav-mark-transparent.svg"', page)
        self.assertIn('href="/">Back to home</a>', page)
        self.assertIn(
            "The page you&#x27;re looking for doesn&#x27;t exist or has moved.",
            page,
        )
        self.assertIn(build.ANALYTICS_LOADER_ATTR, head)

    def test_internal_query_accepts_one_trailing_stray(self):
        """Mirror the loader regex: 1, or 1 + one of ` . ) ]."""
        from urllib.parse import parse_qs

        loader = build.render_analytics_loader()
        self.assertIn("/^1[`.)\\]]?$/.test(q.get('internal')||'')", loader)
        pattern = re.compile(r"^1[`.)\]]?$")
        accept = ("1", "1`", "1.", "1)", "1]")
        reject = ("10", "1x", "1``", "2", "1 ", "", "11", "1[")
        for value in accept:
            self.assertTrue(pattern.fullmatch(value), value)
        for value in reject:
            self.assertIsNone(pattern.fullmatch(value), value)
        # URLSearchParams decoding used by the loader (?internal=1%60 → 1`).
        self.assertEqual(parse_qs("internal=1%60")["internal"][0], "1`")
        self.assertTrue(pattern.fullmatch(parse_qs("internal=1%60")["internal"][0]))
        self.assertTrue(pattern.fullmatch(parse_qs("internal=1.")["internal"][0]))
        self.assertIsNone(pattern.fullmatch(parse_qs("internal=10")["internal"][0]))

    def test_site_ga_must_match_analytics_registry(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            copy = build.load_site()
            payload = {"ga4_measurement_id": "", **copy}
            (root / "site.json").write_text(json.dumps(payload), encoding="utf-8")
            original = build.SITE_CONFIG
            build.SITE_CONFIG = root / "site.json"
            try:
                with self.assertRaises(SystemExit) as ctx:
                    build.assert_site_ga_matches_registry()
                self.assertIn("must match data/analytics.json", str(ctx.exception))
            finally:
                build.SITE_CONFIG = original

    def test_date_labels(self):
        self.assertEqual(
            build.meta_date({"start_date": "2026-10-15", "end_date": None, "month": 10, "date_tbc": False}),
            ("15 OCT 2026", "2026-10-15"),
        )
        self.assertEqual(
            build.meta_date({"start_date": "2026-10-02", "end_date": "2026-10-04", "month": 10, "date_tbc": False})[0],
            "2\u20134 OCT 2026",
        )
        self.assertEqual(
            build.meta_date({"start_date": "2026-07-22", "end_date": "2026-08-16", "month": 7, "date_tbc": False})[0],
            "22 JUL\u201316 AUG 2026",
        )
        self.assertEqual(
            build.meta_date({"start_date": "2026-12-30", "end_date": "2027-01-02", "month": 12, "date_tbc": False})[0],
            "30 DEC 2026\u20132 JAN 2027",
        )
        self.assertEqual(
            build.meta_date({"start_date": None, "end_date": None, "month": 5, "date_tbc": True}),
            ("TBC", None),
        )

    def test_meta_row_is_date_and_place_only(self):
        card = build.render_card({
            "id": "x", "name": "Regatta", "month": 10,
            "start_date": "2026-10-02", "end_date": "2026-10-04", "date_tbc": False,
            "summary": "A river race.", "venue": "Waterfront", "town": "Bau", "division": "Kuching",
        })
        self.assertIn('class="event-meta-row"', card)
        self.assertIn(">2\u20134 OCT 2026<", card)
        self.assertIn('datetime="2026-10-02"', card)
        self.assertIn('class="event-place-label">Bau<', card)
        self.assertNotIn("event-place-label\">Kuching", card)
        self.assertNotIn("event-date", card)
        self.assertNotIn("event-chip", card)
        self.assertNotIn("event-type", card)
        self.assertNotIn("story-section", card)
        self.assertNotIn("story-source", card)
        typed = build.render_card({
            "id": "r", "name": "Regatta", "month": 10,
            "start_date": "2026-10-30", "end_date": "2026-11-01", "date_tbc": False,
            "summary": "A river regatta.", "venue": "Waterfront", "town": "Kuching",
            "division": "Kuching", "event_type": "sports",
        })
        self.assertIn('class="event-type">sports<', typed)
        self.assertIn('class="event-place-label">Kuching<', typed)
        fallback = build.render_card({
            "id": "undated-miri-walk-2026", "name": "Undated", "month": 5,
            "start_date": None, "end_date": None, "date_tbc": True,
            "summary": "Date not fixed.", "venue": "", "town": "", "division": "Miri",
        })
        self.assertIn('class="event-when">TBC<', fallback)
        self.assertIn('class="event-place-label">Miri<', fallback)
        self.assertNotIn("<time", fallback)
        linked = build.render_card({
            "id": "z", "name": "Mart", "month": 8,
            "start_date": "2026-08-18", "end_date": "2026-08-20", "date_tbc": False,
            "summary": "A travel mart.", "venue": "BCCK", "town": "Kuching", "division": "Kuching",
            "official_url": "https://www.pata.org/pata-travel-mart-2026",
        })
        self.assertIn('class="event-link" href="https://www.pata.org/pata-travel-mart-2026"', linked)
        self.assertIn('tabindex="0"', linked)
        self.assertIn('aria-label="Open event: Mart"', linked)
        self.assertNotIn("Official site", linked)
        self.assertNotIn("event-links", linked)
        self.assertIn("Venue", linked)
        self.assertIn("A travel mart.", linked)
        plain = build.render_card({
            "id": "plain", "name": "Walk", "month": 1,
            "start_date": "2026-01-01", "end_date": "2026-01-01", "date_tbc": False,
            "summary": "A walk.", "venue": "Park", "town": "Kuching", "division": "Kuching",
        })
        self.assertNotIn("event-link", plain)
        self.assertNotIn("tabindex=", plain)

    def test_card_type_and_hover_only_when_linked(self):
        css = (build.SITE / "events.css").read_text()
        self.assertIn(
            ".event-name { margin: 0; font-size: 17px; font-weight: 800; line-height: 1.35; letter-spacing: -.012em; }",
            css,
        )
        self.assertIn(
            ".event-sum { margin: 8px 0; color: var(--muted); font-size: 13px; line-height: 1.55; }",
            css,
        )
        self.assertNotIn(".event-name { font-size: 18px; }", css)
        self.assertIn(".event-card:has(.event-link):hover", css)
        self.assertIn(".js .event-card:not(.is-revealed)", css)
        self.assertIn("animation: story-reveal .7s cubic-bezier(.22, 1, .36, 1) both", css)
        self.assertNotIn(".event-card:hover {", css)
        self.assertNotIn("event-links", css)

    def test_info_link_and_hover_when_either_url_is_set(self):
        css = (build.SITE / "events.css").read_text()
        js = (build.SITE / "events.js").read_text()
        self.assertIn(".event-card:has(.event-link):hover", css)
        self.assertIn("IntersectionObserver", js)
        self.assertIn("is-revealed", js)
        self.assertNotIn(".event-card:hover {", css)
        self.assertNotIn("Official site", self.html)
        self.assertNotIn("More information", self.html)
        self.assertEqual(self.html.count('class="event-link"'), 96)
        self.assertIn(
            'href="https://suarasarawak.my/muaythai-piala-premier-sarawak-2026-pertembungan-300-peserta-di-bintulu/"',
            self.html,
        )
        self.assertIn('href="https://www.santubongtrail.com/"', self.html)
        self.assertNotIn("intourcams.my", self.html)
        self.assertIn(
            'href="https://limbang.sarawak.gov.my/web/subpage/news_view/941"',
            self.html,
        )
        self.assertNotIn("Suara Sarawak", self.html)
        self.assertNotIn("Borneo Post", self.html)
        past = build.render_past(self.events, self.now)
        self.assertIn(
            'href="https://suarasarawak.my/festival-kucing-antarabangsa-bakal-berlangsung-oktober-ini/"',
            past,
        )
        self.assertIn(
            'href="https://suarasarawak.my/karnival-siburan-platform-ketengah-produk-budaya-tempatan/"',
            past,
        )
        cat = past.split('id="kuching-international-cat-festival-2026"', 1)[1].split("</li>", 1)[0]
        self.assertIn('class="event-link"', cat)
        self.assertNotIn("More information", cat)
        self.assertNotIn("Official site", cat)

    def test_undated_sorted_last(self):
        may = sorted([e for e in self.events if e["month"] == 5], key=build.sort_key)
        self.assertEqual(may[-1]["id"], "bukit-sadok-expedition-2026")
        may_now = dt.datetime(2026, 5, 15, 12, 0, tzinfo=MYT)
        html = build.render_index(self.events, may_now)
        panel = html.split('id="panel-2026-05"', 1)[1].split("</ol>", 1)[0]
        ids = re.findall(r'data-event-id="([^"]+)"', panel)
        self.assertEqual(ids[-1], "bukit-sadok-expedition-2026")

    def test_escaping(self):
        card = build.render_card({"id": "escaped-undated-2026", "name": "A <b>&", "month": 1, "start_date": None, "end_date": None,
                                  "date_tbc": True, "summary": "", "venue": "", "town": "<i>", "division": "", "organiser": ""})
        self.assertIn("A &lt;b&gt;&amp;", card)
        self.assertIn("&lt;i&gt;", card)
        self.assertNotIn("event-place-label\"><i>", card)

    def test_footer_includes_crawlable_hub_cross_link(self):
        self.assertIn(
            '<a class="site-footer-link" href="https://sarawak.news/">',
            self.html,
        )

    def test_hidden_panels_not_overridden_by_css(self):
        css = (build.SITE / "events.css").read_text()
        self.assertIn(".event-list[hidden] { display: none; }", css)

    def test_build_writes_dist(self):
        with tempfile.TemporaryDirectory() as d:
            out = build.build(Path(d) / "dist", self.now)
            for f in (
                "index.html",
                "past.html",
                "about.html",
                "style.css",
                "events.css",
                "app.js",
                "events.js",
                "fonts/Geist-Variable.woff2",
                "icons/nav-mark-transparent.svg",
                "icons/nav-mark-transparent-dark.svg",
            ):
                self.assertTrue((out / f).exists(), f)
            icons = build.SITE / "icons"
            self.assertEqual(
                (out / "icons" / "nav-mark-transparent.svg").read_bytes(),
                (icons / "nav-mark-transparent.svg").read_bytes(),
            )
            self.assertEqual(
                (out / "icons" / "nav-mark-transparent-dark.svg").read_bytes(),
                (icons / "nav-mark-transparent-dark.svg").read_bytes(),
            )
            self.assertEqual((out / "CNAME").read_text(encoding="utf-8"), "events.sarawak.news\n")
            robots = (out / "robots.txt").read_text(encoding="utf-8")
            self.assertEqual(
                robots,
                "User-agent: *\nAllow: /\nSitemap: https://events.sarawak.news/sitemap.xml\n",
            )
            self.assertNotIn("noindex", robots)
            sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn("<loc>https://events.sarawak.news/</loc>", sitemap)
            self.assertIn("<loc>https://events.sarawak.news/past.html</loc>", sitemap)
            self.assertIn("<loc>https://events.sarawak.news/about.html</loc>", sitemap)
            self.assertEqual(sitemap.count("<url>"), 3)
            expected_lastmod = build.sitemap_lastmod(self.events, self.now)
            self.assertIn(f"<lastmod>{expected_lastmod}</lastmod>", sitemap)
            self.assertNotIn("404.html", sitemap)
            index = (out / "index.html").read_text(encoding="utf-8")
            about = (out / "about.html").read_text(encoding="utf-8")
            self.assertNotIn("brief-about", index)
            self.assertNotIn("About this listing", index)
            self.assertIn('id="about-network"', about)
            network = about.split('id="about-network"', 1)[1].split("</ul>", 1)[0]
            self.assertIn('href="https://sarawak.news/"', network)
            self.assertIn('href="https://ai.sarawak.news/"', network)
            self.assertIn('href="https://bantuan.sarawak.news/"', network)
            self.assertNotIn("about.html", network)
            self.assertNotIn(" · <a href=", network)
            self.assertNotIn("pcds2030", about.lower())
            canonicals = {
                "index.html": "https://events.sarawak.news/",
                "past.html": "https://events.sarawak.news/past.html",
                "about.html": "https://events.sarawak.news/about.html",
            }
            past = (out / "past.html").read_text(encoding="utf-8")
            self.assertIn("<h1>Past events</h1>", past)
            self.assertIn('href="./">Upcoming events</a>', past)
            self.assertIn('content="index,follow"', past.partition("</head>")[0])
            for name, canonical in canonicals.items():
                page = (out / name).read_text(encoding="utf-8")
                head, _, _ = page.partition("</head>")
                self.assertIn(build.ANALYTICS_LOADER_ATTR, head)
                self.assertIn("G-P7Y5Z19Q46", head)
                self.assertIn("sn_internal", head)
                self.assertIn("static.cloudflareinsights.com/beacon.min.js", head)
                self.assertIn('content="index,follow"', head)
                self.assertNotIn("noindex", page)
                self.assertIn(f'<link rel="canonical" href="{canonical}" />', head)
                self.assertIn(
                    '<a class="site-footer-link" href="https://sarawak.news/">',
                    page,
                )
                self.assertIn('src="icons/nav-mark-transparent.svg"', page)
                self.assertIn('src="icons/nav-mark-transparent-dark.svg"', page)
                copy = build.load_site()
                self.assertIn(f'class="brand-text">{copy["title"]}</span>', page)
                self.assertIn(
                    '<span class="site-beta" aria-label="Beta">BETA</span>',
                    page,
                )
                self.assertIn(
                    '<a class="site-footer-link" href="https://bantuan.sarawak.news/">'
                    f"Bantuan</a>{build.BETA_BADGE_HTML}",
                    page,
                )
                self.assertEqual(page.count(build.BETA_BADGE_HTML), 2)
                self.assertNotIn("nav-mark-on-black", page)

            not_found = (out / "404.html").read_text(encoding="utf-8")
            nf_head, _, _ = not_found.partition("</head>")
            copy = build.load_site()
            self.assertTrue((out / "404.html").exists())
            self.assertIn("<h1>Page not found</h1>", not_found)
            self.assertIn(f"<title>Page not found · {copy['title']}</title>", not_found)
            self.assertNotIn("About · Events Sarawak", not_found)
            self.assertNotIn("<h1>About ", not_found)
            self.assertIn('content="noindex"', nf_head)
            self.assertNotIn("index,follow", nf_head)
            self.assertIn(
                '<link rel="canonical" href="https://events.sarawak.news/404.html" />',
                nf_head,
            )
            self.assertIn(build.ANALYTICS_LOADER_ATTR, nf_head)
            self.assertIn("G-P7Y5Z19Q46", nf_head)
            self.assertIn("sn_internal", nf_head)
            self.assertIn("static.cloudflareinsights.com/beacon.min.js", nf_head)
            self.assertIn('href="/style.css"', nf_head)
            self.assertIn('href="/events.css"', nf_head)
            self.assertIn('src="/app.js"', nf_head)
            self.assertIn('src="/events.js"', nf_head)
            self.assertIn('href="/fonts/Geist-Variable.woff2"', nf_head)
            self.assertIn('src="/icons/nav-mark-transparent.svg"', not_found)
            self.assertIn('src="/icons/nav-mark-transparent-dark.svg"', not_found)
            self.assertIn('href="/"', not_found)
            self.assertIn('href="/past.html"', not_found)
            self.assertIn('href="/about.html"', not_found)
            self.assertIn("Back to home", not_found)
            self.assertIn(
                "The page you&#x27;re looking for doesn&#x27;t exist or has moved.",
                not_found,
            )
            self.assertNotIn('aria-current="page"', not_found)
            self.assertIn(
                '<a class="site-footer-link" href="https://sarawak.news/">',
                not_found,
            )
            self.assertIn(f'class="brand-text">{copy["title"]}</span>', not_found)
            self.assertIn(
                '<span class="site-beta" aria-label="Beta">BETA</span>',
                not_found,
            )
            self.assertIn(
                '<a class="site-footer-link" href="https://bantuan.sarawak.news/">'
                f"Bantuan</a>{build.BETA_BADGE_HTML}",
                not_found,
            )
            self.assertEqual(not_found.count(build.BETA_BADGE_HTML), 2)
            css = (out / "events.css").read_text(encoding="utf-8")
            self.assertIn(".site-footer-fleet-nav .site-beta", css)


if __name__ == "__main__":
    unittest.main()
