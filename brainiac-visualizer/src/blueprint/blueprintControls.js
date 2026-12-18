/**
 * Compact floating toolbar for the 2D Architecture Blueprint mode:
 *  - Toggles: `Delegation Arrows`, `Workflow Traps`, `Light / Dark Paper`
 *  - Actions: `Fit to Screen`, `Export PNG (2x)` (`<org_slug>_architecture_blueprint.png`)
 */

export class BlueprintControls {
  constructor(toolbarEl, callbacks) {
    this.toolbarEl = toolbarEl;
    this.callbacks = callbacks;
    this.state = {
      delegations: true,
      traps: true,
      theme: "light", // "light" | "dark"
    };
    this._render();
  }

  _render() {
    const isDark = this.state.theme === "dark";
    const paperBtnLabel = isDark ? "☀ Light Paper" : "☾ Dark Paper";

    this.toolbarEl.innerHTML = `
      <label class="bp-toggle" title="Toggle Tier 1 -> Tier 2 -> Tier 3 delegation arrows">
        <input type="checkbox" id="bp-toggle-delegations" ${this.state.delegations ? "checked" : ""} />
        <span>Delegation Arrows</span>
      </label>

      <label class="bp-toggle" title="Toggle DHMT trap_lookup transitions between holons">
        <input type="checkbox" id="bp-toggle-traps" ${this.state.traps ? "checked" : ""} />
        <span>Workflow Traps</span>
      </label>

      <div class="bp-divider"></div>

      <button class="bp-btn" id="bp-theme-btn" title="Switch between Light and Dark drafting paper">
        ${paperBtnLabel}
      </button>

      <button class="bp-btn" id="bp-fit-btn" title="Fit entire architecture diagram to viewport">
        Fit to Screen
      </button>

      <button class="bp-btn export" id="bp-export-btn" title="Download uncropped 2x Retina PNG for reports & slides">
        Export PNG (2x)
      </button>
    `;

    this.toolbarEl
      .querySelector("#bp-toggle-delegations")
      ?.addEventListener("change", (e) => {
        this.state.delegations = Boolean(e.target.checked);
        this.callbacks.onLayerChange?.({
          delegations: this.state.delegations,
          traps: this.state.traps,
        });
      });

    this.toolbarEl
      .querySelector("#bp-toggle-traps")
      ?.addEventListener("change", (e) => {
        this.state.traps = Boolean(e.target.checked);
        this.callbacks.onLayerChange?.({
          delegations: this.state.delegations,
          traps: this.state.traps,
        });
      });

    this.toolbarEl
      .querySelector("#bp-theme-btn")
      ?.addEventListener("click", () => {
        this.state.theme = this.state.theme === "light" ? "dark" : "light";
        this._render();
        this.callbacks.onThemeChange?.(this.state.theme);
      });

    this.toolbarEl
      .querySelector("#bp-fit-btn")
      ?.addEventListener("click", () => {
        this.callbacks.onFit?.();
      });

    this.toolbarEl
      .querySelector("#bp-export-btn")
      ?.addEventListener("click", () => {
        this.callbacks.onExportPng?.();
      });
  }
}
