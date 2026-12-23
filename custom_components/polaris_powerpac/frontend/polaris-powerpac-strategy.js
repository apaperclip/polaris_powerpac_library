// Loaded on every page: names the strategies and the books card. The dashboard code loads when one of them is used.
const DASHBOARD = new URL(`./polaris-powerpac-dashboard.js${new URL(import.meta.url).search}`, import.meta.url).href;
const PARTS = ["attention", "summary", "next", "list", "tiles", "shelf", "pane", "track", "coming", "reading", "check"];
let dashboard;
const load = () => (dashboard ||= import(DASHBOARD));

const strategy = (generator) =>
  class extends HTMLElement {
    static async generate(config, hass) {
      return (await load())[generator](config, hass);
    }
  };

// One part of the books view as a card of its own, e.g. `type: custom:polaris-powerpac-section` with `part: shelf`.
class PolarisPowerpacCard extends HTMLElement {
  static getStubConfig() {
    return { part: "shelf" };
  }

  setConfig(config) {
    if (!PARTS.includes(config.part)) throw new Error(`part must be one of: ${PARTS.join(", ")}`);
    this._config = config;
    load().then(() => {
      if (!this._card) {
        this._card = document.createElement("polaris-powerpac-section-impl");
        this.append(this._card);
      }
      this._card.setConfig(this._config);
      if (this._hass) this._card.hass = this._hass;
    });
  }

  set hass(hass) {
    this._hass = hass;
    if (this._card) this._card.hass = hass;
  }

  getCardSize() {
    return this._card ? this._card.getCardSize() : 3;
  }

  getGridOptions() {
    return { columns: "full" };
  }
}

if (!customElements.get("ll-strategy-view-polaris-powerpac")) {
  customElements.define("ll-strategy-dashboard-polaris-powerpac", strategy("generateDashboard"));
  customElements.define("ll-strategy-view-polaris-powerpac", strategy("generateView"));
  customElements.define("polaris-powerpac-section", PolarisPowerpacCard);
  (window.customCards ||= []).push({
    type: "polaris-powerpac-section",
    name: "Polaris PowerPAC books",
    description:
      "One part of the books view: shelf, tiles, list, pane, track, summary, coming, attention, next, reading or check.",
  });
}
