"""Build the static events.sarawak.news site into dist/.

Reads data/events.json, renders dist/index.html (upcoming months from the
current Asia/Kuching month), dist/past.html (ended events), dist/about.html,
and a branded dist/404.html (absolute asset/nav paths for GitHub Pages nested
URLs), and copies site/ assets. No dependencies beyond the standard library.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import event_dates  # noqa: E402
import events_lib  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kit.python.analytics_loader import (  # noqa: E402
    ANALYTICS_LOADER_ATTR,
    render_analytics_loader as kit_render_analytics_loader,
)
from kit.python.analytics_registry import AnalyticsRegistry, load_analytics  # noqa: E402
from kit.python.shell import (  # noqa: E402
    NavItem,
    fleet_cross_link_items,
    render_back_to_top,
    render_footer as kit_render_footer,
    render_header as kit_render_header,
)

DATA = ROOT / "data" / "events.json"
SITE_CONFIG = ROOT / "data" / "site.json"
ANALYTICS_CONFIG = ROOT / "data" / "analytics.json"
SITE = ROOT / "site"
DIST = ROOT / "dist"
MYT = event_dates.MYT
SITE_ORIGIN = "https://events.sarawak.news"
GA_ID = re.compile(r"G-[A-Z0-9]+\Z")
M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FULL = ["January", "February", "March", "April", "May", "June", "July",
        "August", "September", "October", "November", "December"]
NOTE = "Dates subject to change, check with organisers."
BETA_BADGE_HTML = (
    '<span class="site-beta" aria-label="Beta">BETA</span>'
)
# Hub fleet links that get a restrained BETA chip (not Sarawak / AI).
FOOTER_HUB_BETA_HREFS = (
    "https://events.sarawak.news/",
    "https://bantuan.sarawak.news/",
)
FOOTER_NOTE = "An independent listing of events across Sarawak."
# Site title, tagline, description, and About lead live only in data/site.json.
SITE_COPY_FIELDS = ("title", "tagline", "description", "about_lead")
FOOTER_CATEGORIES_INNER = """<h2 class="site-footer-categories-title">Categories</h2>
        <ul>
          <li><a class="site-footer-link" href="/?event_type=festival">Festival</a></li>
          <li><a class="site-footer-link" href="/?event_type=sports">Sports</a></li>
          <li><a class="site-footer-link" href="/?event_type=cultural">Cultural</a></li>
          <li><a class="site-footer-link" href="/?event_type=concert">Concert</a></li>
        </ul>"""
FOOTER_CREDIT = (
    'Built by <a class="site-footer-link site-footer-credit-link" href="https://hafiy.my" '
    'target="_blank" rel="noopener noreferrer">hafiy.my</a>, an independent publication. '
    "Not affiliated with the Sarawak Government."
)
FLEET_SITE_ID = "events"
e = html.escape


def inject_footer_hub_beta(footer_html: str) -> str:
    """Append BETA after Events/Bantuan Hub fleet anchors (kit markup unchanged).

    On this site the Events self-link is omitted from the fleet, so only Bantuan
    receives a chip; Sarawak and AI stay untagged.
    """
    out = footer_html
    for href in FOOTER_HUB_BETA_HREFS:
        pattern = (
            rf'(<a class="site-footer-link" href="{re.escape(href)}"[^>]*>'
            rf"[^<]*</a>)"
        )
        out, _n = re.subn(pattern, rf"\1{BETA_BADGE_HTML}", out, count=1)
    return out


def render_fleet_network_section(fleet_site: str = FLEET_SITE_ID) -> str:
    """Crawlable main-content links to other fleet sites (excludes self)."""
    items = []
    for link in fleet_cross_link_items(fleet_site):
        href = link.href if link.href.endswith("/") else f"{link.href}/"
        items.append(
            f'      <li><a href="{e(href)}">{e(link.label)}</a></li>'
        )
    return f"""    <section class="about-section" aria-labelledby="about-network">
      <h2 id="about-network">Related sites</h2>
      <p>Also on this network:</p>
      <ul>
{chr(10).join(items)}
      </ul>
    </section>"""


def sitemap_lastmod(events: list[dict] | None = None, now: dt.datetime | None = None) -> str:
    """Newest published ``discovered_at`` from data (internal field), else build day.

    ``load_events()`` strips internal fields, so this reads ``data/events.json``
    directly for lastmod. The optional ``events`` arg is ignored for dates.
    """
    del events  # public rows have no discovered_at; use raw file
    dates: list[str] = []
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    for event in raw:
        if event.get("status") != "published":
            continue
        discovered = event.get("discovered_at")
        if isinstance(discovered, str) and len(discovered) >= 10:
            dates.append(discovered[:10])
    if dates:
        return max(dates)
    now = resolve_now(now)
    return now.astimezone(MYT).date().isoformat()


def analytics_registry() -> AnalyticsRegistry:
    return load_analytics(ANALYTICS_CONFIG)


def render_analytics_loader(registry: AnalyticsRegistry | None = None) -> str:
    """Emit the shared kit analytics loader from ``data/analytics.json``."""
    return kit_render_analytics_loader(registry if registry is not None else analytics_registry())


def load_site(path: Path | None = None) -> dict[str, str]:
    """Load title/tagline/description/about_lead from data/site.json."""
    cfg = path or SITE_CONFIG
    if not cfg.is_file():
        raise SystemExit(f"missing site copy file: {cfg.relative_to(ROOT)}")
    payload = json.loads(cfg.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise SystemExit("data/site.json must be an object")
    site: dict[str, str] = {}
    for field in SITE_COPY_FIELDS:
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            raise SystemExit(f"data/site.json is missing {field}")
        site[field] = value.strip()
    return site


def load_ga_measurement_id(path: Path | None = None) -> str:
    """GA4 measurement ID from data/site.json (kept in sync with analytics.json)."""
    raw = json.loads((path or SITE_CONFIG).read_text(encoding="utf-8")).get("ga4_measurement_id", "")
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        raise SystemExit("data/site.json ga4_measurement_id must be a string")
    value = raw.strip()
    if value and not GA_ID.fullmatch(value):
        raise SystemExit("data/site.json ga4_measurement_id must be empty or a GA4 measurement ID")
    return value


def assert_site_ga_matches_registry(registry: AnalyticsRegistry | None = None) -> str:
    """Require data/site.json ga4_measurement_id to match the analytics registry."""
    registry = registry if registry is not None else analytics_registry()
    site_id = load_ga_measurement_id()
    reg_id = registry.primary_ga4_id()
    if site_id != reg_id:
        raise SystemExit(
            "data/site.json ga4_measurement_id must match data/analytics.json "
            f"({site_id!r} != {reg_id!r})"
        )
    return reg_id


def resolve_now(now: dt.datetime | None = None) -> dt.datetime:
    """Build clock. Tests may pass ``now`` or set EVENTS_NOW; visitors cannot."""
    if now is not None:
        return event_dates.kuching_now(now)
    raw = os.environ.get("EVENTS_NOW", "").strip()
    if raw:
        parsed = dt.datetime.fromisoformat(raw)
        return event_dates.kuching_now(parsed)
    return event_dates.kuching_now()


def load_events(path: Path = DATA) -> list[dict]:
    """Published events only, internal fields stripped. Fails on schema errors."""
    events = json.loads(path.read_text(encoding="utf-8"))
    errs = events_lib.validate_collection(events)
    if errs:
        raise SystemExit("Schema errors:\n" + "\n".join(errs))
    public = events_lib.public(events)
    for ev in public:
        if ev.get("date_tbc") or not ev.get("start_date"):
            try:
                event_dates.tbc_year(ev)
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
    return public


def month_counts(events: list[dict]) -> dict[int, int]:
    """Legacy start-month counts (year-blind). Prefer ``window_counts``."""
    counts = {m: 0 for m in range(1, 13)}
    for ev in events:
        counts[int(ev["month"])] += 1
    return counts


def window_counts(events: list[dict], window: list[tuple[int, int]], today: dt.date) -> dict[str, int]:
    counts = {event_dates.ym_key(y, m): 0 for y, m in window}
    for year, month in window:
        counts[event_dates.ym_key(year, month)] = len(
            event_dates.upcoming_in_month(events, year, month, today)
        )
    return counts


def default_month(now: dt.datetime | None = None) -> tuple[int, int]:
    today = event_dates.kuching_today(resolve_now(now))
    return today.year, today.month


def sort_key(ev: dict):
    # Undated events sink to the bottom of their month.
    return event_dates.sort_upcoming(ev)


def meta_date(ev: dict) -> tuple[str, str | None]:
    """Meta-row date text, plus the start date for <time>, or None when TBC.

    One day: ``15 OCT 2026``. Same month: ``2–4 OCT 2026``.
    Across months: ``22 JUL–16 AUG 2026``. ``date_tbc`` stays ``TBC``.
    """
    if ev.get("date_tbc") or not ev.get("start_date"):
        return "TBC", None
    s = dt.date.fromisoformat(ev["start_date"])
    f = dt.date.fromisoformat(ev["end_date"]) if ev.get("end_date") else None
    if not f or f == s:
        text = f"{s.day} {M[s.month - 1].upper()} {s.year}"
    elif f.year != s.year:
        text = (
            f"{s.day} {M[s.month - 1].upper()} {s.year}\u2013"
            f"{f.day} {M[f.month - 1].upper()} {f.year}"
        )
    elif f.month != s.month:
        text = (
            f"{s.day} {M[s.month - 1].upper()}\u2013"
            f"{f.day} {M[f.month - 1].upper()} {f.year}"
        )
    else:
        text = f"{s.day}\u2013{f.day} {M[s.month - 1].upper()} {s.year}"
    return text, s.isoformat()


def place_label(ev: dict) -> str:
    """Town when set, otherwise the division. One place label, never a source."""
    town = (ev.get("town") or "").strip()
    if town:
        return town
    return (ev.get("division") or "").strip()


def where(ev: dict) -> str:
    venue, town = ev.get("venue") or "", ev.get("town") or ""
    if not venue:
        return f"{town} (venue to be confirmed)" if town else "To be confirmed"
    return venue if town in venue else f"{venue}, {town}"


def card_destination(ev: dict) -> str | None:
    """Prefer the organiser page; fall back to a dedicated info article."""
    return ev.get("official_url") or ev.get("info_url") or None


def card_year_month(ev: dict, year: int | None = None, month: int | None = None) -> tuple[int, int]:
    if year is not None and month is not None:
        return year, month
    if ev.get("start_date") and not ev.get("date_tbc"):
        start = dt.date.fromisoformat(ev["start_date"])
        return start.year, start.month
    year_guess = event_dates.trailing_year(str(ev.get("id") or "")) or 0
    return year_guess, int(ev.get("month") or 1)


def card_data_attrs(ev: dict) -> str:
    listed = " ".join(event_dates.ym_key(y, m) for y, m in event_dates.listed_year_months(ev))
    last = event_dates.last_day(ev).isoformat()
    tbc = "true" if ev.get("date_tbc") or not ev.get("start_date") else "false"
    start = ev.get("start_date") or ""
    end = ev.get("end_date") or ev.get("start_date") or last
    tbc_year = ""
    tbc_month = ""
    if tbc == "true":
        tbc_year = str(event_dates.tbc_year(ev)) if event_dates.trailing_year(str(ev.get("id") or "")) else ""
        tbc_month = str(int(ev.get("month") or 0))
    bits = [
        f'data-event-id="{e(ev["id"])}"',
        f'data-last-day="{e(last)}"',
        f'data-start-date="{e(start)}"',
        f'data-end-date="{e(end)}"',
        f'data-date-tbc="{tbc}"',
        f'data-listed="{e(listed)}"',
    ]
    if tbc_year:
        bits.append(f'data-tbc-year="{e(tbc_year)}"')
        bits.append(f'data-tbc-month="{e(tbc_month)}"')
    return " ".join(bits)


def render_card(
    ev: dict,
    *,
    year: int | None = None,
    month: int | None = None,
    primary: tuple[int, int] | None = None,
    hidden: bool = False,
) -> str:
    text, iso = meta_date(ev)
    if iso:
        when = f'<time datetime="{e(iso)}">{e(text)}</time>'
    else:
        when = f'<span class="event-when">{e(text)}</span>'
    place = place_label(ev)
    pill = (
        f'<span class="event-place"><span class="event-place-label">{e(place)}</span></span>'
        if place else ""
    )
    kind = (ev.get("event_type") or "").strip()
    kind_html = f'<span class="event-type">{e(kind)}</span>' if kind else ""
    dest = card_destination(ev)
    if dest:
        name = (
            f'<h3 class="event-name">'
            f'<a class="event-link" href="{e(dest)}" '
            f'target="_blank" rel="noopener noreferrer">{e(ev["name"])}</a></h3>'
        )
        interactive = f' tabindex="0" aria-label="Open event: {e(ev["name"])}"'
    else:
        name = f'<h3 class="event-name">{e(ev["name"])}</h3>'
        interactive = ""
    year, month = card_year_month(ev, year, month)
    primary = primary or (year, month)
    dom_id = event_dates.card_dom_id(ev["id"], year, month, primary)
    hidden_attr = " hidden" if hidden else ""
    return f"""
      <li class="event-card" id="{e(dom_id)}"{interactive}{hidden_attr} {card_data_attrs(ev)}{f' data-event-type="{e(kind)}"' if kind else ""}>
        <p class="event-meta-row">
          {when}
          {pill}
          {kind_html}
        </p>
        {name}
        <p class="event-sum">{e(ev.get('summary') or '')}</p>
        <p class="event-venue"><span class="event-label">Venue</span> {e(where(ev))}</p>
      </li>"""


def render_tabs(counts: dict[str, int], current: tuple[int, int], window: list[tuple[int, int]]) -> str:
    out = []
    for year, month in window:
        key = event_dates.ym_key(year, month)
        on = (year, month) == current
        n = counts[key]
        badge = f' <span class="category-filter-count" aria-hidden="true">{n}</span>' if n else ""
        label = f"{FULL[month - 1]} {year}"
        out.append(
            f'<button type="button" role="tab" id="tab-{key}" aria-controls="panel-{key}" '
            f'class="category-filter-button{" is-active" if on else ""}" aria-selected="{str(on).lower()}" '
            f'tabindex="{0 if on else -1}" data-ym="{key}" data-m="{month}" data-y="{year}" '
            f'aria-label="{label}, {n} event{"" if n == 1 else "s"}">'
            f'{M[month - 1]} {year}{badge}</button>')
    return " ".join(out)


def render_panels(
    events: list[dict],
    current: tuple[int, int],
    window: list[tuple[int, int]],
    today: dt.date,
) -> str:
    out = []
    for year, month in window:
        key = event_dates.ym_key(year, month)
        items = event_dates.upcoming_in_month(events, year, month, today)
        cards = []
        for ev in items:
            primary = event_dates.primary_home_month(ev, window) or (year, month)
            cards.append(render_card(ev, year=year, month=month, primary=primary))
        body = "".join(cards) or (
            f'<li class="event-empty">No events listed for {FULL[month - 1]} {year} yet.</li>'
        )
        hidden = "" if (year, month) == current else " hidden"
        out.append(
            f'<ol class="event-list" role="tabpanel" id="panel-{key}" aria-labelledby="tab-{key}" '
            f'data-panel="{key}" data-m="{month}" data-y="{year}"{hidden}>{body}\n    </ol>'
        )
    return "\n    ".join(out)


def catalog_script(events: list[dict]) -> str:
    rows = []
    for ev in events:
        rows.append({
            "id": ev["id"],
            "last": event_dates.last_day(ev).isoformat(),
            "listed": [event_dates.ym_key(y, m) for y, m in event_dates.listed_year_months(ev)],
            "tbc": bool(ev.get("date_tbc") or not ev.get("start_date")),
        })
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return f'<script type="application/json" id="event-catalog">{payload}</script>'


def render_past_groups(events: list[dict], today: dt.date, *, include_upcoming_hidden: bool) -> str:
    groups_html = []
    visible_ids = set()
    for (year, month), items in event_dates.past_groups(events, today):
        key = event_dates.ym_key(year, month)
        cards = []
        for ev in items:
            visible_ids.add(ev["id"])
            primary = (year, month)
            cards.append(render_card(ev, year=year, month=month, primary=primary))
        groups_html.append(
            f'<section class="past-month" data-past-month="{key}" id="past-{key}">'
            f'<h2 class="event-month-heading">{FULL[month - 1]} {year}</h2>'
            f'<ol class="event-list">{"".join(cards)}\n    </ol></section>'
        )
    hidden_cards = []
    if include_upcoming_hidden:
        for ev in events:
            if ev["id"] in visible_ids:
                continue
            last = event_dates.last_day(ev)
            hidden_cards.append(
                render_card(ev, year=last.year, month=last.month, primary=(last.year, last.month), hidden=True)
            )
    hidden_block = ""
    if hidden_cards:
        hidden_block = (
            '<div class="past-upcoming-store" hidden data-past-store>'
            f'<ol class="event-list">{"".join(hidden_cards)}\n    </ol></div>'
        )
    empty = ""
    if not groups_html:
        empty = '<p class="event-empty">No past events listed yet.</p>'
    return "\n    ".join(groups_html) + empty + hidden_block


def canonical_url(page: str) -> str:
    if page == "home":
        return f"{SITE_ORIGIN}/"
    if page == "past":
        return f"{SITE_ORIGIN}/past.html"
    if page == "about":
        return f"{SITE_ORIGIN}/about.html"
    if page == "404":
        return f"{SITE_ORIGIN}/404.html"
    raise SystemExit(f"unknown page {page}")


def render_head(
    *,
    title: str,
    desc: str,
    canonical: str,
    site_name: str,
    analytics: str,
    robots: str = "index,follow",
    absolute_assets: bool = False,
) -> str:
    root = "/" if absolute_assets else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="description" content="{desc}" />
  <meta name="robots" content="{robots}" />
  <link rel="canonical" href="{canonical}" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{desc}" />
  <meta property="og:site_name" content="{site_name}" />
  <meta property="og:url" content="{canonical}" />
  <meta name="twitter:card" content="summary" />
  <meta name="twitter:title" content="{title}" />
  <meta name="twitter:description" content="{desc}" />
  <title>{title}</title>
  <script>
    document.documentElement.classList.add("js");
    // Fail open if events.js never loads or throws before markReady.
    window.setTimeout(function () {{
      document.documentElement.classList.add("events-ready");
    }}, 1500);
    const qsTheme = new URLSearchParams(location.search).get("theme");
    if (qsTheme) {{ try {{ localStorage.setItem("sarawak-theme", qsTheme); }} catch (e) {{}} }}
    try {{
      const storedTheme = localStorage.getItem("sarawak-theme");
      if (storedTheme === "dark" || (storedTheme !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches)) {{
        document.documentElement.dataset.theme = "dark";
      }}
    }} catch (error) {{}}
  </script>
  <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🗓️</text></svg>" />
  <link rel="preload" href="{root}fonts/Geist-Variable.woff2" as="font" type="font/woff2" crossorigin />
  <link rel="stylesheet" href="{root}style.css" />
  <link rel="stylesheet" href="{root}events.css" />
  <script src="{root}app.js" defer></script>
  <script src="{root}events.js" defer></script>
  {analytics}
</head>
<body>
  <a class="skip-link" href="#content">Skip to content</a>
"""


def nav_hrefs(absolute: bool) -> tuple[str, str, str]:
    home = "/" if absolute else "./"
    past = "/past.html" if absolute else "past.html"
    about = "/about.html" if absolute else "about.html"
    return home, past, about


def shell(page: str, title: str, desc: str, main: str, site: dict[str, str] | None = None) -> str:
    site = load_site() if site is None else site
    registry = analytics_registry()
    assert_site_ga_matches_registry(registry)
    absolute = page == "404"
    # 404 must not mark Home, Past or About as current (GitHub Pages serves it at any miss).
    if page == "home":
        active = "home"
    elif page == "past":
        active = "past"
    elif page == "about":
        active = "about"
    else:
        active = ""
    brand = site["title"]
    home_href, past_href, about_href = nav_hrefs(absolute)
    mark_dir = "/icons" if absolute else "icons"
    nav_items = (
        NavItem("home", home_href, "Home"),
        NavItem("past", past_href, "Past"),
        NavItem("about", about_href, "About"),
    )
    header = kit_render_header(
        brand_title=brand,
        brand_href=home_href,
        active=active,
        nav_items=nav_items,
        mark_dir=mark_dir,
    )
    # Site-local BETA badge beside the kit brand link (not in kit; events-only).
    header = header.replace(
        "</a></span>\n    <nav class=\"site-nav\"",
        f"</a>{BETA_BADGE_HTML}</span>\n    <nav class=\"site-nav\"",
        1,
    )
    footer = inject_footer_hub_beta(
        kit_render_footer(
            brand_title=brand,
            brand_note=FOOTER_NOTE,
            active=active,
            explore_items=nav_items,
            credit_html=FOOTER_CREDIT,
            fleet_site="events",
            layout="column_stacks",
            fleet_section_label="Hub",
            extra_nav_right=FOOTER_CATEGORIES_INNER,
        )
    )
    robots = "noindex" if page == "404" else "index,follow"
    return (
        render_head(
            title=e(title),
            desc=e(desc),
            canonical=e(canonical_url(page)),
            site_name=e(brand),
            analytics=render_analytics_loader(registry),
            robots=robots,
            absolute_assets=absolute,
        )
        + header
        + "\n"
        + main
        + footer
        + "\n"
        + render_back_to_top()
        + "\n</body>\n</html>\n"
    )


def updated_html(now: dt.datetime) -> str:
    d = now.astimezone(MYT)
    return (f'<p class="updated"><span class="updated-label">Last updated</span> '
            f'<time datetime="{d:%Y-%m-%d}">{d:%A, %d %b %Y}</time></p>').replace(d.strftime("%A, %d %b %Y"), d.strftime("%A, %d %b %Y").upper())


def render_index(events: list[dict], now: dt.datetime | None = None) -> str:
    now = resolve_now(now)
    today = event_dates.kuching_today(now)
    site = load_site()
    window = event_dates.upcoming_window(today, events)
    cur = (today.year, today.month)
    counts = window_counts(events, window, today)
    heading = f"{FULL[cur[1] - 1]} {cur[0]}"
    # Live home meta is description without its trailing period, plus ", listed by month."
    meta_desc = f"{site['description'].rstrip('.')}, listed by month."
    main = f"""  <main id="content" data-events-root data-page="home" data-build-date="{today.isoformat()}">
    <header class="brief">
      <h1>{e(site["tagline"])}</h1>
      <p class="brief-deck">{e(site["description"])}</p>
      {updated_html(now)}
      <p class="events-page-link"><a href="past.html">Past events</a></p>
    </header>
    <section class="category-filter month-filter" aria-labelledby="month-filter-title">
      <p class="category-filter-title" id="month-filter-title">Browse by month</p>
      <div class="category-filter-scroll" data-category-scroll>
        <div class="category-filter-options" data-months role="tablist" aria-label="Months">{render_tabs(counts, cur, window)}</div>
      </div>
    </section>
    <h2 class="event-month-heading" data-month-heading>{heading}</h2>
    <div data-panels>
    {render_panels(events, cur, window, today)}
    </div>
    {catalog_script(events)}
  </main>
"""
    return shell("home", "Events Sarawak", meta_desc, main, site)


def render_past(events: list[dict], now: dt.datetime | None = None) -> str:
    now = resolve_now(now)
    today = event_dates.kuching_today(now)
    site = load_site()
    meta_desc = "Past festivals, sports, cultural events and concerts across Sarawak."
    main = f"""  <main id="content" data-events-root data-page="past" data-build-date="{today.isoformat()}">
    <header class="brief">
      <h1>Past events</h1>
      <p class="brief-deck">Events that have already ended, newest month first.</p>
      {updated_html(now)}
      <p class="events-page-link"><a href="./">Upcoming events</a></p>
    </header>
    <div data-past-groups>
    {render_past_groups(events, today, include_upcoming_hidden=True)}
    </div>
    {catalog_script(events)}
  </main>
"""
    return shell("past", "Past events · Events Sarawak", meta_desc, main, site)


def render_about(events: list[dict], now: dt.datetime | None = None) -> str:
    del events, now
    site = load_site()
    about_meta = f"About {site['title']}, an independent listing of events across Sarawak."
    main = f"""  <main id="content">
    <header class="brief">
      <h1>About {e(site["title"])}</h1>
      <p class="brief-deck">{e(site["about_lead"])}</p>
    </header>
    <div class="event-list about-body">
      <p>{e(site["title"])} lists festivals, sports events, regattas, concerts and cultural celebrations happening around Sarawak, one month at a time. Each listing gives the date, the town (or the division when no town is set), the venue and a short factual description.</p>
      <p>When a date has not been fixed, the listing shows it as TBC.</p>
      <p>Ended events move to the <a href="past.html">past events</a> page the day after their last day.</p>
      <p><strong>{NOTE}</strong> Events can be moved, postponed or cancelled at short notice.</p>
      <p>This is an independent site and is not affiliated with the Sarawak Government.</p>
{render_fleet_network_section()}
    </div>
  </main>
"""
    return shell("about", "About · Events Sarawak", about_meta, main, site)


def render_404(events: list[dict] | None = None, now: dt.datetime | None = None) -> str:
    """Branded GitHub Pages 404: absolute CSS/JS/nav paths, noindex, site chrome."""
    del events, now  # Signature mirrors other page renderers; content is static.
    site = load_site()
    title = f"Page not found · {site['title']}"
    meta = "The page you're looking for doesn't exist or has moved."
    main = f"""  <main id="content">
    <header class="brief">
      <h1>Page not found</h1>
      <p class="brief-deck">{e(meta)}</p>
      <p><a href="/">Back to home</a></p>
    </header>
  </main>
"""
    return shell("404", title, meta, main, site)


def render_robots() -> str:
    return f"User-agent: *\nAllow: /\nSitemap: {SITE_ORIGIN}/sitemap.xml\n"


def render_sitemap(events: list[dict] | None = None, now: dt.datetime | None = None) -> str:
    events = events if events is not None else load_events()
    lastmod = sitemap_lastmod(events, now)
    urls = (f"{SITE_ORIGIN}/", f"{SITE_ORIGIN}/past.html", f"{SITE_ORIGIN}/about.html")
    entries = "\n".join(
        f"  <url>\n    <loc>{e(url)}</loc>\n    <lastmod>{lastmod}</lastmod>\n  </url>"
        for url in urls
    )
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n"
        f"{entries}\n"
        "</urlset>\n"
    )


def build(out: Path = DIST, now: dt.datetime | None = None) -> Path:
    events = load_events()
    now = resolve_now(now)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE, out)
    (out / "index.html").write_text(render_index(events, now), encoding="utf-8")
    (out / "past.html").write_text(render_past(events, now), encoding="utf-8")
    (out / "about.html").write_text(render_about(events, now), encoding="utf-8")
    (out / "404.html").write_text(render_404(events, now), encoding="utf-8")
    (out / "robots.txt").write_text(render_robots(), encoding="utf-8")
    (out / "sitemap.xml").write_text(render_sitemap(events, now), encoding="utf-8")
    (out / "CNAME").write_text((ROOT / "CNAME").read_text(encoding="utf-8"), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(f"Built {build(Path(sys.argv[1]) if len(sys.argv) > 1 else DIST)}")
