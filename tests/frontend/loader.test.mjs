// Tests for the loader every page gets: it names the strategies and the books card without loading the rest.
import assert from "node:assert/strict";
import { test } from "node:test";

const defined = new Map();
globalThis.HTMLElement = class {};
globalThis.customElements = { get: (name) => defined.get(name), define: (name, cls) => defined.set(name, cls) };
globalThis.window = globalThis;
await import("../../custom_components/polaris_powerpac/frontend/polaris-powerpac-strategy.js");

test("the loader names both strategies and the books card", () => {
  assert.deepEqual(
    [...defined.keys()],
    ["ll-strategy-dashboard-polaris-powerpac", "ll-strategy-view-polaris-powerpac", "polaris-powerpac-section"]
  );
  assert.deepEqual(
    window.customCards.map((c) => [c.type, c.name]),
    [["polaris-powerpac-section", "Polaris PowerPAC books"]]
  );
});

test("the books card offers the shelf in the card picker and refuses an unknown part", () => {
  const Card = defined.get("polaris-powerpac-section");
  assert.deepEqual(Card.getStubConfig(), { part: "shelf" });
  assert.throws(() => new Card().setConfig({ part: "bookcase" }), /part must be one of/);
});
