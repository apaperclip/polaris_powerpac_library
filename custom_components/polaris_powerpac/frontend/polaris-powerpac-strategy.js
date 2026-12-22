// Loaded on every page: only names the strategies. The dashboard code loads when a dashboard or a view uses one.
const DASHBOARD = new URL(`./polaris-powerpac-dashboard.js${new URL(import.meta.url).search}`, import.meta.url).href;

const strategy = (generator) =>
  class extends HTMLElement {
    static async generate(config, hass) {
      return (await import(DASHBOARD))[generator](config, hass);
    }
  };

if (!customElements.get("ll-strategy-view-polaris-powerpac")) {
  customElements.define("ll-strategy-dashboard-polaris-powerpac", strategy("generateDashboard"));
  customElements.define("ll-strategy-view-polaris-powerpac", strategy("generateView"));
}
