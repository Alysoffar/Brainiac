/**
 * Top-Bar View Switcher (`[ 3D Star System ] | [ 2D Blueprint ]`) +
 * Top-Left Glassmorphism HUD shared across 3D and 2D views.
 */

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export class ViewSwitcher {
  constructor(mountEl, { initialMode = "3d", onChange }) {
    this.mountEl = mountEl;
    this.mode = initialMode;
    this.onChange = onChange;
    this._render();
  }

  setMode(mode, notify = false) {
    if (mode !== "3d" && mode !== "2d") return;
    if (this.mode === mode) return;
    this.mode = mode;
    this._render();
    if (notify && this.onChange) this.onChange(this.mode);
  }

  _render() {
    if (!this.mountEl) return;
    this.mountEl.innerHTML = `
      <button
        type="button"
        class="view-tab-btn ${this.mode === "3d" ? "active" : ""}"
        data-view-mode="3d"
      >
        3D Star System
      </button>
      <button
        type="button"
        class="view-tab-btn ${this.mode === "2d" ? "active" : ""}"
        data-view-mode="2d"
      >
        2D Blueprint
      </button>
    `;

    this.mountEl.querySelectorAll("[data-view-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextMode = btn.getAttribute("data-view-mode");
        if (nextMode && nextMode !== this.mode) {
          this.mode = nextMode;
          this._render();
          this.onChange?.(this.mode);
        }
      });
    });
  }
}

export class HudControls {
  constructor(containerEl, callbacks) {
    this.containerEl = containerEl;
    this.callbacks = callbacks;
    this.viewMode = "3d";
    this.currentGraph = null;
    this.state = {
      orbits: true,
      delegations: true,
      tools: true,
      holons: true,
      labels: true,
      paused: false,
    };
    this.discoveredArtifacts = [];
    this.selectedArtifactId = "";
    this._render();
  }

  setArtifactsList(items, activeId = "") {
    this.discoveredArtifacts = items;
    this.selectedArtifactId = activeId;
  }

  setViewMode(mode) {
    this.viewMode = mode;
    this._render();
  }

  updateGraph(graph) {
    this.currentGraph = graph;
    this._render();
  }

  _render() {
    const graph = this.currentGraph;
    const orgName = graph ? graph.organizationName : "Awaiting Brainiac Artifact…";
    const signature = graph ? `sig: ${graph.manifestSignature}` : "Drop or load JSON to begin";
    const isLive = graph?.sourceKind === "spawned_snapshot";
    const pillText = !graph
      ? "IDLE"
      : isLive
        ? "SPAWNED SNAPSHOT"
        : "CONTRACT PREVIEW";
    const pillClass = isLive ? "source-pill" : "source-pill preview";

    const m = graph?.metrics;
    const spawnLatency =
      m?.spawnMs != null ? `${m.spawnMs.toFixed(2)}ms` : "n/a";
    const totalLatency =
      m?.totalMs != null ? `${m.totalMs.toFixed(2)}ms` : "n/a";

    const selectorHtml =
      this.discoveredArtifacts.length > 0
        ? `<select id="hud-artifact-select" class="artifact-select" title="Switch discovered workspace artifact">
            ${this.discoveredArtifacts
              .map(
                (item) =>
                  `<option value="${escapeHtml(item.id)}" ${
                    item.id === this.selectedArtifactId ? "selected" : ""
                  }>${escapeHtml(item.label)}</option>`
              )
              .join("")}
          </select>`
        : "";

    const is3d = this.viewMode === "3d";
    const resetBtnLabel = is3d ? "Reset Camera" : "Fit Blueprint";

    const layersSectionHtml = is3d
      ? `
        <div class="hud-section-label">Solar Layers & Motion</div>
        <div class="toggle-list">
          <label class="toggle-item">
            <input type="checkbox" data-toggle="orbits" ${this.state.orbits ? "checked" : ""} />
            <span>Orbits</span>
          </label>
          <label class="toggle-item">
            <input type="checkbox" data-toggle="delegations" ${this.state.delegations ? "checked" : ""} />
            <span>Delegations</span>
          </label>
          <label class="toggle-item">
            <input type="checkbox" data-toggle="tools" ${this.state.tools ? "checked" : ""} />
            <span>Tool Moons</span>
          </label>
          <label class="toggle-item">
            <input type="checkbox" data-toggle="holons" ${this.state.holons ? "checked" : ""} />
            <span>Holons & Traps</span>
          </label>
          <label class="toggle-item">
            <input type="checkbox" data-toggle="labels" ${this.state.labels ? "checked" : ""} />
            <span>Labels</span>
          </label>
          <label class="toggle-item">
            <input type="checkbox" data-toggle="paused" ${this.state.paused ? "checked" : ""} />
            <span>Pause Motion</span>
          </label>
        </div>
        <div class="drop-hint">Click any planet or moon to inspect · Drag & drop any JSON file</div>
      `
      : `
        <div class="drop-hint">Click any schematic card to inspect · Use bottom bar to export 2x PNG</div>
      `;

    this.containerEl.innerHTML = `
      <div class="hud-brand">
        <span class="hud-eyebrow">Trusted Brainiac · Zone 4/5</span>
        <span class="${pillClass}">${pillText}</span>
      </div>
      <h1 class="hud-org-title">${escapeHtml(orgName)}</h1>
      <div class="hud-signature">${escapeHtml(signature)}</div>

      <div class="metrics-grid">
        <div class="metric-chip">
          <span class="metric-val">${m ? m.agentCount : "—"}</span>
          <span class="metric-lbl">${m ? `${m.coordinatorCount}C / ${m.workerCount}W` : "Agents"}</span>
        </div>
        <div class="metric-chip">
          <span class="metric-val">${m ? m.totalToolsBound : "—"}</span>
          <span class="metric-lbl">Tools Bound</span>
        </div>
        <div class="metric-chip">
          <span class="metric-val">${spawnLatency}</span>
          <span class="metric-lbl">Spawn (${totalLatency})</span>
        </div>
      </div>

      <div class="hud-section-label">Artifact Source</div>
      ${selectorHtml}
      <div class="hud-actions">
        <button class="btn primary" id="hud-load-btn">Load JSON…</button>
        <button class="btn" id="hud-reset-cam-btn">${resetBtnLabel}</button>
      </div>
      <input type="file" id="hud-file-input" accept=".json,application/json" hidden />

      ${layersSectionHtml}
    `;

    const fileInput = this.containerEl.querySelector("#hud-file-input");
    this.containerEl
      .querySelector("#hud-load-btn")
      ?.addEventListener("click", () => fileInput?.click());

    fileInput?.addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (file && this.callbacks.onFileSelected) {
        this.callbacks.onFileSelected(file);
      }
      e.target.value = "";
    });

    this.containerEl
      .querySelector("#hud-reset-cam-btn")
      ?.addEventListener("click", () => {
        this.callbacks.onResetCamera?.();
      });

    this.containerEl
      .querySelector("#hud-artifact-select")
      ?.addEventListener("change", (e) => {
        const id = e.target.value;
        this.selectedArtifactId = id;
        this.callbacks.onSelectDiscoveredArtifact?.(id);
      });

    this.containerEl.querySelectorAll("[data-toggle]").forEach((checkbox) => {
      checkbox.addEventListener("change", (e) => {
        const key = checkbox.getAttribute("data-toggle");
        if (!key) return;
        this.state[key] = Boolean(e.target.checked);
        this.callbacks.onToggleChange?.(key, this.state[key], { ...this.state });
      });
    });
  }
}
