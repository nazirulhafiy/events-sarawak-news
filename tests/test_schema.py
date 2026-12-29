import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import events_lib as L  # noqa: E402
import publish  # noqa: E402
import queue as q  # noqa: E402

# September date so optional-URL fixtures stay valid; Oct–Dec published need a link (see Validation).
GOOD = {"id": "test-fest-2026", "name": "Test Fest", "start_date": "2026-09-05", "end_date": "2026-09-07",
        "date_tbc": False, "month": 9, "venue": "Kuching Waterfront", "town": "Kuching", "division": "Kuching",
        "summary": "A test festival on the waterfront.", "event_type": "festival", "official_url": None,
        "info_url": None, "source_url": "https://example.com/a", "source_name": "Example",
        "discovered_at": "2026-10-15T10:00:00+08:00", "status": "published"}


def cand(**kw):
    c = {"name": "Kuching Lantern Walk", "start_date": "2026-12-12", "end_date": None, "month": 12, "venue": "Padang Merdeka",
         "town": "Kuching", "division": "Kuching", "summary": "A lantern walk through the old town.",
         "url": "https://dayakdaily.com/lantern", "source": "DayakDaily", "language_verified": True,
         "discovered_at": "2026-10-15T10:00:00+08:00", "source_checked_at": "2026-10-15T10:05:00+08:00",
         "discovery_source_url": "https://dayakdaily.com/?s=festival"}
    c.update(kw)
    return c


def manifest(*cs):
    return {"schema_version": 1, "run_id": "t1", "generated_at": "2026-10-15T10:00:00+08:00",
            "timezone": "Asia/Kuching", "candidates": list(cs)}


class SeedData(unittest.TestCase):
    def setUp(self):
        self.events = L.load(L.EVENTS)

    def test_all_114_seed_events_valid(self):
        self.assertEqual(len(self.events), 184)
        self.assertEqual(L.validate_collection(self.events), [])
        statuses = {e["status"] for e in self.events}
        self.assertEqual(statuses, {"published", "cancelled"})
        self.assertEqual(sum(1 for e in self.events if e["status"] == "published"), 172)
        self.assertEqual(sum(1 for e in self.events if e["status"] == "cancelled"), 12)

    def test_only_schema_fields(self):
        for e in self.events:
            self.assertLessEqual(set(e), set(L.ALL_FIELDS), e["id"])
            for gone in ("phone", "email", "organiser", "website", "notes", "source"):
                self.assertNotIn(gone, e)

    def test_no_phone_or_email_anywhere_in_data(self):
        for p in (L.EVENTS, L.QUEUE):
            text = p.read_text()
            self.assertIsNone(L.PHONE_RE.search(text), p)
            self.assertIsNone(L.EMAIL_RE.search(text), p)

    def test_date_tbc_events(self):
        tbc = {e["id"] for e in self.events if e["date_tbc"]}
        self.assertEqual(tbc, {"bukit-sadok-expedition-2026", "sea-games-2027-roadshow-and-torch-run-2027"})

    def test_queue_valid(self):
        self.assertEqual(L.validate_collection(L.load(L.QUEUE)), [])

    def test_published_events_are_typed(self):
        counts = {}
        for ev in self.events:
            self.assertIn(ev.get("event_type"), L.EVENT_TYPES, ev["id"])
            counts[ev["event_type"]] = counts.get(ev["event_type"], 0) + 1
        self.assertEqual(sum(counts.values()), len(self.events))
        self.assertEqual(set(counts), set(L.EVENT_TYPES))

    def test_published_info_urls(self):
        linked = {e["id"]: e["info_url"] for e in self.events if e.get("info_url")}
        self.assertEqual(linked, {
            "festival-gendang-melayu-sarawak-2026":
                "https://dayakdaily.com/road-closures-in-kuching-for-sarawak-regatta-waterfront-festival-from-oct-13-to-nov-4/",
            "festival-kraf-borneo-sarawak-sarawak-borneo-craft-festival-2026":
                "https://dayakdaily.com/sarawak-borneo-craft-festival-targets-rm3-mln-in-sales-125000-visitors-oct-23-nov-1/",
            "kuching-international-cat-festival-2026":
                "https://suarasarawak.my/festival-kucing-antarabangsa-bakal-berlangsung-oktober-ini/",
            "kejohanan-muaythai-piala-premier-sarawak-edisi-ke-10-2026":
                "https://suarasarawak.my/muaythai-piala-premier-sarawak-2026-pertembungan-300-peserta-di-bintulu/",
            "karnival-siburan-2026":
                "https://suarasarawak.my/karnival-siburan-platform-ketengah-produk-budaya-tempatan/",
            "karnival-balau-dalat-2026":
                "https://utusansarawak.com.my/industri-balau-terus-diperkasa-jadi-bank-ekonomi-masyarakat-dalat/",
            "krian-fest-nature-challenge-edisi-ke-4-2026":
                "https://utusansarawak.com.my/pesta-saratok-2026-dan-krian-fest-nature-challenge-kembali-meriahkan-kriansaratok/",
            "kuching-marathon-2026":
                "https://dayakdaily.com/kuching-marathon-2026-on-sept-27-cancelled-as-haze-raises-health-concerns/",
            "serian-international-cross-country-half-marathon-run-2026":
                "https://malaysiarunner.com/event/68/Serian%20Eco%20Run%205.0%202026%20%28Early%20Bird%29",
            "sarawak-esports-expo-2026":
                "https://dayakdaily.com/rm50000-prize-pool-awaits-800-competitors-at-sarawak-esports-expo-2026-on-nov-13-15/",
            "sri-maha-mariamman-temple-maha-kumbhabhishegam-2026":
                "https://dayakdaily.com/sri-maha-mariamman-temple-in-kuching-to-hold-consecration-ceremony-oct-27-30/",
            "youth-day-limbang-motor-day-2026":
                "https://limbang.sarawak.gov.my/web/subpage/news_view/941",
            "borneo-indigenous-festival-2026":
                "https://dayakdaily.com/from-longhouses-to-the-city-borneo-indigenous-festival-2026-to-showcase-swaks-diverse-cultural-heritage/",
            "manggung-di-muara-2026":
                "https://suarasarawak.my/manggung-di-muara-bawa-dimensi-baharu/",
            "mount-singai-eco-run-3-0-2026":
                "https://www.tvsarawak.my/2026/10/30/top-events-happening-across-sarawak-in-november-2026/",
            "sempurna-waktu-ir-radzi-live-in-concert-2026":
                "https://www.sarawaktribune.com/ir-radzi-to-stage-sempurna-waktu-concert-on-nov-21/",
            "rsawit-international-marathon-2026":
                "https://ukas.sarawak.gov.my/web/subpage/news_view/44532",
            "linge-belawan-an-immersive-exhibition-2026":
                "https://www.theborneopost.com/2026/10/17/kayan-oral-epic-belawan-to-come-alive-in-immersive-kuching-exhibition/",
            "batu-lintang-international-islamic-arts-festival-bliiaf-2026":
                "https://www.sarawaktribune.com/bliiaf-2026-set-for-nov-20-23/",
            "swinburne-sarawak-good-design-week-2026":
                "https://www.sarawaktribune.com/swinburne-sarawak-hosts-international-good-design-week-2026/",
            "hari-profesion-teknikal-negara-hptn-2026":
                "https://www.theborneopost.com/2026/10/27/hptn-2026-heads-to-sarawak-in-december/",
            "hyper-freedom-festival-2026":
                "https://dayakdaily.com/we-want-to-see-more-sarawakians-deputy-minister-calls-for-stronger-local-representation-in-creative-industry/",
            "illuminare-christmas-charity-concert-2026":
                "https://www.sarawaktribune.com/christmas-charity-concert-set-for-nov-29/",
            "st-peters-church-christmas-village-2026":
                "https://dayakdaily.com/st-peters-church-celebrates-christmas-with-inaugural-christmas-village-community-dinners/",
            "authentic-sarawak-heritage-food-festival-2026":
                "https://www.theborneopost.com/2026/11/23/inaugural-heritage-food-fest-out-to-highlight-sarawaks-diverse-halal-offerings/",
            "kenyalang-chinese-new-year-festive-sale-2027":
                "https://dayakdaily.com/kenyalang-cny-festival-sale-2027-to-host-310-stalls-applications-open-from-nov-16-27/",
            "doulos-hope-floating-bookfair-2026":
                "https://dayakdaily.com/floating-bookfair-doulos-hope-returns-to-kuching-from-dec-19-to-jan-3-with-over-2000-book-titles/",
            "sibu-christmas-parade-2026":
                "https://www.sarawaktribune.com/sibu-christmas-parade-rescheduled-to-dec-19/",
            "mbks-ramadan-bazaar-2027":
                "https://dayakdaily.com/mbks-ramadan-bazaar-2027-applications-for-160-stalls-to-open-on-dec-7/",
            "la-promenade-christmas-street-2026":
                "https://www.sarawaktribune.com/la-promenade-lights-up-16-75km-christmas-display/",
            "sibu-christmas-celebration-2026":
                "https://www.theborneopost.com/2026/11/26/giant-christmas-tree-nightly-snowfall-to-headline-sibu-festivities/",
            "an-enchanted-christmas-2026":
                "https://www.sarawaktribune.com/the-band-lab-stages-christmas-musical-to-raise-fund-for-young-musicians/",
            "padungan-cny-reunion-street-festival-2027":
                "https://dayakdaily.com/padungan-cny-reunion-street-festival-returns-jan-22-31-targets-bigger-night-time-crowd/",
            "sea-games-2027-roadshow-and-torch-run-2027":
                "https://utusansarawak.com.my/larian-obor-sukan-sea-2027-jelajah-13-lokasi-bermula-mac/",
            "jessc-my-style-world-tour-kuching-2027":
                "https://jessc.au/news/jessc-returns-home-to-kuching-with-two-nights-of-my-style/",
            "kota-sentosa-christmas-parade-4-0-2026":
                "https://dayakdaily.com/2000-participants-from-13-churches-to-gather-for-kota-sentosa-christmas-parade-on-dec-19/",
            "miri-marathon-2027":
                "https://www.sarawaktribune.com/miri-marathon-renews-timing-partnership/",
            "the-singing-christmas-tree-2026":
                "https://www.tvsarawak.my/2026/12/09/top-events-happening-across-sarawak-in-december-2026",
            "sarawak-open-chess-championship-classical-2026":
                "https://caturmalaysia.com/events/evdetail.php?eventid=1643",
            "pink-dumbbell-run-2027":
                "https://www.sarawaktribune.com/wee-rallies-support-for-charity-run/",
            "sarawak-countdown-2027-2026":
                "https://dayakdaily.com/hael-husaini-andmesh-adira-to-headline-kuchings-new-year-2027-countdown/",
            "new-year-countdown-2027-2026":
                "https://dayakdaily.com/ziana-zain-mawat-adira-to-light-up-miris-five-day-new-year-countdown/",
            "smc-new-year-countdown-2027-2026":
                "https://dayakdaily.com/2000-star-shaped-lights-musical-fireworks-to-illuminate-sibu-on-new-years-eve",
            "pesta-ambal-asajaya-2027":
                "https://www.tvsarawak.my/2026/12/17/pelbagai-aktiviti-menarik-sempena-pesta-ambal-asajaya-2027/",
            "hsl-samarathon-2027":
                "https://www.sarawaktribune.com/hsl-samarathon-introduces-30-6km-route-across-the-new-sejingkat-bridge/",
            "luna-lights-wonderland-miri-2026":
                "https://www.tvsarawak.my/2026/12/22/luna-lights-wonderland-terangi-miri-dengan-1-5-juta-mentol-led/",
            "rainforest-world-music-festival-2027":
                "https://www.borneotalk.com/post/rwmf-2026-draws-to-a-close-begins-countdown-to-30th-edition",
        })
        by_id = {e["id"]: e for e in self.events}
        self.assertIsNone(by_id["kuching-international-cat-festival-2026"]["official_url"])
        self.assertIsNone(by_id["kejohanan-muaythai-piala-premier-sarawak-edisi-ke-10-2026"]["official_url"])
        self.assertIsNone(by_id["karnival-siburan-2026"]["official_url"])
        self.assertIsNone(by_id["karnival-balau-dalat-2026"]["official_url"])
        self.assertEqual(
            by_id["santubong-international-trail-run-2026"]["official_url"],
            "https://www.santubongtrail.com/",
        )
        self.assertIsNone(by_id["santubong-international-trail-run-2026"].get("info_url"))
        kept = {
            "pata-travel-mart-ptm-2026": "https://www.pata.org/pata-travel-mart-2026",
            "wak-festival-2026-wak-kuching-2026": "https://wakfestival.com/",
            "padawan-raft-safari-2026": "https://borneoraftsafari.com/events/padawan-raft-safari-2026",
            "sarawak-international-dragon-boat-regatta-2026": "https://regatta.sarawaktourism.com/",
            "kuching-waterfront-festival-2026": "https://regatta.sarawaktourism.com/",
            "sarawak-regatta-2026": "https://regatta.sarawaktourism.com/",
            "borneo-jazz-festival-2026": "https://jazzborneo.com/",
            "santubong-international-trail-run-2026": "https://www.santubongtrail.com/",
            "mercedes-benz-br-jaya-run-miri-2026":
                "https://www.jomrun.com/event/Mercedes-Benz-BR-Jaya-Run-2026-Miri",
            "mercedes-benz-br-jaya-run-kuching-2026":
                "https://www.jomrun.com/event/Mercedes-Benz-BR-Jaya-Run-2026-Kuching",
            "12th-canada-hill-trail-challenge-2026":
                "https://www.jomrun.com/event/12THCHTC2026",
            "new-year-resolution-charity-run-2027":
                "https://www.jomrun.com/event/New-Year-Resolution-Charity-Run-2027",
            "og-night-rush-2027": "https://www.jomrun.com/event/OG-NIGHT-RUSH-2027",
            "kuching-half-marathon-2027":
                "https://www.jomrun.com/event/Kuching-Half-Marathon-2027-Powered-By-Ultron",
            "iem-engineers-run-sarawak-2027":
                "https://www.jomrun.com/event/IEM-Engineer's-Run-Sarawak-2026",
            "nasi-lemak-new-year-run-2027":
                "https://www.jomrun.com/event/Nasi-Lemak-New-Year-Run-2027",
        }
        for eid, url in kept.items():
            self.assertEqual(by_id[eid]["official_url"], url)
            self.assertIsNone(by_id[eid].get("info_url"))
        self.assertEqual(
            by_id["hari-profesion-teknikal-negara-hptn-2026"]["official_url"],
            "https://hptn.jkr.gov.my/",
        )
        self.assertEqual(
            by_id["hyper-freedom-festival-2026"]["official_url"],
            "https://www.hyperfreedomfest.com/",
        )
        self.assertEqual(
            by_id["illuminare-christmas-charity-concert-2026"]["official_url"],
            "https://www.cloudjoi.com/shows/7656-christmas-charity-concert/",
        )
        self.assertIsNone(by_id["st-peters-church-christmas-village-2026"]["official_url"])
        self.assertIsNone(by_id["authentic-sarawak-heritage-food-festival-2026"]["official_url"])
        self.assertIsNone(by_id["kenyalang-chinese-new-year-festive-sale-2027"]["official_url"])
        self.assertIsNone(by_id["la-promenade-christmas-street-2026"]["official_url"])
        self.assertIsNone(by_id["padungan-cny-reunion-street-festival-2027"]["official_url"])
        self.assertIsNone(by_id["sea-games-2027-roadshow-and-torch-run-2027"]["official_url"])
        self.assertIsNone(by_id["doulos-hope-floating-bookfair-2026"]["official_url"])
        self.assertIsNone(by_id["sibu-christmas-parade-2026"]["official_url"])
        self.assertIsNone(by_id["mbks-ramadan-bazaar-2027"]["official_url"])
        self.assertEqual(
            by_id["sibu-christmas-celebration-2026"]["official_url"],
            "https://www.malaysia.travel/events/sibu-christmas-celebration-2026",
        )
        self.assertEqual(
            by_id["an-enchanted-christmas-2026"]["official_url"],
            "https://www.ticket2u.com.my/event/50852/an-enchanted-christmas-a-fundraising-musical",
        )
        self.assertEqual(
            by_id["jessc-my-style-world-tour-kuching-2027"]["official_url"],
            "https://www.ticket2u.com.my/event/52742",
        )
        for eid in (
            "lantern-festival-mukah-division-2026",
            "limbang-open-international-tug-of-war-2026",
            "countdown-2027-2026",
            "pesta-baeuh-kedayan-se-borneo-peringkat-daerah-lawas-m-t-k-l-2026",
            "serian-international-remote-control-carnival-2026",
            "sarikei-unity-run-8-0-2026",
            "baram-basin-indigenous-cultural-festival-bbic-festival-2026",
            "karnival-balau-and-agrofest-dalat-2026",
            "pesta-tabih-long-bemang-2026",
            "pesta-kebudayaan-apau-koyan-2026",
        ):
            self.assertEqual(by_id[eid]["status"], "cancelled")
            self.assertIsNone(by_id[eid].get("info_url"))
            self.assertIsNone(by_id[eid]["official_url"])
        self.assertNotIn("krian-nature-marathon-1st-edition-2026", by_id)

    def test_published_oct_dec_have_source_links(self):
        for e in self.events:
            if e["status"] != "published":
                continue
            start = e.get("start_date") or ""
            if not (start.startswith("2026-10") or start.startswith("2026-11")
                    or start.startswith("2026-12")):
                continue
            self.assertTrue(
                e.get("official_url") or e.get("info_url"),
                e["id"],
            )
            for k in ("official_url", "info_url", "source_url"):
                url = e.get(k) or ""
                self.assertNotIn("intourcams.my", url.lower(), f"{e['id']} {k}")


class Validation(unittest.TestCase):
    def bad(self, **kw):
        ev = dict(GOOD, **kw)
        return L.validate_event(ev)

    def test_good(self):
        self.assertEqual(L.validate_event(GOOD), [])

    def test_rejects(self):
        self.assertTrue(self.bad(summary="Call " + "012-" + "345 6789 now."))
        self.assertTrue(self.bad(summary="Email a" + "@" + "example.com."))
        self.assertTrue(self.bad(summary="One. Two. Three."))
        self.assertTrue(self.bad(summary="x" * 300))
        self.assertTrue(self.bad(division="Atlantis"))
        self.assertTrue(self.bad(event_type="gala"))
        self.assertTrue(self.bad(event_type="race"))
        self.assertTrue(self.bad(event_type="regatta"))
        self.assertTrue(self.bad(event_type=""))
        self.assertTrue(self.bad(status="live"))
        self.assertTrue(self.bad(end_date="2026-09-01"))
        self.assertTrue(self.bad(start_date=None))
        self.assertTrue(self.bad(month=10))
        self.assertTrue(self.bad(official_url="http://insecure.example"))
        self.assertTrue(self.bad(info_url="http://insecure.example"))
        self.assertTrue(self.bad(id="Not A Slug"))
        self.assertTrue(self.bad(phone="012"))
        ev = dict(GOOD); del ev["source_url"]
        self.assertTrue(L.validate_event(ev))

    def test_tbc_allows_no_date(self):
        self.assertEqual(self.bad(start_date=None, end_date=None, date_tbc=True), [])

    def test_tbc_requires_trailing_year_in_id(self):
        errs = self.bad(id="mystery-fest", start_date=None, end_date=None, date_tbc=True)
        self.assertTrue(any("trailing year" in e for e in errs), errs)

    def test_event_type_allows_null_and_known_values(self):
        self.assertEqual(self.bad(event_type=None), [])
        for kind in L.EVENT_TYPES:
            self.assertEqual(self.bad(event_type=kind), [], kind)

    def test_slug(self):
        self.assertEqual(L.make_id("Pesta Ba'euh Kedayan", 2026), "pesta-baeuh-kedayan-2026")
        self.assertEqual(L.make_id("WAK Festival 2026", 2026), "wak-festival-2026")

    def test_info_url_optional(self):
        self.assertEqual(self.bad(info_url=None), [])
        ev = dict(GOOD)
        ev.pop("info_url", None)
        self.assertEqual(L.validate_event(ev), [])
        self.assertEqual(self.bad(info_url="https://example.com/story"), [])

    def test_published_oct_dec_requires_source_link(self):
        missing = self.bad(start_date="2026-11-05", end_date="2026-11-07", month=11,
                           official_url=None, info_url=None)
        self.assertTrue(any("official_url or info_url" in e for e in missing))
        self.assertEqual(
            self.bad(start_date="2026-11-05", end_date=None, month=11,
                     official_url="https://organiser.example/event", info_url=None),
            [],
        )
        self.assertEqual(
            self.bad(start_date="2026-12-01", end_date=None, month=12,
                     official_url=None, info_url="https://news.example/story"),
            [],
        )
        # Pending / cancelled may lack links; outside the window too.
        self.assertEqual(
            self.bad(start_date="2026-11-05", end_date=None, month=11, status="pending",
                     official_url=None, info_url=None),
            [],
        )
        self.assertEqual(
            self.bad(start_date="2026-11-05", end_date=None, month=11, status="cancelled",
                     official_url=None, info_url=None),
            [],
        )
        self.assertEqual(
            self.bad(start_date="2026-09-05", end_date=None, month=9,
                     official_url=None, info_url=None),
            [],
        )

    def test_rejects_intourcams_urls(self):
        for field in ("official_url", "info_url", "source_url"):
            errs = self.bad(**{field: "https://www.intourcams.my/events/foo"})
            self.assertTrue(any("intourcams.my" in e for e in errs), field)
        self.assertEqual(
            self.bad(official_url="https://organiser.example/ok",
                     info_url="https://news.example/ok",
                     source_url="https://example.com/ok"),
            [],
        )


class Dedupe(unittest.TestCase):
    def test_find_duplicate_matches_url_fields(self):
        base = dict(GOOD, id="a-2026", name="Alpha Fest",
                    official_url="https://a.example/off",
                    info_url="https://a.example/info",
                    source_url="https://a.example/src")
        pool = [base]
        self.assertIs(
            L.find_duplicate(dict(GOOD, id="b-2026", name="Other",
                                  official_url="https://a.example/off"), pool),
            base,
        )
        self.assertIs(
            L.find_duplicate(dict(GOOD, id="c-2026", name="Other",
                                  info_url="https://a.example/info"), pool),
            base,
        )
        self.assertIs(
            L.find_duplicate(dict(GOOD, id="d-2026", name="Other",
                                  source_url="https://a.example/src"), pool),
            base,
        )
        self.assertIsNone(
            L.find_duplicate(dict(GOOD, id="e-2026", name="Other",
                                  official_url="https://other.example/x",
                                  info_url="https://other.example/y",
                                  source_url="https://other.example/z"), pool)
        )


class Rendering(unittest.TestCase):
    def setUp(self):
        self.html = build.render_index(build.load_events())
        self.about = build.render_about(build.load_events())

    def test_no_contacts_or_internal_fields_rendered(self):
        footer_contact = (
            '<a class="site-footer-link" href="mailto:contact@sarawak.news">Contact</a>'
        )
        for page in (self.html, self.about):
            self.assertNotIn("Organiser", page)
            # Site-footer Explore Contact is allowed; event cards must not
            # show organiser contact lines.
            self.assertIn(footer_contact, page)
            self.assertEqual(page.count(">Contact<"), 1)
            self.assertNotIn("contact: to be confirmed", page.lower())
            self.assertIsNone(L.PHONE_RE.search(re.sub(r"<script.*?</script>", "", page, flags=re.S)))
            self.assertNotIn("mtcp.sarawak.gov.my", page)
            self.assertNotIn("discovered_at", page)
            self.assertNotIn("2026-10-15T00:00", page)

    def test_no_source_attribution_copy(self):
        for page in (self.html, self.about):
            low = page.lower()
            self.assertNotIn("calendar of tourism events", low)
            self.assertNotIn("source:", low)
            self.assertNotIn("sarawak tourism calendar", low)

    def test_unpublished_not_rendered(self):
        evs = [dict(GOOD), dict(GOOD, id="hidden-2026", name="Hidden Thing", status="pending")]
        self.assertEqual([e["id"] for e in L.public(evs)], ["test-fest-2026"])
        self.assertNotIn("source_url", L.public(evs)[0])

    def test_official_url_link(self):
        card = build.render_card(dict(GOOD, official_url="https://testfest.example"))
        self.assertIn('class="event-link" href="https://testfest.example"', card)
        self.assertIn(f">{GOOD["name"]}</a>", card)
        self.assertNotIn("Official site", card)
        self.assertNotIn("More information", card)
        self.assertNotIn("event-links", card)

    def test_info_url_link(self):
        card = build.render_card(dict(GOOD, info_url="https://example.com/story"))
        self.assertIn('class="event-link" href="https://example.com/story"', card)
        self.assertNotIn("More information", card)
        self.assertNotIn("Official site", card)
        self.assertNotIn("Suara", card)
        self.assertNotIn("Borneo Post", card)
        both = build.render_card(dict(
            GOOD,
            official_url="https://organiser.example/event",
            info_url="https://example.com/story",
        ))
        self.assertIn('href="https://organiser.example/event"', both)
        self.assertNotIn("example.com/story", both)
        self.assertNotIn("Official site", both)
        self.assertNotIn("More information", both)
        plain = build.render_card(GOOD)
        self.assertNotIn("event-link", plain)


class Pipeline(unittest.TestCase):
    def test_enqueue_new_pending(self):
        queue, rep = q.enqueue(manifest(cand()), L.load(L.EVENTS), [])
        self.assertEqual(rep["pending"], ["kuching-lantern-walk-2026"])
        self.assertEqual(queue[0]["status"], "pending")
        self.assertEqual(queue[0]["source_url"], "https://dayakdaily.com/lantern")
        self.assertIsNone(queue[0].get("info_url"))
        self.assertEqual(L.validate_event(queue[0]), [])

    def test_enqueue_carries_info_url(self):
        c = cand(info_url="https://dayakdaily.com/lantern", official_url=None)
        queue, rep = q.enqueue(manifest(c), [], [])
        self.assertEqual(rep["pending"], ["kuching-lantern-walk-2026"])
        self.assertEqual(queue[0]["info_url"], "https://dayakdaily.com/lantern")
        self.assertEqual(queue[0]["source_url"], "https://dayakdaily.com/lantern")
        self.assertIsNone(queue[0]["official_url"])
        # Publishing Oct–Dec without inventing URLs: info_url alone is enough.
        publish.set_status(queue, ["kuching-lantern-walk-2026"], "approved")
        events, _, ids = publish.publish([], queue)
        self.assertEqual(ids, ["kuching-lantern-walk-2026"])
        pub = next(e for e in events if e["id"] == ids[0])
        self.assertEqual(pub["info_url"], "https://dayakdaily.com/lantern")
        self.assertEqual(L.validate_event(pub), [])

    def test_enqueue_dedupes_on_info_url(self):
        first = cand(name="Lantern One", info_url="https://news.example/same")
        queue, _ = q.enqueue(manifest(first), [], [])
        second = cand(name="Lantern Two", url="https://other.example/page",
                      info_url="https://news.example/same")
        queue, rep = q.enqueue(manifest(second), [], queue)
        self.assertEqual(len(queue), 1)
        self.assertEqual(len(rep["duplicate"]), 1)

    def test_enqueue_dedupes_seed(self):
        c = cand(name="Sarawak Regatta", start_date="2026-10-31", end_date="2026-11-01", month=10)
        _, rep = q.enqueue(manifest(c), L.load(L.EVENTS), [])
        self.assertEqual(rep["duplicate"], [{"id": "sarawak-regatta-2026", "of": "sarawak-regatta-2026"}])
        c2 = cand(name="Kuching Marathon", start_date="2026-09-27", month=9, url="https://x.example/km")
        _, rep = q.enqueue(manifest(c2), L.load(L.EVENTS), [])
        self.assertEqual(len(rep["duplicate"]), 1)

    def test_enqueue_dedupes_within_queue(self):
        queue, _ = q.enqueue(manifest(cand()), [], [])
        queue, rep = q.enqueue(manifest(cand(url="https://other.example/x")), [], queue)
        self.assertEqual(len(queue), 1)
        self.assertEqual(len(rep["duplicate"]), 1)

    def test_enqueue_rejects_bad_manifest_and_candidates(self):
        with self.assertRaises(ValueError):
            q.enqueue({"candidates": []}, [], [])
        _, rep = q.enqueue(manifest(cand(summary="Call " + "019-" + "000 0000.")), [], [])
        self.assertEqual(len(rep["invalid"]), 1)

    def test_publish_moves_only_approved(self):
        queue, _ = q.enqueue(manifest(
            cand(info_url="https://dayakdaily.com/lantern"),
            cand(name="Miri Kite Day", url="https://y.example/k", town="Miri", division="Miri",
                 info_url="https://y.example/k"),
        ), [], [])
        publish.set_status(queue, ["kuching-lantern-walk-2026"], "approved")
        events, rest, ids = publish.publish(copy.deepcopy(L.load(L.EVENTS)), queue)
        self.assertEqual(ids, ["kuching-lantern-walk-2026"])
        self.assertEqual(len(events), 185)
        self.assertEqual([r["id"] for r in rest], ["miri-kite-day-2026"])
        self.assertEqual(next(e for e in events if e["id"] == ids[0])["status"], "published")
        self.assertEqual(next(e for e in events if e["id"] == ids[0])["info_url"],
                         "https://dayakdaily.com/lantern")

    def test_candidate_schema_file_matches_queue_requirements(self):
        schema = json.loads((ROOT / "automation" / "candidate.schema.json").read_text())
        req = schema["$defs"]["candidate"]["required"]
        self.assertEqual(sorted(req), sorted(q.MANIFEST_REQUIRED))
        self.assertEqual(sorted(schema["$defs"]["candidate"]["properties"]["division"]["enum"]), sorted(L.DIVISIONS))

    def test_sources_are_https(self):
        for s in json.loads((ROOT / "data" / "sources.json").read_text()):
            self.assertTrue(s["url"].startswith("https://"), s)
