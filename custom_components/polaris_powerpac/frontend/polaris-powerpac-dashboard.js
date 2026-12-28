// Polaris PowerPAC: the view strategy's dashboard code, loaded by polaris-powerpac-strategy.js when a view uses it.
//
// The strategy lays out the sections once; every list in them is a live card that reads the integration's entities
// from the frontend's registry, so a new book appears without a reload. The selected book lives in the address
// (#sensor.…), so each browser tab keeps its own.
const DOMAIN = "polaris_powerpac";
const IN_LINE = ["waiting", "copy_found", "in_transit", "suspended"];
const STAGE_ORDER = ["in_transit", "copy_found", "waiting", "suspended"];
const STAGE_ICON = {
  waiting: "mdi:account-clock",
  copy_found: "mdi:book-search",
  in_transit: "mdi:truck-delivery",
  suspended: "mdi:pause-circle",
  ready: "mdi:hand-extended",
};
const STAGE_LABEL = {
  waiting: "Waiting",
  copy_found: "Copy found",
  in_transit: "On its way",
  suspended: "Paused",
  ready: "Ready",
};
const STATE_LABEL = {
  waiting: "Waiting in line",
  copy_found: "Copy found",
  in_transit: "On its way",
  ready: "Ready for pickup",
  suspended: "Paused",
  checked_out: "Checked out",
  overdue: "Overdue",
  returned: "Returned",
  cancelled: "Cancelled",
  expired: "Expired",
  unclaimed: "Not picked up",
  not_supplied: "Not supplied",
  removed: "Removed",
};
const REQ_COLOR = { waiting: "purple", copy_found: "teal", in_transit: "cyan", suspended: "grey", ready: "green" };
const HEX = {
  purple: "#926bc7",
  teal: "#009688",
  cyan: "#00bcd4",
  green: "#4caf50",
  blue: "#2196f3",
  amber: "#ffa000",
  red: "#f44336",
  indigo: "#3f51b5",
  grey: "#bdbdbd",
};

// ── dates (Home Assistant's time zone decides "today") ─────────────────────────
const utc = (d) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10));
const today = (hass, now) =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: hass.config.time_zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
const fmt = (d, o) => new Intl.DateTimeFormat("en-US", { timeZone: "UTC", ...o }).format(new Date(utc(d)));
const nice = (d) => fmt(d, { weekday: "short", month: "short", day: "numeric" }).replace(",", "");
const sd = (d) => fmt(d, { month: "short", day: "numeric" });
const longDate = (d) => fmt(d, { month: "long", day: "numeric", year: "numeric" });
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// ── the model: everything a part needs, read from the registry and the states ──
export function model(
  hass,
  config,
  { hash = decodeURIComponent(globalThis.location?.hash.slice(1) ?? ""), now = new Date() } = {}
) {
  const mine = Object.values(hass.entities || {}).filter((e) => e.platform === DOMAIN);
  const deviceId =
    config.device_id || (mine.find((e) => e.translation_key === "checked_out") || mine[0] || {}).device_id;
  const ents = mine.filter((e) => e.device_id === deviceId);
  const device = (hass.devices || {})[deviceId] || {};
  const devName = device.name_by_user || device.name || "";
  const entryId = device.primary_config_entry || (device.config_entries || [])[0];
  const summary = {};
  // Sensors only: the To-do lists share translation keys with them (a "checked_out" list and a "checked_out" count).
  for (const e of ents)
    if (e.entity_id.startsWith("sensor.") && e.translation_key !== "book_status")
      summary[e.translation_key] = e.entity_id;
  const books = ents
    .filter((e) => e.translation_key === "book_status")
    .map((e) => hass.states[e.entity_id])
    .filter(Boolean);
  const days = (d) => Math.round((utc(d) - utc(today(hass, now))) / 86400000);
  const rel = (d) => {
    const n = days(d);
    if (n === 0) return "today";
    if (n === 1) return "tomorrow";
    if (n === -1) return "yesterday";
    return n > 1 ? `in ${n} days` : `${-n} days ago`;
  };
  const out = books
    .filter((b) => ["checked_out", "overdue"].includes(b.state) && b.attributes.due_date)
    .sort((a, b) => a.attributes.due_date.localeCompare(b.attributes.due_date));
  const ready = books.filter((b) => b.state === "ready");
  const waiting = books.filter((b) => IN_LINE.includes(b.state));
  const requests = STAGE_ORDER.flatMap((st) => {
    const grp = waiting.filter((b) => b.state === st);
    return st === "waiting" ? grp.sort((a, b) => (a.attributes.position ?? 1e9) - (b.attributes.position ?? 1e9)) : grp;
  });
  const book = books.find((b) => b.entity_id === hash) || [...ready, ...out, ...requests][0] || null;
  const short = (b) => {
    const name = b.attributes.friendly_name || b.entity_id;
    return devName && name.startsWith(devName + " ") ? name.slice(devName.length + 1) : name;
  };
  return { hass, deviceId, entryId, summary, books, out, ready, waiting, requests, book, short, days, rel };
}

const bar = (pos, total) => {
  const f = total ? Math.round(((total - pos) / total) * 10) : 0;
  return "▰".repeat(f) + "▱".repeat(10 - f);
};
const loanColor = (m, b) => {
  const n = m.days(b.attributes.due_date);
  return n < 0 ? "red" : n <= 3 ? "amber" : "blue";
};
const renewalNote = (a) => (a.can_renew ? plural(a.renewals_left, "renewal left", "renewals left") : "can’t renew");
const renewals = (a) => ` · ${renewalNote(a)}`;
const loanLine = (m, b) => {
  const a = b.attributes;
  const head =
    m.days(a.due_date) < 0 ? `Overdue since ${nice(a.due_date)}` : `Due ${nice(a.due_date)} · ${m.rel(a.due_date)}`;
  return head + renewals(a);
};
export const caption = (m, b) => {
  const a = b.attributes;
  if (["checked_out", "overdue"].includes(b.state) && a.due_date) {
    const n = m.days(a.due_date);
    return n < 0 ? `Late ${sd(a.due_date)}` : `Due ${sd(a.due_date)}`;
  }
  if (b.state === "ready") return a.pickup_by ? `Pick up by ${sd(a.pickup_by)}` : "Ready";
  if (b.state === "in_transit") return a.estimated_ready ? `On its way ~${sd(a.estimated_ready)}` : "On its way";
  if (b.state === "waiting")
    return (a.position ? `#${a.position}` : "Waiting") + (a.estimated_ready ? ` ~${sd(a.estimated_ready)}` : "");
  return STAGE_LABEL[b.state] || STATE_LABEL[b.state] || b.state;
};
// The shelf's small covers: only the date that matters, or the place in line or stage when there is none.
export const shelfCaption = (b) => {
  const a = b.attributes;
  if (["checked_out", "overdue"].includes(b.state) && a.due_date) return sd(a.due_date);
  if (b.state === "ready") return a.pickup_by ? sd(a.pickup_by) : STAGE_LABEL.ready;
  if (a.estimated_ready) return `~${sd(a.estimated_ready)}`;
  if (b.state === "waiting" && a.position) return `#${a.position}`;
  return STAGE_LABEL[b.state] || STATE_LABEL[b.state] || b.state;
};
const reqLine = (m, b) => {
  const a = b.attributes;
  if (b.state === "ready") return `Pick up ${a.pickup_by ? `by ${nice(a.pickup_by)} · ${m.rel(a.pickup_by)}` : "now"}`;
  let s = STAGE_LABEL[b.state] || STATE_LABEL[b.state] || b.state;
  if (b.state === "waiting" && a.position)
    s += ` · #${a.position} of ${a.queue_length} ${bar(a.position, a.queue_length)}`;
  if (a.estimated_ready) s += ` · around ${nice(a.estimated_ready)}`;
  return s;
};

// ── one tappable line ──────────────────────────────────────────────────────────
function line(m, o) {
  const tap =
    o.tap === "select"
      ? { action: "navigate", navigation_path: `#${o.entity}` }
      : o.tap === "more"
        ? { action: "more-info" }
        : { action: "none" };
  const hold = o.tap === "select" ? { action: "more-info" } : { action: "none" };
  const base = {
    entity: o.entity,
    primary: o.primary,
    secondary: o.secondary || "",
    icon: o.icon,
    color: o.color,
    tap_action: tap,
    hold_action: hold,
  };
  if (o.picture) base.picture = o.picture;
  if (o.badge_icon) Object.assign(base, { badge_icon: o.badge_icon, badge_color: o.badge_color });
  if (o.vertical) base.vertical = true;
  if (o.multiline) base.multiline_secondary = true;
  if (o.end) base.end = o.end;
  if (!o.entity) delete base.entity;
  return { type: "custom:polaris-powerpac-row", ...base };
}

// ── the book's journey: seven fixed stages ─────────────────────────────────────
export function track(m, b) {
  const a = b.attributes;
  const tl = a.timeline || [];
  const firstOn = (kind, status) =>
    (tl.find((s) => s.kind === kind && (status === undefined || s.status === status)) || {}).on || "";
  const ended = tl.filter((s) => s.kind === "request_ended");
  const lateReturn = b.state === "returned" && a.due_date && a.returned_on && a.returned_on > a.due_date;
  const raw = [
    ["Requested", "mdi:bookmark-plus", "purple", firstOn("requested") || a.placed_date || "", ""],
    ["Copy found", "mdi:book-search", "teal", firstOn("status", "pending"), ""],
    ["On its way", "mdi:truck-delivery", "cyan", firstOn("status", "in_transit"), ""],
    [
      "Ready",
      "mdi:hand-extended",
      "green",
      firstOn("ready") || firstOn("status", "ready"),
      a.estimated_ready && IN_LINE.includes(b.state) ? `~${sd(a.estimated_ready)}` : "",
    ],
    ["Checked out", "mdi:book-arrow-right", "blue", firstOn("checked_out") || a.checkout_date || "", ""],
    [
      "Due",
      "mdi:calendar-clock",
      b.state === "overdue" || lateReturn ? "red" : "amber",
      ["overdue", "returned"].includes(b.state) ? a.due_date || "" : "",
      a.due_date && b.state === "checked_out" ? sd(a.due_date) : "",
      a.due_date && b.state === "checked_out" ? renewalNote(a) : "",
    ],
    ["Returned", "mdi:book-arrow-left", "indigo", firstOn("returned") || a.returned_on || "", ""],
  ];
  let last = -1;
  raw.forEach((s, i) => s[3] && (last = i));
  const stages = [];
  raw.forEach(([label, icon, color, on, ahead, note = ""], i) => {
    if (ended.length && i > last) {
      if (i === last + 1) {
        const e = ended[ended.length - 1];
        stages.push({
          label: e.text.split(",")[0],
          icon: "mdi:close-circle",
          color: "red",
          date: sd(e.on),
          note: "",
          kind: "ended",
        });
      }
    } else if (on) {
      const current = i === last && b.state !== "returned" && !ended.length;
      stages.push({ label, icon, color, date: sd(on), note, kind: current ? "current" : "done" });
    } else if (i < last) {
      stages.push({ label, icon, color: "grey", date: "", note: "", kind: "skipped" });
    } else {
      stages.push({ label, icon, color: "grey", date: ahead, note, kind: "ahead" });
    }
  });
  return stages;
}

// Name, date and note each on a line of their own; the date and note sit under the name, past the icon.
const DETAIL_INDENT = "&nbsp;".repeat(9);
// After a connector, the rest of the way to the name.
const CONNECTOR_GAP = "&nbsp;".repeat(3) + "&#8202;";

function journeyMarkdown(stages) {
  // Solid from the first stage down to where the book is now, dashed after it, like the italics of what lies ahead.
  const now = stages.findIndex((st) => st.kind === "current" || st.kind === "ended");
  const reached = now >= 0 ? now : stages.findLastIndex((st) => st.kind === "done");
  const grey = (text) => `<font color="#9e9e9e">*${text}*</font>`;
  return stages
    .map((st, i) => {
      const ic = `<font color="${HEX[st.color]}"><ha-icon icon="${st.icon}"></ha-icon></font>`;
      let label = st.label;
      let details = [st.date, st.note];
      if (st.kind === "current") label = `<font color="${HEX[st.color]}"><u>**${st.label}**</u></font>`;
      else if (st.kind === "ended") label = `<font color="#f44336">**${st.label}**</font>`;
      else if (st.kind === "skipped") [label, details] = [`<font color="#bdbdbd">~~${st.label}~~</font>`, []];
      else if (st.kind === "ahead") [label, details] = [grey(st.label), details.filter(Boolean).map(grey)];
      const next = stages[i + 1];
      // The connector to the next stage runs past this stage's date and note too.
      const line = next ? `<font color="#bdbdbd">&nbsp;&nbsp;&nbsp;${i < reached ? "│" : "┆"}</font>` : "";
      const lines = details.filter(Boolean).map((text) => `\n${line ? line + CONNECTOR_GAP : DETAIL_INDENT}${text}`);
      return `${ic} ${label}${lines.join("")}${line ? `\n${line}\n` : "\n"}`;
    })
    .join("");
}

// ── the parts ──────────────────────────────────────────────────────────────────
export const PARTS = {
  attention(m) {
    const cards = [];
    for (const b of m.ready)
      cards.push(
        line(m, {
          entity: b.entity_id,
          tap: "select",
          primary: m.short(b),
          secondary: reqLine(m, b),
          picture: b.attributes.entity_picture,
          icon: "mdi:hand-extended",
          color: "green",
          badge_icon: "mdi:hand-extended",
          badge_color: "green",
          multiline: true,
        })
      );
    for (const b of m.out.filter((b) => m.days(b.attributes.due_date) <= 3)) {
      const color = loanColor(m, b);
      cards.push(
        line(m, {
          entity: b.entity_id,
          tap: "select",
          primary: m.short(b),
          secondary: loanLine(m, b),
          picture: b.attributes.entity_picture,
          icon: "mdi:book-alert",
          color,
          badge_icon: m.days(b.attributes.due_date) < 0 ? "mdi:alert-circle" : "mdi:clock-alert",
          badge_color: color,
          multiline: true,
        })
      );
    }
    if (!cards.length) {
      const next = m.out[0];
      cards.push(
        line(m, {
          primary: "Nothing needs you",
          secondary: next
            ? `Next due ${nice(next.attributes.due_date)} · ${m.rel(next.attributes.due_date)}`
            : "No books at home",
          icon: "mdi:check-circle",
          color: "green",
        })
      );
    }
    return cards;
  },

  next(m, config) {
    const sensor = m.summary[config.sensor];
    if (!sensor) return [];
    const ids = (m.hass.states[sensor] || { attributes: {} }).attributes.entity_id || [];
    const first = ids.length && m.hass.states[ids[0]];
    return [
      line(m, {
        entity: sensor,
        tap: "more",
        primary: first ? m.short(first) + (ids.length > 1 ? " +" : "") : "None",
        icon: "",
        color: config.color,
      }),
    ];
  },

  // `list:` names one layout, or several shown one after the other, e.g. [shelf, tiles].
  list(m, config = {}) {
    const layouts = [].concat(config.list ?? "rows");
    if (layouts.length > 1 || layouts[0] !== "rows")
      return layouts.flatMap((layout) => (layout === "rows" ? PARTS.list(m) : (PARTS[layout] || PARTS.list)(m)));
    // Short dates ("Dec 27") leave the title more room; the sensors keep their ISO dates.
    const row = (b, text) => ({
      type: "custom:polaris-powerpac-list-row",
      entity: b.entity_id,
      name: (m.book && m.book.entity_id === b.entity_id ? "▶ " : "") + m.short(b),
      text,
      tap_action: { action: "navigate", navigation_path: `#${b.entity_id}` },
      hold_action: { action: "more-info" },
    });
    const rows = [];
    if (m.ready.length || m.out.length) rows.push({ type: "section", label: "At home and ready" });
    for (const b of [...m.ready, ...m.out]) {
      const a = b.attributes;
      if (b.state === "ready") rows.push(row(b, a.pickup_by ? `📬 by ${sd(a.pickup_by)}` : "📬 ready"));
      else rows.push(row(b, `${m.days(a.due_date) <= 3 ? "⚠️ " : ""}${sd(a.due_date)}`));
    }
    if (m.requests.length) rows.push({ type: "section", label: "On the way" });
    for (const b of m.requests) {
      const a = b.attributes;
      const requested = `${b.state === "suspended" ? "⏸ requested" : "requested"}${a.placed_date ? ` ${sd(a.placed_date)}` : ""}`;
      rows.push(row(b, a.estimated_ready ? `~${sd(a.estimated_ready)}` : a.position ? `#${a.position}` : requested));
    }
    if (!rows.length) return [{ type: "markdown", content: "No books checked out or requested." }];
    return [{ type: "entities", state_color: false, entities: rows }];
  },

  // The same two lists as tile-look cards: cover with a stage badge, title, status, and the date on the right.
  tiles(m) {
    const tile = (b, color, secondary, end) =>
      line(m, {
        entity: b.entity_id,
        tap: "select",
        primary: (m.book && m.book.entity_id === b.entity_id ? "▶ " : "") + m.short(b),
        secondary,
        end,
        picture: b.attributes.entity_picture,
        icon: STAGE_ICON[b.state] || "mdi:book-open-variant",
        color,
        badge_icon: STAGE_ICON[b.state] || (b.state === "overdue" ? "mdi:alert-circle" : "mdi:book-open-variant"),
        badge_color: color,
      });
    const heading = (text, icon) => ({ type: "heading", heading: text, heading_style: "subtitle", icon });
    const cards = [];
    if (m.ready.length || m.out.length) cards.push(heading("At home and ready", "mdi:bookshelf"));
    for (const b of m.ready) {
      const by = b.attributes.pickup_by;
      cards.push(tile(b, "green", STATE_LABEL.ready, by ? `📬 by ${longDate(by)}` : "📬 ready"));
    }
    for (const b of m.out) {
      const a = b.attributes;
      const status = `${STATE_LABEL[b.state] || b.state} · ${renewalNote(a)}`;
      cards.push(tile(b, loanColor(m, b), status, `${m.days(a.due_date) <= 3 ? "⚠️ " : ""}${longDate(a.due_date)}`));
    }
    if (m.requests.length) cards.push(heading("On the way", "mdi:truck-delivery"));
    for (const b of m.requests) {
      const a = b.attributes;
      const status =
        b.state === "waiting" && a.position
          ? `${STATE_LABEL.waiting} · #${a.position} of ${a.queue_length}`
          : STATE_LABEL[b.state] || b.state;
      const requested = `${b.state === "suspended" ? "⏸ requested" : "requested"}${a.placed_date ? ` ${longDate(a.placed_date)}` : ""}`;
      cards.push(
        tile(b, REQ_COLOR[b.state] || "grey", status, a.estimated_ready ? `~${longDate(a.estimated_ready)}` : requested)
      );
    }
    return cards.length ? cards : [{ type: "markdown", content: "No books checked out or requested." }];
  },

  // The two lists as shelves of covers, captioned like the large cover; a book without a cover gets its stage icon.
  shelf(m) {
    const select = (b) => ({
      tap_action: { action: "navigate", navigation_path: `#${b.entity_id}` },
      hold_action: { action: "more-info" },
    });
    const cover = (b) => {
      const name = shelfCaption(b); // no ▶: it would not fit, and the pane beside it names the selected book
      if (!b.attributes.entity_picture)
        return line(m, {
          entity: b.entity_id,
          tap: "select",
          primary: m.short(b),
          secondary: name,
          icon: STAGE_ICON[b.state] || "mdi:book-open-variant",
          color: REQ_COLOR[b.state] || loanColor(m, b),
          vertical: true,
        });
      return {
        type: "custom:polaris-powerpac-cover",
        entity: b.entity_id,
        image: b.attributes.entity_picture,
        title: m.short(b),
        caption: name,
        ...select(b),
      };
    };
    const shelf = (heading, icon, books) =>
      books.length
        ? [
            { type: "heading", heading, heading_style: "subtitle", icon },
            { type: "grid", columns: 5, square: false, cards: books.map(cover) },
          ]
        : [];
    const cards = [
      ...shelf("At home and ready", "mdi:bookshelf", [...m.ready, ...m.out]),
      ...shelf("On the way", "mdi:truck-delivery", m.requests),
    ];
    return cards.length ? cards : [{ type: "markdown", content: "No books checked out or requested." }];
  },

  // The counts and the two "next" cards, for a dashboard of its own; the strategy lays these out in its own grid.
  summary(m, config = {}) {
    const tile = (key, name, color, icon) =>
      m.summary[key] && { type: "tile", entity: m.summary[key], name, color, ...(icon ? { icon } : {}) };
    const next = (key, heading, icon, color) =>
      m.summary[key] && {
        type: "vertical-stack",
        cards: [
          {
            type: "heading",
            heading,
            heading_style: "subtitle",
            icon,
            badges: [
              {
                type: "entity",
                entity: m.summary[key],
                show_icon: false,
                show_state: true,
                color,
                tap_action: { action: "more-info" },
              },
            ],
          },
          { type: "custom:polaris-powerpac-section", part: "next", device_id: m.deviceId, sensor: key, icon, color },
        ],
      };
    const counts = [
      tile("checked_out", "At home", "blue", "mdi:book-open-variant"),
      tile("requests_waiting", "On the way", "purple", "mdi:timer-sand"),
      tile("requests_ready", "Ready to pick up", "green"),
      tile("overdue", "Overdue", "red"),
    ].filter(Boolean);
    const nexts = [
      next("next_due_date", "Next due", "mdi:calendar-clock", "amber"),
      next("next_ready_estimate", "Next to arrive", "mdi:calendar-question", "teal"),
    ].filter(Boolean);
    return [
      { type: "grid", columns: config.columns || 2, square: false, cards: counts },
      { type: "grid", columns: 2, square: false, cards: nexts },
    ].filter((g) => g.cards.length);
  },

  // How the card's borrowing went: returns, punctuality, time kept and waited, and books over the last 30 days.
  reading(m) {
    const tile = (key, name, icon, color) =>
      m.summary[key] && { type: "tile", entity: m.summary[key], name, icon, color };
    const tiles = [
      tile("books_returned", "Books returned", "mdi:book-check", "indigo"),
      tile("on_time_percent", "Returned on time", "mdi:calendar-check", "green"),
      tile("avg_kept_days", "Average time kept", "mdi:book-clock", "blue"),
      tile("avg_wait_days", "Average wait", "mdi:timer-sand", "purple"),
    ].filter(Boolean);
    const series = [
      m.summary.checked_out && { entity: m.summary.checked_out, name: "At home" },
      m.summary.requests_waiting && { entity: m.summary.requests_waiting, name: "On the way" },
    ].filter(Boolean);
    return [
      { type: "heading", heading: "My reading", icon: "mdi:chart-line" },
      ...(tiles.length ? [{ type: "grid", columns: 2, square: false, cards: tiles }] : []),
      ...(series.length
        ? [
            {
              type: "statistics-graph",
              title: "Books over time",
              entities: series,
              stat_types: ["max"],
              chart_type: "line",
              period: "day",
              days_to_show: 30,
            },
          ]
        : []),
    ];
  },

  // When the catalog was last read; tapping asks for a check now.
  check(m) {
    const sensor = m.summary.last_successful_check;
    if (!sensor) return [];
    return [
      { type: "heading", heading: "Library card", heading_style: "subtitle" },
      {
        type: "tile",
        entity: sensor,
        name: "Last check — tap to check now",
        icon: "mdi:refresh",
        color: "grey",
        tap_action: m.entryId
          ? {
              action: "perform-action",
              perform_action: "polaris_powerpac.refresh_data",
              data: { config_entry_id: m.entryId },
              confirmation: { text: "Check the library now?" },
            }
          : { action: "more-info" },
      },
    ];
  },

  pane(m) {
    const b = m.book;
    if (!b) return [line(m, { primary: "Choose a book", secondary: "Tap a book in a list.", icon: "mdi:book-search" })];
    const a = b.attributes;
    const head = {
      type: "heading",
      heading: m.short(b),
      heading_style: "title",
      tap_action: { action: "more-info", entity: b.entity_id },
      badges: a.author
        ? [
            {
              type: "entity",
              entity: b.entity_id,
              show_state: true,
              show_icon: false,
              state_content: "author",
              tap_action: { action: "none" },
            },
          ]
        : [],
    };
    const journey = { type: "markdown", content: journeyMarkdown(track(m, b)) };
    const cover = {
      type: "picture-entity",
      entity: b.entity_id,
      image: a.entity_picture,
      name: caption(m, b),
      show_name: true,
      show_state: false,
      aspect_ratio: "2:3",
      tap_action: { action: "more-info" },
    };
    return [
      head,
      {
        type: "grid",
        columns: 2,
        square: false,
        cards: a.entity_picture ? [{ type: "vertical-stack", cards: [cover] }, journey] : [journey],
      },
    ];
  },

  track(m) {
    const b = m.book;
    if (!b) return [];
    const cards = track(m, b).map((st) => {
      const day = st.date;
      const look = {
        current: [st.icon, st.color, st.label, day, "mdi:circle"],
        done: [st.icon, st.color, st.label, day, ""],
        ended: ["mdi:close-circle", "red", st.label.replace("Request ", "").split(" (")[0], day, ""],
        skipped: [st.icon, "disabled", st.label, "skipped", ""],
        ahead: [st.icon, "disabled", st.label, day, ""],
      }[st.kind];
      return line(m, {
        primary: look[2],
        secondary: look[3] || "\u00a0",
        icon: look[0],
        color: look[1],
        badge_icon: look[4] || undefined,
        badge_color: look[1],
        vertical: true,
      });
    });
    while (cards.length < 7)
      cards.push(line(m, { primary: " ", secondary: " ", icon: "mdi:blank", color: "disabled", vertical: true }));
    return [{ type: "grid", columns: 7, square: false, cards }];
  },

  coming(m) {
    const items = [];
    for (const b of m.out) {
      const a = b.attributes;
      if (b.state === "overdue")
        items.push([
          "0000-00-00",
          0,
          b,
          `Overdue since ${sd(a.due_date)} · ${m.rel(a.due_date)}`,
          "mdi:alert-circle",
          "red",
        ]);
      else
        items.push([
          a.due_date,
          2,
          b,
          "Due" + renewals(a),
          "mdi:calendar-clock",
          m.days(a.due_date) <= 3 ? "amber" : "blue",
        ]);
    }
    for (const b of m.ready.filter((b) => b.attributes.pickup_by))
      items.push([b.attributes.pickup_by, 1, b, "Last day to pick up", "mdi:hand-extended", "green"]);
    for (const b of m.waiting.filter((b) => b.attributes.estimated_ready)) {
      const a = b.attributes;
      const range =
        a.estimated_earliest && a.estimated_latest ? `, ${sd(a.estimated_earliest)} – ${sd(a.estimated_latest)}` : "";
      items.push([
        a.estimated_ready,
        3,
        b,
        `Expected ready (estimate${range})`,
        STAGE_ICON[b.state] || "mdi:timer-sand",
        REQ_COLOR[b.state] || "purple",
      ]);
    }
    items.sort((x, y) => x[0].localeCompare(y[0]) || x[1] - y[1]);
    const cards = [];
    let day = "";
    for (const [when, , b, text, icon, color] of items) {
      if (when !== day) {
        day = when;
        cards.push({
          type: "heading",
          heading_style: "subtitle",
          heading: when === "0000-00-00" ? "Overdue" : `${nice(when)} · ${m.rel(when)}`,
        });
      }
      cards.push(
        line(m, {
          entity: b.entity_id,
          tap: "select",
          primary: m.short(b),
          secondary: text,
          picture: b.attributes.entity_picture,
          icon,
          color,
          badge_icon: icon,
          badge_color: color,
        })
      );
    }
    return cards.length
      ? cards
      : [line(m, { primary: "Nothing coming up", icon: "mdi:calendar-check", color: "green" })];
  },
};

// ── the live card: rebuilds its native cards only when what they show changes ──
const Element = globalThis.HTMLElement ?? class {};

// The height of the longest journey, every stage dated, so what lies under the book detail stays put between books.
const PANE_HEIGHT = 530;

class PolarisPowerpacSection extends Element {
  setConfig(config) {
    if (!PARTS[config.part]) throw new Error(`Unknown part: ${config.part}`);
    this._config = config;
    this._sig = null;
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  connectedCallback() {
    this._onLocation = () => this._update();
    window.addEventListener("location-changed", this._onLocation);
    window.addEventListener("hashchange", this._onLocation);
    this._update();
  }

  disconnectedCallback() {
    window.removeEventListener("location-changed", this._onLocation);
    window.removeEventListener("hashchange", this._onLocation);
  }

  getCardSize() {
    return 3;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  async _update() {
    if (!this._hass || !this._config) return;
    const m = model(this._hass, this._config);
    const cards = PARTS[this._config.part](m, this._config);
    const sig = JSON.stringify(cards);
    if (sig !== this._sig) {
      this._sig = sig;
      const run = (this._run = (this._run || 0) + 1);
      const helpers = await window.loadCardHelpers();
      if (run !== this._run) return;
      if (!this.shadowRoot) {
        this.attachShadow({ mode: "open" });
        const style = document.createElement("style");
        style.textContent =
          ":host{display:block}.stack{display:flex;flex-direction:column;gap:8px}" +
          `.pane{min-height:${PANE_HEIGHT}px}.pane>:last-child{flex:1;display:grid}`;
        this._stack = document.createElement("div");
        this._stack.className = this._config.part === "pane" ? "stack pane" : "stack";
        this.shadowRoot.append(style, this._stack);
      }
      this._els = cards.map((c) => helpers.createCardElement(c));
      this._stack.replaceChildren(...this._els);
    }
    for (const el of this._els || []) el.hass = this._hass;
  }
}

// ── one line: an icon or cover, a title and a detail ────────────────────────────
class PolarisPowerpacRow extends Element {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
  }

  getCardSize() {
    return 1;
  }

  _act(action) {
    const c = this._config;
    if (action.action === "navigate") {
      history.pushState(null, "", action.navigation_path);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } else if (action.action === "more-info" && c.entity) {
      this.dispatchEvent(
        new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: c.entity } })
      );
    }
  }

  // A shadow root, and tap and hold (half a second) on the whole card.
  _root() {
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      let timer;
      let held = false;
      this.addEventListener("pointerdown", () => {
        held = false;
        timer = setTimeout(() => {
          held = true;
          this._act(this._config.hold_action || {});
        }, 500);
      });
      this.addEventListener("pointerup", () => clearTimeout(timer));
      this.addEventListener("pointerleave", () => clearTimeout(timer));
      this.addEventListener("click", () => !held && this._act(this._config.tap_action || {}));
    }
    return this.shadowRoot;
  }

  _render() {
    const c = this._config;
    this._root();
    const color = c.color ? `var(--${c.color}-color, ${c.color})` : "var(--state-icon-color)";
    const clickable = (c.tap_action || {}).action !== "none";
    const esc = (s) =>
      String(s ?? "").replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
    const bare = !c.picture && !c.icon && !c.vertical;
    const art = c.picture
      ? `<img src="${esc(c.picture)}" alt="">`
      : `<ha-icon icon="${esc(c.icon || "mdi:book")}"></ha-icon>`;
    const badge = c.badge_icon
      ? `<span class="badge" style="background:var(--${c.badge_color}-color, ${c.badge_color})"><ha-icon icon="${esc(c.badge_icon)}"></ha-icon></span>`
      : "";
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { display:flex; align-items:center; gap:10px; padding:10px 12px; height:100%; box-sizing:border-box;
          cursor:${clickable ? "pointer" : "default"}; }
        ha-card.vertical { flex-direction:column; text-align:center; gap:6px; }
        .art { position:relative; flex:none; width:36px; height:36px; border-radius:50%; display:flex;
          align-items:center; justify-content:center; color:${color}; }
        .art::before { content:""; position:absolute; inset:0; border-radius:50%; background:${color}; opacity:.2; }
        .art img { width:36px; height:36px; border-radius:50%; object-fit:cover; position:relative; }
        .art ha-icon { --mdc-icon-size:20px; position:relative; }
        .badge { position:absolute; top:-3px; right:-3px; width:16px; height:16px; border-radius:50%; display:flex;
          align-items:center; justify-content:center; color:#fff; }
        .badge ha-icon { --mdc-icon-size:11px; }
        .text { min-width:0; flex:1; }
        .p { font-weight:500; font-size:14px; color:var(--primary-text-color); white-space:nowrap; overflow:hidden;
          text-overflow:ellipsis; }
        .end { flex:none; font-size:13px; color:var(--primary-text-color); white-space:nowrap; }
        .s { font-size:12px; color:var(--secondary-text-color); white-space:${c.multiline_secondary ? "normal" : "nowrap"};
          overflow:hidden; text-overflow:ellipsis; }
        .vertical .p, .vertical .s { white-space:nowrap; }
      </style>
      <ha-card class="${c.vertical ? "vertical" : ""}">
        ${bare ? "" : `<div class="art">${art}${badge}</div>`}
        <div class="text"><div class="p">${esc(c.primary)}</div>${c.secondary ? `<div class="s">${esc(c.secondary)}</div>` : ""}</div>
        ${c.end ? `<div class="end">${esc(c.end)}</div>` : ""}
      </ha-card>`;
  }
}

// ── the strategy: lays out the 3-wide view for one library card ────────────────
export function generateDashboard(config, hass) {
  const cards = [];
  for (const e of Object.values(hass.entities || {}))
    if (e.platform === DOMAIN && e.translation_key === "checked_out" && !cards.includes(e.device_id))
      cards.push(e.device_id);
  const name = (id) => {
    const device = (hass.devices || {})[id] || {};
    return device.name_by_user || device.name || "Books";
  };
  if (!cards.length) return { views: [generateView({}, hass)] };
  return {
    views: cards.map((id, i) => ({
      title: cards.length > 1 ? name(id) : "Books",
      path: i ? `card-${i + 1}` : "books",
      icon: "mdi:bookshelf",
      strategy: {
        type: "custom:polaris-powerpac",
        device_id: id,
        ...(config.list ? { list: config.list } : {}),
        ...(config.shelf ? { shelf: config.shelf } : {}),
      },
    })),
  };
}

export function generateView(config, hass) {
  const mine = Object.values(hass.entities || {}).filter((e) => e.platform === DOMAIN);
  const deviceId =
    config.device_id || (mine.find((e) => e.translation_key === "checked_out") || mine[0] || {}).device_id;
  if (!deviceId)
    return { type: "panel", cards: [{ type: "markdown", content: "No Polaris PowerPAC library card is set up." }] };
  const id = (key) =>
    (mine.find((e) => e.device_id === deviceId && e.translation_key === key && e.entity_id.startsWith("sensor.")) || {})
      .entity_id;
  const part = (name, extra = {}) => ({
    type: "custom:polaris-powerpac-section",
    part: name,
    device_id: deviceId,
    grid_options: { columns: "full" },
    ...extra,
  });
  const tile = (key, name, color, icon) => ({
    type: "tile",
    entity: id(key),
    name,
    color,
    ...(icon ? { icon } : {}),
    grid_options: { columns: 4 },
  });
  const next = (key, heading, icon, color) => ({
    type: "vertical-stack",
    grid_options: { columns: 12 },
    cards: [
      {
        type: "heading",
        heading,
        heading_style: "subtitle",
        icon,
        badges: [
          {
            type: "entity",
            entity: id(key),
            show_icon: false,
            show_state: true,
            color,
            tap_action: { action: "more-info" },
          },
        ],
      },
      part("next", { sensor: key, icon, color }),
    ],
  });
  // Two sections side by side, each flowing on its own, so a long left side leaves no gap under the counts.
  const column = (...cards) => ({
    type: "vertical-stack",
    grid_options: { columns: 12 },
    cards: cards.filter(Boolean),
  });
  return {
    type: "sections",
    max_columns: 3,
    sections: [
      {
        type: "grid",
        column_span: 1,
        cards: [
          { type: "heading", heading: "Needs attention", icon: "mdi:bell-ring" },
          part("attention"),
          part("list", config.list ? { list: config.list } : {}),
        ],
      },
      {
        type: "grid",
        column_span: 2,
        cards: [
          tile("checked_out", "At home", "blue", "mdi:book-open-variant"),
          tile("requests_waiting", "On the way", "purple", "mdi:timer-sand"),
          tile("requests_ready", "Ready to pick up", "green"),
          tile("overdue", "Overdue", "red"),
          next("next_due_date", "Next due", "mdi:calendar-clock", "amber"),
          next("next_ready_estimate", "Next to arrive", "mdi:calendar-question", "teal"),
          column(part("pane"), config.shelf === "below_detail" && part("shelf")),
          column(
            config.shelf === "right_of_detail" && part("shelf"),
            { type: "heading", heading: "Coming up", icon: "mdi:calendar-clock" },
            part("coming")
          ),
        ],
      },
    ],
  };
}

// ── a small cover with its date on a see-through bar, sized for a shelf of five ──
class PolarisPowerpacCover extends PolarisPowerpacRow {
  getCardSize() {
    return 2;
  }

  _render() {
    const c = this._config;
    const esc = (t) =>
      String(t ?? "").replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
    this._root().innerHTML = `
      <style>
        ha-card { position:relative; overflow:hidden; aspect-ratio:2 / 3; cursor:pointer; }
        img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
        .caption { position:absolute; left:0; right:0; bottom:0; padding:3px 2px; text-align:center; color:#fff;
          background:rgba(0, 0, 0, 0.45); font-size:12px; font-weight:500; white-space:nowrap; overflow:hidden;
          text-overflow:ellipsis; }
      </style>
      <ha-card><img src="${esc(c.image)}" alt="${esc(c.title)}" loading="lazy"><div class="caption">${esc(c.caption)}</div></ha-card>`;
  }
}

// ── one list row: Home Assistant's own entity row with a short text on the right ──
class PolarisPowerpacListRow extends Element {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._config || !this._hass) return;
    if (!this._row) {
      this.attachShadow({ mode: "open" });
      const style = document.createElement("style");
      style.textContent = ".text { text-align: end; white-space: nowrap; margin-inline-start: 8px; }";
      this._row = document.createElement("hui-generic-entity-row");
      this._text = document.createElement("div");
      this._text.className = "text";
      this._row.append(this._text);
      this.shadowRoot.append(style, this._row);
    }
    this._row.hass = this._hass;
    this._row.config = this._config;
    this._text.textContent = this._config.text;
  }
}

if (globalThis.customElements && !customElements.get("polaris-powerpac-section-impl")) {
  customElements.define("polaris-powerpac-section-impl", PolarisPowerpacSection);
  customElements.define("polaris-powerpac-row", PolarisPowerpacRow);
  customElements.define("polaris-powerpac-list-row", PolarisPowerpacListRow);
  customElements.define("polaris-powerpac-cover", PolarisPowerpacCover);
}
