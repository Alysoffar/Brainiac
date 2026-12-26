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
let currentUnifiedIr = null;
let currentCompilation = null;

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
  toastTimer = setTimeout(() => toastEl.classList.add("hidden"), isError ? 12000 : 3400);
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
  onFilesSelected(files) {
    loadFromFiles(files);
  },
  onRegenerate() {
    regenerateCurrentCompilation();
  },
  onDeleteCompilation() {
    deleteCurrentCompilation();
  },
  onDeleteArtifact(artifact) {
    deleteDiscoveredArtifact(artifact);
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

function isRuntimeArtifact(json) {
  return Array.isArray(json?.agents)
    || (json?.agents_by_id && typeof json.agents_by_id === "object");
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) {
    const detail = result.detail;
    const summary = typeof detail === "string" ? detail : detail?.message;
    const errors = Array.isArray(detail?.errors)
      ? detail.errors.map((error, index) => `Attempt ${index + 1}: ${error}`).join("\n")
      : "";
    const message = [summary, errors].filter(Boolean).join("\n") || result.error || `HTTP ${response.status}`;
    throw new Error(message);
  }
  return result;
}

function setCurrentCompilation(unifiedIr, compiled, label) {
  const metadata = compiled.manifest?.metadata;
  const cacheKey = metadata?.cache_key ?? metadata?.phase1_contract_hash;
  if (!metadata?.organization_name || !cacheKey) {
    throw new Error("AI backend response is missing compilation identity metadata.");
  }

  currentUnifiedIr = unifiedIr;
  currentCompilation = {
    organizationName: metadata.organization_name,
    cacheKey,
    label,
  };
  hud.setHasGeneratedCompilation(true);
}

async function compileAndMount(unifiedIr, label, noCache = false) {
  hud.setPipelineStatus(
    noCache ? "Regenerating topology with AI…" : "Sending parsed IR to AI backend…"
  );
  const endpoint = noCache ? "/api/compile?no_cache=true" : "/api/compile";
  const compiled = await postJson(endpoint, unifiedIr);
  if (!compiled.runtime) {
    throw new Error("AI backend response did not contain a runtime artifact.");
  }

  hud.setPipelineStatus("Building 3D agent visualization…");
  mountArtifactJson(compiled.runtime, label);
  setCurrentCompilation(unifiedIr, compiled, label);
  if (compiled.metrics?.cache_hit) {
    showToast(`Loaded cached topology for ${compiled.runtime.organization_name}`);
  }
}

async function loadFromFiles(fileList) {
  const files = Array.from(fileList ?? []);
  const jsonFiles = files.filter((file) => file.name.toLowerCase().endsWith(".json"));
  const umlFiles = files.filter((file) => /\.(puml|uml)$/i.test(file.name));
  const unsupportedFiles = files.filter(
    (file) => !jsonFiles.includes(file) && !umlFiles.includes(file)
  );
  const label = files.map((file) => file.name).join(" + ");

  try {
    if (unsupportedFiles.length > 0) {
      throw new Error("Choose .json business data, .puml/.uml files, or one runtime JSON.");
    }
    if (jsonFiles.length > 1 || umlFiles.length > 1) {
      throw new Error("Choose at most one business JSON and one UML file per import.");
    }
    if (files.length === 0) return;

    const jsonFile = jsonFiles[0] ?? null;
    const umlFile = umlFiles[0] ?? null;
    let jsonData = null;
    if (jsonFile) {
      jsonData = JSON.parse(await jsonFile.text());
    }

    if (jsonData && isRuntimeArtifact(jsonData)) {
      if (umlFile || files.length > 1) {
        throw new Error("Runtime snapshot JSON files cannot be combined with UML or business JSON.");
      }
      mountArtifactJson(jsonData, jsonFile.name);
      currentUnifiedIr = null;
      currentCompilation = null;
      hud.setHasGeneratedCompilation(false);
      return;
    }

    hud.setPipelineStatus(
      umlFile && jsonFile
        ? "Parsing business JSON and UML together…"
        : umlFile
          ? "Parsing UML file…"
          : "Parsing business JSON…"
    );
    const { unifiedIr } = await postJson("/api/parse", {
      jsonFile: jsonFile ? { fileName: jsonFile.name, data: jsonData } : null,
      umlFile: umlFile ? { fileName: umlFile.name, text: await umlFile.text() } : null,
    });

    await compileAndMount(unifiedIr, label);
  } catch (err) {
    showToast(`Failed to load ${label || "selected files"}: ${err.message}`, true);
  } finally {
    hud.setPipelineStatus("");
  }
}

async function regenerateCurrentCompilation() {
  if (!currentUnifiedIr || !currentCompilation) return;
  try {
    await compileAndMount(currentUnifiedIr, currentCompilation.label, true);
  } catch (err) {
    showToast(`Could not regenerate topology: ${err.message}`, true);
  } finally {
    hud.setPipelineStatus("");
  }
}

async function deleteCurrentCompilation() {
  if (!currentCompilation) return;
  const { organizationName, cacheKey } = currentCompilation;
  const confirmed = window.confirm(
    `Permanently delete the saved manifest, cache entry, and matching runtime for ` +
      `${organizationName}? The current visualization will remain on screen.`
  );
  if (!confirmed) return;

  try {
    hud.setPipelineStatus("Deleting saved compilation…");
    const result = await postJson("/api/delete", { organizationName, cacheKey });
    currentUnifiedIr = null;
    currentCompilation = null;
    hud.setHasGeneratedCompilation(false);

    if (!result.manifest_deleted) {
      showToast("No saved manifest/cache entry was found; nothing was deleted.", true);
    } else if (result.runtime_deleted) {
      showToast("Deleted the saved manifest, cache entry, and runtime.");
    } else {
      showToast("Deleted the manifest and cache; a different or unreadable runtime was preserved.");
    }
  } catch (err) {
    showToast(`Could not delete saved compilation: ${err.message}`, true);
  } finally {
    hud.setPipelineStatus("");
  }
}

async function deleteDiscoveredArtifact(artifact) {
  if (!artifact) return;
  const confirmed = window.confirm(
    `Permanently delete the saved file "${artifact.label}" from disk?`
  );
  if (!confirmed) return;

  try {
    hud.setPipelineStatus("Deleting saved file…");
    const result = await postJson("/api/artifact/delete", {
      label: artifact.label,
    });
    const artifacts = result.artifacts ?? [];
    hud.setArtifactsList(artifacts, artifacts[0]?.id ?? "");
    if (artifacts.length > 0) {
      await loadDiscoveredArtifact(artifacts[0].id);
    } else {
      hud.updateGraph(currentGraph);
    }
    showToast(`Deleted saved file: ${result.label}`);
  } catch (err) {
    showToast(`Could not delete saved file: ${err.message}`, true);
  } finally {
    hud.setPipelineStatus("");
  }
}

async function loadDiscoveredArtifact(artifactId) {
  try {
    const res = await fetch(`/api/artifact?id=${encodeURIComponent(artifactId)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const payload = await res.json();
    hud.selectedArtifactId = payload.meta.id;
    mountArtifactJson(payload.data, payload.meta.label);
    currentUnifiedIr = null;
    currentCompilation = null;
    hud.setHasGeneratedCompilation(false);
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
    const files = e.dataTransfer?.files;
    if (files?.length) loadFromFiles(files);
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
