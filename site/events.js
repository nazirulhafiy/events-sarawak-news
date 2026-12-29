(() => {
  const FULL = ["January","February","March","April","May","June","July","August","September","October","November","December"];
  const SHORT = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const VALID_TYPES = new Set(["festival", "sports", "cultural", "concert"]);
  const params = new URLSearchParams(location.search);
  const typeParam = (params.get("event_type") || "").toLowerCase();
  const activeType = VALID_TYPES.has(typeParam) ? typeParam : null;
  const root = document.querySelector("[data-events-root]");

  function markReady() {
    document.documentElement.classList.add("events-ready");
  }

  if (!root) {
    markReady();
    return;
  }

  try {
    runEventsPage();
  } catch (error) {
    console.error(error);
  } finally {
    markReady();
  }

  function runEventsPage() {
  function kuchingToday() {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kuching", year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(new Date());
    const y = +parts.find(p => p.type === "year").value;
    const m = +parts.find(p => p.type === "month").value;
    const d = +parts.find(p => p.type === "day").value;
    return { y, m, d, iso: `${y}-${String(m).padStart(2,"0")}-${String(d).padStart(2,"0")}` };
  }

  function ymKey(y, m) {
    return `${y}-${String(m).padStart(2, "0")}`;
  }

  function addMonths(y, m, n) {
    const idx = y * 12 + (m - 1) + n;
    return { y: Math.floor(idx / 12), m: (idx % 12) + 1 };
  }

  function monthEndIso(y, m) {
    const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return `${y}-${String(m).padStart(2,"0")}-${String(last).padStart(2,"0")}`;
  }

  function cardLastDay(card) {
    if (card.dataset.lastDay) return card.dataset.lastDay;
    if (card.dataset.dateTbc === "true") {
      return monthEndIso(+card.dataset.tbcYear, +card.dataset.tbcMonth);
    }
    return card.dataset.endDate || card.dataset.startDate;
  }

  function cardListed(card) {
    if (card.dataset.listed) return card.dataset.listed.split(/\s+/).filter(Boolean);
    return [];
  }

  function isPastCard(card, todayIso) {
    return cardLastDay(card) < todayIso;
  }

  function catalog() {
    const node = document.getElementById("event-catalog");
    if (!node) return [];
    try { return JSON.parse(node.textContent || "[]"); } catch (e) { return []; }
  }

  function catalogPastIds(todayIso) {
    return new Set(catalog().filter(row => row.last < todayIso).map(row => row.id));
  }

  function visibleCount(panel) {
    return [...panel.querySelectorAll(".event-card")].filter(c => !c.hidden).length;
  }

  function applyCardReveal(cards) {
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    if (!cards.length || reduceMotion || !("IntersectionObserver" in window)) {
      cards.forEach(card => card.classList.add("is-revealed"));
      return;
    }
    const revealObserver = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-revealed");
        revealObserver.unobserve(entry.target);
      });
    }, { rootMargin: "0px", threshold: 0 });
    cards.forEach(card => revealObserver.observe(card));
  }

  function bindCardClicks(scope) {
    scope.querySelectorAll(".event-card").forEach(card => {
      if (card.dataset.clickBound) return;
      const link = card.querySelector(".event-link");
      if (!link) return;
      card.dataset.clickBound = "1";
      card.addEventListener("click", event => {
        if (event.target.closest("a, button, input, select, textarea")) return;
        link.click();
      });
      card.addEventListener("keydown", event => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        link.click();
      });
    });
  }

  function withSearch(path) {
    return `${path}${location.search || ""}`;
  }

  function handleHash(todayIso, page) {
    const raw = location.hash ? decodeURIComponent(location.hash.slice(1)) : "";
    if (!raw) return null;
    const local = document.getElementById(raw) || document.querySelector(`[data-event-id="${CSS.escape(raw)}"]`);
    const pastIds = catalogPastIds(todayIso);
    if (page === "home" && pastIds.has(raw)) {
      location.replace(`${withSearch("past.html")}#${encodeURIComponent(raw)}`);
      return raw;
    }
    if (page === "past" && local && local.hidden && !pastIds.has(raw)) {
      location.replace(`${withSearch("./")}#${encodeURIComponent(raw)}`);
      return raw;
    }
    return raw;
  }

  function showPastEmpty(groupsRoot) {
    const empty = document.createElement("p");
    empty.className = "event-empty";
    empty.dataset.pastEmpty = "";
    empty.textContent = activeType
      ? `No past ${activeType} events listed yet.`
      : "No past events listed yet.";
    groupsRoot.appendChild(empty);
  }

  const today = kuchingToday();

  if (root.dataset.page === "past") {
    const groupsRoot = root.querySelector("[data-past-groups]");
    const store = root.querySelector("[data-past-store]");
    const cards = [...root.querySelectorAll(".event-card")];
    const byMonth = new Map();
    cards.forEach(card => {
      const past = isPastCard(card, today.iso);
      card.hidden = !past || !!(activeType && card.dataset.eventType !== activeType);
      if (!past) return;
      const last = cardLastDay(card);
      const key = last.slice(0, 7);
      if (!byMonth.has(key)) byMonth.set(key, []);
      byMonth.get(key).push(card);
    });
    const keys = [...byMonth.keys()].sort().reverse();
    groupsRoot.innerHTML = "";
    let appended = 0;
    keys.forEach(key => {
      const [ys, ms] = key.split("-");
      const y = +ys, m = +ms;
      const section = document.createElement("section");
      section.className = "past-month";
      section.dataset.pastMonth = key;
      section.id = `past-${key}`;
      const heading = document.createElement("h2");
      heading.className = "event-month-heading";
      heading.textContent = `${FULL[m - 1]} ${y}`;
      const list = document.createElement("ol");
      list.className = "event-list";
      const items = byMonth.get(key).sort((a, b) => {
        const d = cardLastDay(b).localeCompare(cardLastDay(a));
        if (d) return d;
        return (a.querySelector(".event-name")?.textContent || "").localeCompare(
          b.querySelector(".event-name")?.textContent || ""
        );
      });
      items.forEach(card => {
        card.hidden = !!(activeType && card.dataset.eventType !== activeType);
        card.id = card.dataset.eventId;
        list.appendChild(card);
      });
      const visible = [...list.querySelectorAll(".event-card")].filter(c => !c.hidden);
      if (!visible.length) return;
      section.appendChild(heading);
      section.appendChild(list);
      groupsRoot.appendChild(section);
      appended += 1;
    });
    if (!appended) showPastEmpty(groupsRoot);
    if (store) store.remove();
    bindCardClicks(root);
    applyCardReveal([...root.querySelectorAll(".event-card")].filter(c => !c.hidden));
    handleHash(today.iso, "past");
    const hash = location.hash ? decodeURIComponent(location.hash.slice(1)) : "";
    const target = hash && document.getElementById(hash);
    if (target) target.scrollIntoView();
    return;
  }

  const tabs = document.querySelector("[data-months]");
  const panelsRoot = root.querySelector("[data-panels]");
  const heading = document.querySelector("[data-month-heading]");
  if (!tabs || !panelsRoot) {
    return;
  }

  const allCards = [...panelsRoot.querySelectorAll(".event-card")];
  const uniqueById = new Map();
  allCards.forEach(card => {
    const id = card.dataset.eventId;
    if (!uniqueById.has(id)) uniqueById.set(id, card);
  });

  function upcomingWindow() {
    const start = { y: today.y, m: today.m };
    let end = addMonths(today.y, today.m, 11);
    uniqueById.forEach(card => {
      if (isPastCard(card, today.iso)) return;
      cardListed(card).forEach(key => {
        const [ys, ms] = key.split("-");
        const y = +ys, m = +ms;
        if (y > end.y || (y === end.y && m > end.m)) end = { y, m };
      });
    });
    const months = [];
    let cursor = start;
    while (cursor.y < end.y || (cursor.y === end.y && cursor.m <= end.m)) {
      months.push({ y: cursor.y, m: cursor.m, key: ymKey(cursor.y, cursor.m) });
      cursor = addMonths(cursor.y, cursor.m, 1);
    }
    return months;
  }

  function cloneCard(card, y, m, primaryKey) {
    const copy = card.cloneNode(true);
    const key = ymKey(y, m);
    copy.id = key === primaryKey ? card.dataset.eventId : `${card.dataset.eventId}--${key}`;
    copy.hidden = false;
    copy.classList.remove("is-revealed");
    delete copy.dataset.clickBound;
    return copy;
  }

  function primaryKeyFor(card, windowKeys) {
    const listed = cardListed(card);
    for (const key of windowKeys) {
      if (listed.includes(key)) return key;
    }
    return listed[0];
  }

  function rebuildHome() {
    const months = upcomingWindow();
    const windowKeys = months.map(x => x.key);
    tabs.innerHTML = "";
    panelsRoot.innerHTML = "";
    months.forEach((slot, idx) => {
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("role", "tab");
      button.id = `tab-${slot.key}`;
      button.setAttribute("aria-controls", `panel-${slot.key}`);
      button.className = "category-filter-button";
      button.dataset.ym = slot.key;
      button.dataset.m = String(slot.m);
      button.dataset.y = String(slot.y);
      button.tabIndex = idx === 0 ? 0 : -1;
      tabs.appendChild(button);

      const panel = document.createElement("ol");
      panel.className = "event-list";
      panel.setAttribute("role", "tabpanel");
      panel.id = `panel-${slot.key}`;
      panel.setAttribute("aria-labelledby", `tab-${slot.key}`);
      panel.dataset.panel = slot.key;
      panel.dataset.m = String(slot.m);
      panel.dataset.y = String(slot.y);
      panel.hidden = true;
      panelsRoot.appendChild(panel);
    });

    uniqueById.forEach(card => {
      if (isPastCard(card, today.iso)) return;
      const listed = cardListed(card);
      const primary = primaryKeyFor(card, windowKeys);
      listed.forEach(key => {
        if (!windowKeys.includes(key)) return;
        const [ys, ms] = key.split("-");
        const panel = document.getElementById(`panel-${key}`);
        if (!panel) return;
        panel.appendChild(cloneCard(card, +ys, +ms, primary));
      });
    });

    months.forEach(slot => {
      const panel = document.getElementById(`panel-${slot.key}`);
      const items = [...panel.querySelectorAll(".event-card")];
      items.sort((a, b) => {
        const as = a.dataset.startDate || "9999";
        const bs = b.dataset.startDate || "9999";
        if (as !== bs) return as.localeCompare(bs);
        return (a.querySelector(".event-name")?.textContent || "").localeCompare(
          b.querySelector(".event-name")?.textContent || ""
        );
      });
      items.forEach(card => panel.appendChild(card));
      if (!panel.querySelector(".event-card")) {
        const empty = document.createElement("li");
        empty.className = "event-empty";
        empty.textContent = `No events listed for ${FULL[slot.m - 1]} ${slot.y} yet.`;
        panel.appendChild(empty);
      }
    });
  }

  function applyTypeFilter() {
    const panels = panelsRoot.querySelectorAll("[data-panel]");
    panels.forEach(panel => {
      panel.querySelectorAll(".event-card").forEach(card => {
        const past = isPastCard(card, today.iso);
        card.hidden = past || !!(activeType && card.dataset.eventType !== activeType);
      });
      let note = panel.querySelector("[data-type-filter-empty]");
      const n = visibleCount(panel);
      const hasCards = panel.querySelector(".event-card");
      const monthName = FULL[+panel.dataset.m - 1];
      const year = panel.dataset.y;
      if (activeType && hasCards && n === 0) {
        if (!note) {
          note = document.createElement("li");
          note.className = "event-empty";
          note.dataset.typeFilterEmpty = "";
          panel.appendChild(note);
        }
        const label = activeType.charAt(0).toUpperCase() + activeType.slice(1);
        note.textContent = `No ${label} events listed for ${monthName} ${year} yet.`;
        note.hidden = false;
      } else if (note) {
        note.hidden = true;
      }
      const empty = [...panel.querySelectorAll(".event-empty")].find(n => !n.dataset.typeFilterEmpty);
      if (empty) empty.hidden = !!(hasCards && n > 0);
    });
    tabs.querySelectorAll("[data-ym]").forEach(b => {
      const panel = document.getElementById(`panel-${b.dataset.ym}`);
      if (!panel) return;
      const n = visibleCount(panel);
      let badge = b.querySelector(".category-filter-count");
      if (n) {
        if (!badge) {
          badge = document.createElement("span");
          badge.className = "category-filter-count";
          badge.setAttribute("aria-hidden", "true");
          b.appendChild(document.createTextNode(" "));
          b.appendChild(badge);
        }
        badge.textContent = String(n);
        badge.hidden = false;
      } else if (badge) {
        badge.remove();
      }
      const month = FULL[+b.dataset.m - 1];
      b.textContent = "";
      b.appendChild(document.createTextNode(`${SHORT[+b.dataset.m - 1]} ${b.dataset.y}`));
      if (n) {
        b.appendChild(document.createTextNode(" "));
        const again = document.createElement("span");
        again.className = "category-filter-count";
        again.setAttribute("aria-hidden", "true");
        again.textContent = String(n);
        b.appendChild(again);
      }
      b.setAttribute("aria-label", `${month} ${b.dataset.y}, ${n} event${n === 1 ? "" : "s"}`);
    });
  }

  function firstMonthWithEvents() {
    const buttons = [...tabs.querySelectorAll("[data-ym]")];
    for (const b of buttons) {
      const panel = document.getElementById(`panel-${b.dataset.ym}`);
      if (panel && visibleCount(panel) > 0) return b.dataset.ym;
    }
    return null;
  }

  function select(key, focus) {
    const buttons = [...tabs.querySelectorAll("[data-ym]")];
    buttons.forEach(b => {
      const on = b.dataset.ym === key;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      if (on && focus) b.focus();
    });
    panelsRoot.querySelectorAll("[data-panel]").forEach(p => { p.hidden = p.dataset.panel !== key; });
    const active = tabs.querySelector(".is-active");
    if (heading && active) heading.textContent = `${FULL[+active.dataset.m - 1]} ${active.dataset.y}`;
    if (active) {
      const sc = tabs.scrollWidth > tabs.clientWidth ? tabs : (tabs.closest("[data-category-scroll]") || tabs);
      const ar = active.getBoundingClientRect(), sr = sc.getBoundingClientRect();
      sc.scrollLeft += ar.left - sr.left - (sr.width - ar.width) / 2;
    }
  }

  function nextMonthKey(monthNumber) {
    const match = [...tabs.querySelectorAll("[data-ym]")].find(b => +b.dataset.m === monthNumber);
    return match ? match.dataset.ym : null;
  }

  rebuildHome();
  applyTypeFilter();

  const q = Number(params.get("month"));
  let key = ymKey(today.y, today.m);
  if (q >= 1 && q <= 12) {
    key = nextMonthKey(q) || key;
  }
  if (![...tabs.querySelectorAll("[data-ym]")].some(b => b.dataset.ym === key)) {
    key = ymKey(today.y, today.m);
  }
  if (activeType) {
    const panel = document.getElementById(`panel-${key}`);
    if (!panel || visibleCount(panel) === 0) {
      const first = firstMonthWithEvents();
      if (first) key = first;
    }
  }

  const hashId = handleHash(today.iso, "home");
  if (hashId) {
    const card = document.getElementById(hashId) || panelsRoot.querySelector(`[data-event-id="${CSS.escape(hashId)}"]`);
    const panel = card && card.closest("[data-panel]");
    if (panel) key = panel.dataset.panel;
  }
  select(key);

  tabs.addEventListener("click", ev => { const b = ev.target.closest("[data-ym]"); if (b) select(b.dataset.ym); });
  tabs.addEventListener("keydown", ev => {
    const buttons = [...tabs.querySelectorAll("[data-ym]")];
    const cur = tabs.querySelector(".is-active");
    const idx = buttons.indexOf(cur);
    if (idx < 0) return;
    if (ev.key === "ArrowRight") select(buttons[(idx + 1) % buttons.length].dataset.ym, true);
    else if (ev.key === "ArrowLeft") select(buttons[(idx - 1 + buttons.length) % buttons.length].dataset.ym, true);
    else return;
    ev.preventDefault();
  });

  bindCardClicks(root);
  applyCardReveal([...panelsRoot.querySelectorAll(".event-card")]);
  if (hashId) {
    const target = document.getElementById(hashId) || panelsRoot.querySelector(`[data-event-id="${CSS.escape(hashId)}"]`);
    if (target) target.scrollIntoView();
  }
  }
})();
