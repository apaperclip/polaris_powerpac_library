// Tests for the dashboard strategy's logic, run with Node's own test runner (script/test's post hook).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  PARTS,
  caption,
  generateDashboard,
  generateView,
  model,
  track,
} from "../../custom_components/polaris_powerpac/frontend/polaris-powerpac-dashboard.js";

const NOW = new Date("2026-12-21T12:00:00Z");

function book(id, state, attributes = {}) {
  return {
    entity_id: `sensor.demo_card_${id}`,
    state,
    attributes: { friendly_name: `Demo card ${id}`, ...attributes },
  };
}

function fakeHass(books, { extraDevice = false } = {}) {
  const entities = {};
  const states = {};
  const add = (entity_id, translation_key, device_id = "d1", state = { entity_id, state: "0", attributes: {} }) => {
    entities[entity_id] = { entity_id, platform: "polaris_powerpac", translation_key, device_id };
    states[entity_id] = state;
  };
  for (const key of ["checked_out", "requests_waiting", "requests_ready", "overdue"])
    add(`sensor.demo_card_${key}`, key);
  add("sensor.demo_card_next_due_date", "next_due_date", "d1", {
    entity_id: "sensor.demo_card_next_due_date",
    state: "2026-12-22",
    attributes: { entity_id: ["sensor.demo_card_soon", "sensor.demo_card_later"] },
  });
  add("sensor.demo_card_next_estimated_ready_date", "next_ready_estimate");
  for (const b of books) add(b.entity_id, "book_status", "d1", b);
  if (extraDevice) add("sensor.other_card_x", "book_status", "d2", book("x", "ready"));
  // The integration's To-do list shares the "checked_out" key with the count sensor, and comes first.
  entities["todo.demo_card_checked_out"] = {
    entity_id: "todo.demo_card_checked_out",
    platform: "polaris_powerpac",
    translation_key: "checked_out",
    device_id: "d1",
  };
  entities["light.kitchen"] = { entity_id: "light.kitchen", platform: "hue", device_id: "d9" };
  return {
    entities,
    states,
    devices: { d1: { name: "Demo card" }, d2: { name: "Other card" } },
    config: { time_zone: "UTC" },
  };
}

const SHELF = [
  book("later", "checked_out", { due_date: "2027-01-10", can_renew: true, renewals_left: 2 }),
  book("soon", "checked_out", { due_date: "2026-12-22", can_renew: true, renewals_left: 1 }),
  book("late", "overdue", { due_date: "2026-12-18", can_renew: false }),
  book("pickup", "ready", { pickup_by: "2026-12-27" }),
  book("second", "waiting", { position: 2, queue_length: 4 }),
  book("first", "waiting", { position: 1, queue_length: 4, estimated_ready: "2026-12-30" }),
  book("moving", "in_transit", { estimated_ready: "2026-12-23" }),
  book("paused", "suspended", { placed_date: "2026-12-06" }),
];

test("the model reads only this card's books and orders them as the view shows them", () => {
  const m = model(fakeHass(SHELF, { extraDevice: true }), {}, { hash: "", now: NOW });
  const ids = (list) => list.map((b) => b.entity_id.replace("sensor.demo_card_", ""));
  assert.deepEqual(ids(m.out), ["late", "soon", "later"]);
  assert.deepEqual(ids(m.ready), ["pickup"]);
  assert.deepEqual(ids(m.requests), ["moving", "first", "second", "paused"]);
  assert.equal(m.books.length, SHELF.length);
  assert.equal(m.short(m.out[0]), "late");
  assert.equal(m.book.entity_id, "sensor.demo_card_pickup");
  assert.equal(m.days("2026-12-22"), 1);
  assert.equal(m.rel("2026-12-18"), "3 days ago");
});

test("the address picks the book, and an unknown address falls back to the first book", () => {
  const hass = fakeHass(SHELF);
  assert.equal(
    model(hass, {}, { hash: "sensor.demo_card_paused", now: NOW }).book.entity_id,
    "sensor.demo_card_paused"
  );
  assert.equal(model(hass, {}, { hash: "sensor.gone", now: NOW }).book.entity_id, "sensor.demo_card_pickup");
});

test("a book that appears later is listed without a new layout", () => {
  const hass = fakeHass(SHELF);
  const before = JSON.stringify(PARTS.list(model(hass, {}, { now: NOW })));
  const fresh = book("fresh", "waiting", { position: 3, queue_length: 4 });
  hass.entities[fresh.entity_id] = {
    entity_id: fresh.entity_id,
    platform: "polaris_powerpac",
    translation_key: "book_status",
    device_id: "d1",
  };
  hass.states[fresh.entity_id] = fresh;
  const after = JSON.stringify(PARTS.list(model(hass, {}, { now: NOW })));
  assert.ok(!before.includes("sensor.demo_card_fresh"));
  assert.ok(after.includes("sensor.demo_card_fresh"));
});

test("the cover caption is plain words, without emojis", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const by = (id) => m.books.find((b) => b.entity_id === `sensor.demo_card_${id}`);
  assert.equal(caption(m, by("late")), "Late Dec 18");
  assert.equal(caption(m, by("soon")), "Due Dec 22");
  assert.equal(caption(m, by("pickup")), "Pick up by Dec 27");
  assert.equal(caption(m, by("moving")), "On its way ~Dec 23");
  assert.equal(caption(m, by("first")), "#1 ~Dec 30");
  assert.equal(caption(m, by("paused")), "Paused");
  for (const b of m.books) assert.doesNotMatch(caption(m, b), /\p{Extended_Pictographic}/u);
});

test("the list marks the selected book and shows short dates with its emoji prefixes", () => {
  const m = model(fakeHass(SHELF), {}, { hash: "sensor.demo_card_soon", now: NOW });
  const [card] = PARTS.list(m);
  const row = (id) => card.entities.find((r) => r.entity === `sensor.demo_card_${id}`);
  assert.equal(row("soon").type, "custom:polaris-powerpac-list-row");
  assert.equal(row("soon").name, "▶ soon");
  assert.deepEqual(
    ["soon", "later", "late", "pickup", "moving", "first", "second", "paused"].map((id) => row(id).text),
    ["⚠️ Dec 22", "Jan 10", "⚠️ Dec 18", "📬 by Dec 27", "~Dec 23", "~Dec 30", "#2", "⏸ requested Dec 6"]
  );
  assert.deepEqual(row("soon").tap_action, { action: "navigate", navigation_path: "#sensor.demo_card_soon" });
  assert.deepEqual(row("soon").hold_action, { action: "more-info" });
});

test("next due names its first book, marks more, and shows no icon", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const [line] = PARTS.next(m, { sensor: "next_due_date", color: "amber" });
  assert.equal(line.primary, "soon +");
  assert.equal(line.icon, "");
});

test("nothing needs attention when no book is ready or due within three days", () => {
  const m = model(fakeHass([SHELF[0]]), {}, { now: NOW });
  const [line] = PARTS.attention(m);
  assert.equal(line.primary, "Nothing needs you");
  assert.equal(line.secondary, "Next due Sun Jan 10 · in 20 days");
});

test("the journey marks where a request is and what lies ahead", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const ready = book("r", "ready", {
    estimated_ready: null,
    timeline: [
      { on: "2026-12-01", kind: "requested" },
      { on: "2026-12-10", kind: "status", status: "pending" },
      { on: "2026-12-12", kind: "status", status: "in_transit" },
      { on: "2026-12-14", kind: "ready" },
    ],
  });
  const kinds = track(m, ready).map((s) => `${s.label}:${s.kind}`);
  assert.deepEqual(kinds, [
    "Requested:done",
    "Copy found:done",
    "On its way:done",
    "Ready:current",
    "Checked out:ahead",
    "Due:ahead",
    "Returned:ahead",
  ]);
});

test("a cancelled request ends its journey where it stopped", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const cancelled = book("c", "cancelled", {
    timeline: [
      { on: "2026-12-01", kind: "requested" },
      { on: "2026-12-05", kind: "request_ended", text: "Request cancelled, by you" },
    ],
  });
  const stages = track(m, cancelled);
  assert.deepEqual(
    stages.map((s) => [s.label, s.kind]),
    [
      ["Requested", "done"],
      ["Request cancelled", "ended"],
    ]
  );
});

test("a book borrowed without a request skips the request stages and is late when overdue", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const late = book("l", "overdue", { checkout_date: "2026-11-24", due_date: "2026-12-18" });
  const stages = track(m, late);
  assert.deepEqual(
    stages.map((s) => s.kind),
    ["skipped", "skipped", "skipped", "skipped", "done", "current", "ahead"]
  );
  assert.equal(stages[5].color, "red");
});

test("the view is laid out from the card's own sensors", () => {
  const view = generateView({}, fakeHass(SHELF));
  assert.equal(view.type, "sections");
  assert.equal(view.max_columns, 3);
  const tiles = view.sections[1].cards.filter((c) => c.type === "tile").map((c) => c.entity);
  assert.deepEqual(tiles, [
    "sensor.demo_card_checked_out",
    "sensor.demo_card_requests_waiting",
    "sensor.demo_card_requests_ready",
    "sensor.demo_card_overdue",
  ]);
  const parts = JSON.stringify(view).match(/"part":"\w+"/g);
  assert.deepEqual(parts, [
    '"part":"attention"',
    '"part":"next"',
    '"part":"next"',
    '"part":"track"',
    '"part":"list"',
    '"part":"pane"',
    '"part":"coming"',
  ]);
  assert.ok(!JSON.stringify(view).includes("mushroom"));
});

test("without a library card the view says so", () => {
  const view = generateView({}, { entities: {}, states: {}, devices: {}, config: { time_zone: "UTC" } });
  assert.match(view.cards[0].content, /No Polaris PowerPAC library card/);
});

test("the dashboard strategy gives one tab per library card", () => {
  const one = generateDashboard({}, fakeHass(SHELF));
  assert.deepEqual(one.views, [
    {
      title: "Books",
      path: "books",
      icon: "mdi:bookshelf",
      strategy: { type: "custom:polaris-powerpac", device_id: "d1" },
    },
  ]);
  const hass = fakeHass(SHELF);
  hass.entities["sensor.other_card_checked_out"] = {
    entity_id: "sensor.other_card_checked_out",
    platform: "polaris_powerpac",
    translation_key: "checked_out",
    device_id: "d2",
  };
  const two = generateDashboard({}, hass);
  assert.deepEqual(
    two.views.map((v) => [v.title, v.path, v.strategy.device_id]),
    [
      ["Demo card", "books", "d1"],
      ["Other card", "card-2", "d2"],
    ]
  );
});

test("the dashboard strategy without a library card says so", () => {
  const { views } = generateDashboard({}, { entities: {}, states: {}, devices: {}, config: { time_zone: "UTC" } });
  assert.match(views[0].cards[0].content, /No Polaris PowerPAC library card/);
});

// The vertical journey's Markdown, and the connector drawn beside a stage's date and note.
const journeyOf = (m) => PARTS.pane(m)[1].cards.at(-1).content;
const DASHED = '<font color="#bdbdbd">&nbsp;&nbsp;&nbsp;┆</font>';
const GAP = "&nbsp;&nbsp;&nbsp;&#8202;";

test("the journey underlines the current stage and puts its date on the next line", () => {
  const ready = book("r", "ready", {
    entity_picture: "/cover.jpg",
    timeline: [
      { on: "2026-12-01", kind: "requested" },
      { on: "2026-12-14", kind: "ready" },
    ],
  });
  const m = model(fakeHass([ready]), {}, { hash: ready.entity_id, now: NOW });
  const journey = journeyOf(m);
  assert.ok(journey.includes(`<font color="#4caf50"><u>**Ready**</u></font>\n${DASHED}${GAP}Dec 14\n`));
  assert.doesNotMatch(journey, /●/);
});

test("each journey stage shows its name, date and note on lines of their own", () => {
  const borrowed = book("b", "checked_out", {
    entity_picture: "/cover.jpg",
    checkout_date: "2026-12-20",
    due_date: "2027-01-03",
    can_renew: true,
    renewals_left: 2,
    timeline: [{ on: "2026-12-20", kind: "checked_out" }],
  });
  const m = model(fakeHass([borrowed]), {}, { hash: borrowed.entity_id, now: NOW });
  const due = track(m, borrowed).find((s) => s.label === "Due");
  assert.deepEqual([due.kind, due.date, due.note], ["ahead", "Jan 3", "2 renewals left"]);
  const markdown = journeyOf(m);
  const pad = DASHED + GAP;
  assert.ok(
    markdown.includes(
      `<font color="#9e9e9e">*Due*</font>\n${pad}<font color="#9e9e9e">*Jan 3*</font>\n${pad}<font color="#9e9e9e">*2 renewals left*</font>`
    )
  );
  assert.ok(markdown.includes(`<u>**Checked out**</u></font>\n${pad}Dec 20\n`));
});

test("the journey's line is solid down to where the book is now and dashed after it", () => {
  const connectors = (b) => {
    const m = model(fakeHass([b]), {}, { hash: b.entity_id, now: NOW });
    return journeyOf(m)
      .split("\n")
      .filter((l) => /^<font color="#bdbdbd">(&nbsp;){3}[│┆]<\/font>$/.test(l))
      .map((l) => (l.includes("│") ? "solid" : "dashed"));
  };
  const offTheShelf = book("s", "checked_out", {
    entity_picture: "/cover.jpg",
    checkout_date: "2026-12-20",
    due_date: "2027-01-03",
    timeline: [{ on: "2026-12-20", kind: "checked_out" }],
  });
  assert.deepEqual(connectors(offTheShelf), ["solid", "solid", "solid", "solid", "dashed", "dashed"]);
  const returned = book("t", "returned", {
    entity_picture: "/cover.jpg",
    checkout_date: "2026-12-01",
    due_date: "2026-12-15",
    returned_on: "2026-12-10",
    timeline: [
      { on: "2026-12-01", kind: "checked_out" },
      { on: "2026-12-10", kind: "returned" },
    ],
  });
  assert.deepEqual(connectors(returned), ["solid", "solid", "solid", "solid", "solid", "solid"]);
});

test("with list: tiles the two lists are tile cards with a status line and the long date on the right", () => {
  const m = model(fakeHass(SHELF), {}, { hash: "sensor.demo_card_soon", now: NOW });
  const cards = PARTS.list(m, { list: "tiles" });
  assert.deepEqual(
    cards.filter((c) => c.type === "heading").map((c) => c.heading),
    ["At home and ready", "On the way"]
  );
  const tile = (id) => cards.find((c) => c.entity === `sensor.demo_card_${id}`);
  assert.equal(tile("soon").type, "custom:polaris-powerpac-row");
  assert.deepEqual(
    ["pickup", "late", "soon", "later", "moving", "first", "paused"].map((id) => tile(id).badge_color),
    ["green", "red", "amber", "blue", "cyan", "purple", "grey"]
  );
  assert.deepEqual(
    ["pickup", "late", "soon", "later", "moving", "first", "second", "paused"].map((id) => [
      tile(id).secondary,
      tile(id).end,
    ]),
    [
      ["Ready for pickup", "📬 by December 27, 2026"],
      ["Overdue · can’t renew", "⚠️ December 18, 2026"],
      ["Checked out · 1 renewal left", "⚠️ December 22, 2026"],
      ["Checked out · 2 renewals left", "January 10, 2027"],
      ["On its way", "~December 23, 2026"],
      ["Waiting in line · #1 of 4", "~December 30, 2026"],
      ["Waiting in line · #2 of 4", "requested"],
      ["Paused", "⏸ requested December 6, 2026"],
    ]
  );
  assert.equal(tile("soon").primary, "▶ soon");
  assert.deepEqual(tile("soon").tap_action, { action: "navigate", navigation_path: "#sensor.demo_card_soon" });
  const view = generateView({ list: "tiles" }, fakeHass(SHELF));
  assert.ok(
    JSON.stringify(view).includes('"part":"list","device_id":"d1","grid_options":{"columns":"full"},"list":"tiles"')
  );
});

test("with list: shelf the books are covers on two shelves that select the book", () => {
  const covered = SHELF.map((b) => ({ ...b, attributes: { ...b.attributes, entity_picture: `/c/${b.entity_id}` } }));
  covered[0] = SHELF[0]; // "later" has no cover
  const m = model(fakeHass(covered), {}, { hash: "sensor.demo_card_soon", now: NOW });
  const cards = PARTS.list(m, { list: "shelf" });
  assert.deepEqual(
    cards.filter((c) => c.type === "heading").map((c) => c.heading),
    ["At home and ready", "On the way"]
  );
  const [home, way] = cards.filter((c) => c.type === "grid");
  assert.equal(home.columns, 5);
  const cover = (id) => [...home.cards, ...way.cards].find((c) => c.entity === `sensor.demo_card_${id}`);
  assert.deepEqual(
    home.cards.map((c) => c.entity.replace("sensor.demo_card_", "")),
    ["pickup", "late", "soon", "later"]
  );
  assert.deepEqual(
    way.cards.map((c) => c.entity.replace("sensor.demo_card_", "")),
    ["moving", "first", "second", "paused"]
  );
  assert.equal(cover("soon").type, "custom:polaris-powerpac-cover");
  assert.equal(cover("soon").image, "/c/sensor.demo_card_soon");
  assert.deepEqual(
    ["soon", "pickup", "late", "moving", "first", "second", "paused"].map((id) => cover(id).caption),
    ["Dec 22", "Dec 27", "Dec 18", "~Dec 23", "~Dec 30", "#2", "Paused"]
  );
  assert.deepEqual(cover("soon").tap_action, { action: "navigate", navigation_path: "#sensor.demo_card_soon" });
  assert.deepEqual(cover("soon").hold_action, { action: "more-info" });
  assert.equal(cover("later").type, "custom:polaris-powerpac-row"); // no cover: its stage icon instead
  assert.equal(cover("later").secondary, "Jan 10");
});

test("list: takes several layouts, shown one after the other", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const both = PARTS.list(m, { list: ["shelf", "tiles"] });
  const types = both.map((c) => c.type);
  assert.deepEqual(
    both.filter((c) => c.type === "heading").map((c) => c.heading),
    ["At home and ready", "On the way", "At home and ready", "On the way"]
  );
  assert.ok(types.indexOf("grid") < types.indexOf("custom:polaris-powerpac-row")); // covers first, then tiles
  assert.equal(PARTS.list(m, { list: ["rows"] })[0].type, "entities");
  const view = generateView({ list: ["shelf", "tiles"] }, fakeHass(SHELF));
  assert.ok(JSON.stringify(view).includes('"list":["shelf","tiles"]'));
});

test("shelf: below_detail puts the shelf in a card of its own under the book detail", () => {
  const parts = (view) => view.sections.map((s) => s.cards.filter((c) => c.part).map((c) => c.part));
  const view = generateView({ list: "tiles", shelf: "below_detail" }, fakeHass(SHELF));
  const sections = parts(view);
  assert.ok(sections.some((p) => p.join() === "pane,shelf"));
  assert.ok(sections.some((p) => p.join() === "list"));
  assert.ok(
    !parts(generateView({}, fakeHass(SHELF)))
      .flat()
      .includes("shelf")
  );
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  assert.deepEqual(
    PARTS.shelf(m)
      .filter((c) => c.type === "heading")
      .map((c) => c.heading),
    ["At home and ready", "On the way"]
  );
});

test("the summary part finds the card's count and next sensors itself", () => {
  const m = model(fakeHass(SHELF), {}, { now: NOW });
  const [counts, nexts] = PARTS.summary(m);
  assert.equal(counts.columns, 2);
  assert.equal(PARTS.summary(m, { columns: 4 })[0].columns, 4);
  assert.deepEqual(
    counts.cards.map((c) => [c.entity, c.name]),
    [
      ["sensor.demo_card_checked_out", "At home"],
      ["sensor.demo_card_requests_waiting", "On the way"],
      ["sensor.demo_card_requests_ready", "Ready to pick up"],
      ["sensor.demo_card_overdue", "Overdue"],
    ]
  );
  assert.deepEqual(
    nexts.cards.map((s) => [s.cards[0].heading, s.cards[0].badges[0].entity, s.cards[1].part, s.cards[1].sensor]),
    [
      ["Next due", "sensor.demo_card_next_due_date", "next", "next_due_date"],
      ["Next to arrive", "sensor.demo_card_next_estimated_ready_date", "next", "next_ready_estimate"],
    ]
  );
});

test("the reading and check parts find the card's sensors and its config entry", () => {
  const hass = fakeHass(SHELF);
  for (const [key, id] of [
    ["books_returned", "sensor.demo_card_books_returned"],
    ["on_time_percent", "sensor.demo_card_returned_on_time"],
    ["avg_kept_days", "sensor.demo_card_average_time_kept"],
    ["avg_wait_days", "sensor.demo_card_average_wait"],
    ["last_successful_check", "sensor.demo_card_last_successful_check"],
  ])
    hass.entities[id] = { entity_id: id, platform: "polaris_powerpac", translation_key: key, device_id: "d1" };
  hass.devices.d1.primary_config_entry = "entry1";
  const m = model(hass, {}, { now: NOW });
  const [heading, tiles, graph] = PARTS.reading(m);
  assert.equal(heading.heading, "My reading");
  assert.deepEqual(
    tiles.cards.map((c) => c.name),
    ["Books returned", "Returned on time", "Average time kept", "Average wait"]
  );
  assert.deepEqual(
    graph.entities.map((e) => e.entity),
    ["sensor.demo_card_checked_out", "sensor.demo_card_requests_waiting"]
  );
  const [, tile] = PARTS.check(m);
  assert.equal(tile.entity, "sensor.demo_card_last_successful_check");
  assert.deepEqual(tile.tap_action.data, { config_entry_id: "entry1" });
  assert.equal(tile.tap_action.perform_action, "polaris_powerpac.refresh_data");
});

test("the counts come from the sensors, never the To-do list sharing their key, in either order", () => {
  const last = fakeHass(SHELF); // the To-do list is registered after the sensor
  assert.equal(model(last, {}, { now: NOW }).summary.checked_out, "sensor.demo_card_checked_out");
  const first = fakeHass(SHELF);
  first.entities = { "todo.demo_card_checked_out": first.entities["todo.demo_card_checked_out"], ...first.entities };
  const tile = generateView({}, first).sections[1].cards.find((c) => c.type === "tile" && c.name === "At home");
  assert.equal(tile.entity, "sensor.demo_card_checked_out");
  assert.equal(model(first, {}, { now: NOW }).summary.checked_out, "sensor.demo_card_checked_out");
});

test("the dashboard strategy passes its layout options on to every tab", () => {
  const { views } = generateDashboard({ list: "tiles", shelf: "below_detail" }, fakeHass(SHELF));
  assert.deepEqual(views[0].strategy, {
    type: "custom:polaris-powerpac",
    device_id: "d1",
    list: "tiles",
    shelf: "below_detail",
  });
});

test("shelf: above_detail puts the shelf over the book detail, where the detail's height cannot move it", () => {
  const view = generateView({ shelf: "above_detail" }, fakeHass(SHELF));
  const parts = view.sections.map((s) =>
    s.cards
      .filter((c) => c.part)
      .map((c) => c.part)
      .join()
  );
  assert.ok(parts.includes("shelf,pane"));
  assert.ok(!parts.includes("shelf,pane,shelf"));
});
