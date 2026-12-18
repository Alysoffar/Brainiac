/**
 * Application bootstrap: coordinates BOTH the 3D Star System view (Three.js)
 * AND the formal 2D Architecture Blueprint view (Cytoscape + ELK), sharing
 * `parser.js`, drag-and-drop JSON loading, and `inspector.js`.
 */

import { parseBrainiacArtifact } from "./data/parser.js";
import { computeOrbitalLayout, evaluateOrbitalPositions } from "./layout/orbitalLayout.js";
import { SceneManager } from "./scene/sceneManager.js";
import { buildSolarNodes } from "./scene/nodeFactory.js";
import { buildSolarEdges } from "./scene/edgeFactory.js";
import { BlueprintView } from "./blueprint/blueprintView.js";
import { BlueprintControls } from "./blueprint/blueprintControls.js";
import { InspectorDrawer } from "./ui/inspector.js";
import { HudControls, ViewSwitcher } from "./ui/controls.js";

const viewSwitcherEl = document.getElementById("view-switcher");
const viewport3dEl = document.getElementById("viewport");
const blueprintStageEl = document.getElementById("blueprint-stage");
const cyMountEl = document.getElementById("cy-blueprint");
const blueprintToolbarEl = document.getElementById("blueprint-toolbar");
const hudEl = document.getElementById("hud-controls");
const inspectorEl = document.getElementById("inspector-drawer");
const legend3dEl = document.getElementById("legend-bar");
const legend2dEl = document.getElementById("blueprint-legend");
const dropOverlayEl = document.getElementById("drop-overlay");
const toastEl = document.getElementById("toast-banner");

const sceneManager = new SceneManager(viewport3dEl);

let activeView = "3d"; // "3d" | "2d"
let currentGraph = null;
let currentLayout = null;
let currentNodes = null;
let currentEdges = null;
let latestFrameState = null;
let selectedAgentId = null;

let orbitalTime = 0;
let wallTime = 0;
let lastPerfNow = performance.now();
let toastTimer = null;

function showToast(message, isError = false) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.classList.toggle("error", isError);
  toastEl.classList.remove("hidden");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.add("hidden"), 3400);
}

const inspector = new InspectorDrawer(inspectorEl, {
  onSelectAgent(agentId) {
    selectAndFocusAgent(agentId);
  },
  onClose() {
    selectedAgentId = null;
    currentNodes?.setSelectedAgent(null);
    blueprintView.selectAgent(null);
  },
});

const blueprintView = new BlueprintView(cyMountEl, {
  onSelectAgent(agentId) {
    selectAndFocusAgent(agentId, null, { fromBlueprint: true });
  },
  onClearSelection() {
    selectedAgentId = null;
    currentNodes?.setSelectedAgent(null);
    inspector.hide();
  },
});

const blueprintControls = new BlueprintControls(blueprintToolbarEl, {
  onLayerChange({ delegations, traps }) {
    blueprintView.setLayerVisibility({ delegations, traps });
  },
  onThemeChange(theme) {
    blueprintStageEl.classList.toggle("paper-light", theme === "light");
    blueprintStageEl.classList.toggle("paper-dark", theme === "dark");
    syncBodyThemeClass();
    blueprintView.setTheme(theme);
  },
  onFit() {
    blueprintView.fit();
  },
  onExportPng() {
    const ok = blueprintView.exportPng2x(currentGraph?.organizationName ?? "organization");
    if (ok) {
      showToast("Exported 2x Retina Architecture Blueprint PNG");
    }
  },
});

const hud = new HudControls(hudEl, {
  onFileSelected(file) {
    loadFromFile(file);
  },
  onResetCamera() {
    if (activeView === "3d") {
      sceneManager.resetCamera();
    } else {
      blueprintView.fit();
    }
  },
  onSelectDiscoveredArtifact(artifactId) {
    loadDiscoveredArtifact(artifactId);
  },
  onToggleChange(key, value, allState) {
    applyVisibilityState3d(allState);
    if (key === "paused") {
      showToast(value ? "Orbital motion paused" : "Orbital motion resumed");
    }
  },
});

// eslint-disable-next-line no-unused-vars
const viewSwitcher = new ViewSwitcher(viewSwitcherEl, {
  initialMode: "3d",
  onChange(nextMode) {
    switchViewMode(nextMode);
  },
});

function syncBodyThemeClass() {
  const isLight2d = activeView === "2d" && blueprintControls.state.theme === "light";
  document.body.classList.toggle("view-2d-light", isLight2d);
}

function switchViewMode(mode) {
  if (mode !== "3d" && mode !== "2d") return;
  activeView = mode;
  const is3d = mode === "3d";

  viewport3dEl.classList.toggle("hidden", !is3d);
  legend3dEl.classList.toggle("hidden", !is3d);

  blueprintStageEl.classList.toggle("hidden", is3d);
  blueprintToolbarEl.classList.toggle("hidden", is3d);
  legend2dEl.classList.toggle("hidden", is3d);

  hud.setViewMode(mode);
  syncBodyThemeClass();
  blueprintView.setActive(!is3d);

  if (!is3d && selectedAgentId) {
    blueprintView.selectAgent(selectedAgentId);
  }
  if (is3d) {
    // Prevent delta-time jump when resuming WebGL render loop
    lastPerfNow = performance.now();
    if (selectedAgentId) {
      currentNodes?.setSelectedAgent(selectedAgentId);
    }
  }
}

function applyVisibilityState3d(state) {
  if (!currentNodes || !currentEdges) return;
  currentEdges.setOrbitsVisible(state.orbits);
  currentEdges.setDelegationsVisible(state.delegations);
  currentNodes.setToolsVisible(state.tools);
  currentEdges.setHolonsVisible(state.holons);
  currentNodes.setLabelsVisible(state.labels);
  currentEdges.setLabelsVisible(state.labels && state.holons);
}

function selectAndFocusAgent(agentId, highlightedToolId = null, opts = {}) {
  if (!currentGraph) return;
  const agent = currentGraph.agentsById.get(agentId);
  if (!agent) return;

  selectedAgentId = agentId;
  currentNodes?.setSelectedAgent(agentId);
  if (!opts.fromBlueprint) {
    blueprintView.selectAgent(agentId);
  }
  inspector.show(agent, currentGraph, highlightedToolId);

  if (activeView === "3d" && currentNodes) {
    const pos = latestFrameState?.agentPositions.get(agentId);
    if (pos) {
      const dist = agent.tier === "tier_1_coordinator" ? 26 : 16;
      sceneManager.focusPosition(pos, dist);
    }
  }
}

function mountArtifactJson(rawJson, label = "JSON") {
  const graph = parseBrainiacArtifact(rawJson);
  const layout = computeOrbitalLayout(graph);

  // 1. Rebuild 3D Star System
  sceneManager.clearWorld();
  selectedAgentId = null;
  inspector.hide();

  const edges = buildSolarEdges(graph, layout);
  const nodes = buildSolarNodes(graph, layout);

  sceneManager.worldRoot.add(edges.rootGroup);
  sceneManager.worldRoot.add(nodes.rootGroup);

  currentGraph = graph;
  currentLayout = layout;
  currentNodes = nodes;
  currentEdges = edges;

  applyVisibilityState3d(hud.state);
  hud.updateGraph(graph);

  sceneManager.setPickables(nodes.pickableMeshes, (picked) => {
    if (!picked) {
      selectedAgentId = null;
      nodes.setSelectedAgent(null);
      blueprintView.selectAgent(null);
      inspector.hide();
      return;
    }
    if (picked.kind === "agent") {
      selectAndFocusAgent(picked.agentId);
    } else if (picked.kind === "tool") {
      selectAndFocusAgent(picked.agentId, picked.toolId);
    }
  });

  latestFrameState = evaluateOrbitalPositions(layout, orbitalTime);
  nodes.update(latestFrameState, wallTime);
  edges.update(latestFrameState, wallTime);
  sceneManager.resetCamera();

  // 2. Rebuild 2D Architecture Blueprint (stays 100% synced)
  blueprintView.mountGraph(graph);

  showToast(`Loaded ${graph.organizationName} (${graph.agents.length} agents) from ${label}`);
}

async function loadFromFile(file) {
  try {
    const text = await file.text();
    const json = JSON.parse(text);
    mountArtifactJson(json, file.name);
  } catch (err) {
    showToast(`Failed to load ${file.name}: ${err.message}`, true);
  }
}

async function loadDiscoveredArtifact(artifactId) {
  try {
    const res = await fetch(`/api/artifact?id=${encodeURIComponent(artifactId)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const payload = await res.json();
    hud.selectedArtifactId = payload.meta.id;
    mountArtifactJson(payload.data, payload.meta.label);
  } catch (err) {
    showToast(`Could not fetch workspace artifact: ${err.message}`, true);
  }
}

async function bootstrapDefaultArtifacts() {
  try {
    const res = await fetch("/api/artifacts");
    if (!res.ok) return;
    const { artifacts } = await res.json();
    if (Array.isArray(artifacts) && artifacts.length > 0) {
      hud.setArtifactsList(artifacts, artifacts[0].id);
      await loadDiscoveredArtifact(artifacts[0].id);
    }
  } catch {
    // Running standalone without serve.py — drag-and-drop still works
  }
}

function wireDragAndDrop() {
  let dragDepth = 0;

  window.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth += 1;
    dropOverlayEl?.classList.remove("hidden");
  });

  window.addEventListener("dragover", (e) => {
    e.preventDefault();
  });

  window.addEventListener("dragleave", (e) => {
    e.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) dropOverlayEl?.classList.add("hidden");
  });

  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    dropOverlayEl?.classList.add("hidden");
    const file = e.dataTransfer?.files?.[0];
    if (file) loadFromFile(file);
  });
}

function animate(now) {
  requestAnimationFrame(animate);

  // Zero wasted WebGL GPU cycles while viewing the 2D Architecture Blueprint!
  if (activeView !== "3d") {
    return;
  }

  const dt = Math.min(0.05, (now - lastPerfNow) / 1000);
  lastPerfNow = now;
  wallTime += dt;

  if (!hud.state.paused) {
    orbitalTime += dt;
  }

  if (currentLayout && currentNodes && currentEdges) {
    latestFrameState = evaluateOrbitalPositions(currentLayout, orbitalTime);
    currentNodes.update(latestFrameState, wallTime);
    currentEdges.update(latestFrameState, wallTime);
  }

  sceneManager.render(dt);
}

wireDragAndDrop();
bootstrapDefaultArtifacts();
requestAnimationFrame(animate);
