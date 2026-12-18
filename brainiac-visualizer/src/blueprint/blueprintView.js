/**
 * Formal, publication-grade 2D Architecture Blueprint Renderer.
 *
 * Powered by Cytoscape.js + `cytoscape-elk` (`layered`, `DOWN`, `INCLUDE_CHILDREN`, orthogonal):
 *  - Tier 1 & Tier 2 Coordinators: Rectangular schematic cards with gold/amber left-accent bar
 *    and explicit `Delegation Only · 0 Tools` subtitle.
 *  - Compound Holon Containers: Dashed bordered group boxes wrapping member Tier-3 workers,
 *    titled with `holon_id`, `holon_type`, and `max_artifact_tokens`.
 *  - Tier 3 Workers: Specialty-tinted cards with Blueprint vs. Custom tag and bound tool count.
 *  - Terminal `__END__` Node: Formal double-bordered circular stop node.
 *  - Dual Edge Families: Solid muted slate orthogonal `delegates_to` arrows + bold colored
 *    labeled workflow `trap_lookup` transitions.
 *  - Vector SVG data-URI card surfaces so `cy.png({ full: true, scale: 2 })` exports
 *    every badge, stripe, and label in razor-sharp Retina quality.
 */

const COORD_WIDTH = 276;
const COORD_HEIGHT = 86;
const WORKER_WIDTH = 264;
const WORKER_HEIGHT = 90;
const TERMINAL_SIZE = 64;

const PALETTES = Object.freeze({
  light: {
    exportBg: "#f8fafc",
    cardBg: "#ffffff",
    cardBorder: "#cbd5e1",
    cardBorderSelected: "#0284c7",
    textPrimary: "#0f172a",
    textSecondary: "#475569",
    textMuted: "#64748b",
    coordHeaderTint: "#fffbeb",
    tier1Accent: "#d97706",
    tier2Accent: "#f59e0b",
    holonBg: "rgba(241, 245, 249, 0.78)",
    holonEntryBg: "rgba(254, 243, 199, 0.42)",
    holonBorder: "#64748b",
    holonEntryBorder: "#d97706",
    holonTitle: "#1e293b",
    delegationLine: "#64748b",
    trapLine: "#0284c7",
    trapLabelBg: "#e0f2fe",
    trapLabelBorder: "#0284c7",
    trapLabelText: "#0c4a6e",
    terminalLine: "#e11d48",
    terminalLabelBg: "#ffe4e6",
    terminalLabelBorder: "#e11d48",
    terminalLabelText: "#881337",
    specialties: {
      analytical_reasoner: { accent: "#7c3aed", tint: "#f5f3ff", badgeText: "#5b21b6", label: "ANALYTICAL" },
      memory_specialist: { accent: "#059669", tint: "#ecfdf5", badgeText: "#065f46", label: "MEMORY" },
      sandbox_coder: { accent: "#ea580c", tint: "#fff7ed", badgeText: "#9a3412", label: "SANDBOX CODER" },
      default: { accent: "#2563eb", tint: "#eff6ff", badgeText: "#1e40af", label: "WORKER" },
    },
    blueprintTag: { bg: "#e2e8f0", text: "#334155", border: "#94a3b8" },
    customTag: { bg: "#ffe4e6", text: "#be123c", border: "#fda4af" },
    toolCountPill: { bg: "#f1f5f9", text: "#0f172a", border: "#cbd5e1" },
  },
  dark: {
    exportBg: "#0b1120",
    cardBg: "#111c33",
    cardBorder: "#334155",
    cardBorderSelected: "#38bdf8",
    textPrimary: "#f8fafc",
    textSecondary: "#cbd5e1",
    textMuted: "#94a3b8",
    coordHeaderTint: "#271f10",
    tier1Accent: "#fbbf24",
    tier2Accent: "#f59e0b",
    holonBg: "rgba(15, 23, 42, 0.72)",
    holonEntryBg: "rgba(69, 44, 12, 0.34)",
    holonBorder: "#475569",
    holonEntryBorder: "#f59e0b",
    holonTitle: "#e2e8f0",
    delegationLine: "#94a3b8",
    trapLine: "#22d3ee",
    trapLabelBg: "#082f49",
    trapLabelBorder: "#22d3ee",
    trapLabelText: "#bae6fd",
    terminalLine: "#fb7185",
    terminalLabelBg: "#4c0519",
    terminalLabelBorder: "#fb7185",
    terminalLabelText: "#fecdd3",
    specialties: {
      analytical_reasoner: { accent: "#a855f7", tint: "#23153c", badgeText: "#e9d5ff", label: "ANALYTICAL" },
      memory_specialist: { accent: "#10b981", tint: "#0d2b24", badgeText: "#a7f3d0", label: "MEMORY" },
      sandbox_coder: { accent: "#f97316", tint: "#301a10", badgeText: "#fed7aa", label: "SANDBOX CODER" },
      default: { accent: "#60a5fa", tint: "#152542", badgeText: "#bfdbfe", label: "WORKER" },
    },
    blueprintTag: { bg: "#1e293b", text: "#cbd5e1", border: "#475569" },
    customTag: { bg: "#4c0519", text: "#fda4af", border: "#e11d48" },
    toolCountPill: { bg: "#1e293b", text: "#f1f5f9", border: "#475569" },
  },
});

function xmlEscape(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");
}

function truncate(str, maxLen) {
  const s = String(str);
  return s.length > maxLen ? `${s.slice(0, maxLen - 1)}…` : s;
}

function toSvgDataUri(svg) {
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

function buildCoordinatorSvg(agent, themeName) {
  const p = PALETTES[themeName];
  const isTier1 = agent.tier === "tier_1_coordinator";
  const accent = isTier1 ? p.tier1Accent : p.tier2Accent;
  const tierLabel = isTier1 ? "TIER 1 · ROOT COORDINATOR" : "TIER 2 · OPS COORDINATOR";
  const uuidBadge = agent.instanceId ? `#${agent.shortInstanceId}` : "PREVIEW";
  const title = truncate(agent.agentId, 28);
  const subtitle = `${truncate(agent.role, 18)} · Delegation Only · 0 Tools`;

  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="${COORD_WIDTH}" height="${COORD_HEIGHT}" viewBox="0 0 ${COORD_WIDTH} ${COORD_HEIGHT}">
      <rect x="1" y="1" width="${COORD_WIDTH - 2}" height="${COORD_HEIGHT - 2}" rx="8" fill="${p.cardBg}" stroke="${p.cardBorder}" stroke-width="1.5"/>
      <rect x="1.5" y="1.5" width="${COORD_WIDTH - 3}" height="25" rx="7" fill="${p.coordHeaderTint}"/>
      <path d="M 1 9 A 8 8 0 0 1 9 1 L 9 ${COORD_HEIGHT - 1} A 8 8 0 0 1 1 ${COORD_HEIGHT - 9} Z" fill="${accent}"/>
      <text x="16" y="17" font-family="Consolas, 'JetBrains Mono', monospace" font-size="9.5" font-weight="700" fill="${accent}" letter-spacing="0.5">${xmlEscape(tierLabel)}</text>
      <text x="${COORD_WIDTH - 12}" y="17" text-anchor="end" font-family="Consolas, 'JetBrains Mono', monospace" font-size="9.5" fill="${p.textMuted}">${xmlEscape(uuidBadge)}</text>
      <text x="16" y="48" font-family="Consolas, 'JetBrains Mono', monospace" font-size="13.5" font-weight="700" fill="${p.textPrimary}">${xmlEscape(title)}</text>
      <text x="16" y="70" font-family="Inter, 'Segoe UI', sans-serif" font-size="11" font-weight="600" fill="${p.textSecondary}">${xmlEscape(subtitle)}</text>
    </svg>
  `;
  return toSvgDataUri(svg);
}

function buildWorkerSvg(agent, themeName) {
  const p = PALETTES[themeName];
  const specStyle = p.specialties[agent.specialty] ?? p.specialties.default;
  const originTag = agent.isCustomRole ? p.customTag : p.blueprintTag;
  const originLabel = agent.isCustomRole ? "CUSTOM" : "BLUEPRINT";
  const title = truncate(agent.agentId, 26);
  const roleLabel = truncate(agent.role, 20);
  const toolCount = agent.tools.length;
  const toolLabel = `${toolCount} Tool${toolCount === 1 ? "" : "s"}`;

  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="${WORKER_WIDTH}" height="${WORKER_HEIGHT}" viewBox="0 0 ${WORKER_WIDTH} ${WORKER_HEIGHT}">
      <rect x="1" y="1" width="${WORKER_WIDTH - 2}" height="${WORKER_HEIGHT - 2}" rx="8" fill="${p.cardBg}" stroke="${p.cardBorder}" stroke-width="1.5"/>
      <rect x="1.5" y="1.5" width="${WORKER_WIDTH - 3}" height="26" rx="7" fill="${specStyle.tint}"/>
      <path d="M 1 9 A 8 8 0 0 1 9 1 L 9 ${WORKER_HEIGHT - 1} A 8 8 0 0 1 1 ${WORKER_HEIGHT - 9} Z" fill="${specStyle.accent}"/>

      <text x="16" y="18" font-family="Consolas, 'JetBrains Mono', monospace" font-size="9.5" font-weight="700" fill="${specStyle.badgeText}" letter-spacing="0.4">${xmlEscape(specStyle.label)}</text>

      <rect x="${WORKER_WIDTH - 78}" y="5.5" width="68" height="16" rx="8" fill="${originTag.bg}" stroke="${originTag.border}" stroke-width="1"/>
      <text x="${WORKER_WIDTH - 44}" y="16.5" text-anchor="middle" font-family="Consolas, 'JetBrains Mono', monospace" font-size="8.8" font-weight="700" fill="${originTag.text}">${originLabel}</text>

      <text x="16" y="50" font-family="Consolas, 'JetBrains Mono', monospace" font-size="13" font-weight="700" fill="${p.textPrimary}">${xmlEscape(title)}</text>

      <text x="16" y="74" font-family="Inter, 'Segoe UI', sans-serif" font-size="11.5" font-weight="500" fill="${p.textSecondary}">${xmlEscape(roleLabel)}</text>

      <rect x="${WORKER_WIDTH - 74}" y="61" width="64" height="19" rx="6" fill="${p.toolCountPill.bg}" stroke="${p.toolCountPill.border}" stroke-width="1"/>
      <text x="${WORKER_WIDTH - 42}" y="73.5" text-anchor="middle" font-family="Consolas, 'JetBrains Mono', monospace" font-size="10" font-weight="700" fill="${p.toolCountPill.text}">${xmlEscape(toolLabel)}</text>
    </svg>
  `;
  return toSvgDataUri(svg);
}

function buildTerminalEndSvg(themeName) {
  const p = PALETTES[themeName];
  const c = TERMINAL_SIZE / 2;
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="${TERMINAL_SIZE}" height="${TERMINAL_SIZE}" viewBox="0 0 ${TERMINAL_SIZE} ${TERMINAL_SIZE}">
      <circle cx="${c}" cy="${c}" r="29" fill="${p.terminalLabelBg}" stroke="${p.terminalLine}" stroke-width="2.5"/>
      <circle cx="${c}" cy="${c}" r="23" fill="${p.cardBg}" stroke="${p.terminalLine}" stroke-width="1.8"/>
      <text x="${c}" y="${c + 3.5}" text-anchor="middle" font-family="Consolas, 'JetBrains Mono', monospace" font-size="10" font-weight="700" fill="${p.terminalLine}">__END__</text>
    </svg>
  `;
  return toSvgDataUri(svg);
}

function detectBypassTraps(traps) {
  // Identify traps u -> v where u can ALSO reach v through >= 2 non-terminal hops
  const adj = new Map();
  for (const t of traps) {
    if (!adj.has(t.sourceHolonId)) adj.set(t.sourceHolonId, []);
    adj.get(t.sourceHolonId).push(t.targetHolonId);
  }

  const bypassIds = new Set();
  for (const trap of traps) {
    if (trap.isTerminal) continue;
    const queue = [];
    for (const n of adj.get(trap.sourceHolonId) ?? []) {
      if (n !== trap.targetHolonId && n !== "__END__") {
        queue.push(n);
      }
    }
    const visited = new Set(queue);
    while (queue.length > 0) {
      const curr = queue.shift();
      if (curr === trap.targetHolonId) {
        bypassIds.add(trap.id);
        break;
      }
      for (const nxt of adj.get(curr) ?? []) {
        if (!visited.has(nxt) && nxt !== "__END__") {
          visited.add(nxt);
          queue.push(nxt);
        }
      }
    }
  }
  return bypassIds;
}

function ensureCytoscapeElkRegistered() {
  const cyFn = window.cytoscape;
  if (!cyFn) {
    throw new Error("Cytoscape.js CDN global (`window.cytoscape`) failed to load.");
  }
  if (typeof window.cytoscapeElk === "function") {
    try {
      cyFn.use(window.cytoscapeElk);
    } catch {
      // Extension already registered by UMD script
    }
  }
  return cyFn;
}

export class BlueprintView {
  constructor(mountEl, { onSelectAgent, onClearSelection }) {
    this.mountEl = mountEl;
    this.onSelectAgent = onSelectAgent;
    this.onClearSelection = onClearSelection;

    this.theme = "light"; // "light" | "dark"
    this.showDelegations = true;
    this.showTraps = true;
    this.isActive = false;
    this.needsFitOnActivate = false;

    this.cy = null;
    this.graph = null;
    this.selectedAgentId = null;
  }

  setActive(active) {
    this.isActive = active;
    if (active && this.cy) {
      requestAnimationFrame(() => {
        if (!this.cy) return;
        this.cy.resize();
        if (this.needsFitOnActivate) {
          this._runLayout();
          this.needsFitOnActivate = false;
        } else {
          this.cy.fit(undefined, 48);
        }
      });
    }
  }

  setTheme(themeName) {
    this.theme = themeName === "dark" ? "dark" : "light";
    if (!this.cy || !this.graph) return;

    this.cy.batch(() => {
      this.cy.nodes('[kind = "coordinator"]').forEach((node) => {
        const agent = this.graph.agentsById.get(node.data("agentId"));
        if (agent) node.data("cardSvg", buildCoordinatorSvg(agent, this.theme));
      });
      this.cy.nodes('[kind = "worker"]').forEach((node) => {
        const agent = this.graph.agentsById.get(node.data("agentId"));
        if (agent) node.data("cardSvg", buildWorkerSvg(agent, this.theme));
      });
      this.cy.nodes('[kind = "terminal"]').forEach((node) => {
        node.data("cardSvg", buildTerminalEndSvg(this.theme));
      });
      this.cy.style(this._buildStylesheet());
    });
  }

  setLayerVisibility({ delegations, traps }) {
    if (typeof delegations === "boolean") this.showDelegations = delegations;
    if (typeof traps === "boolean") this.showTraps = traps;
    this._applyVisibility();
  }

  fit() {
    if (!this.cy) return;
    this.cy.resize();
    this.cy.fit(this.cy.elements(":visible"), 48);
  }

  selectAgent(agentId) {
    this.selectedAgentId = agentId;
    if (!this.cy) return;

    this.cy.elements().removeClass("is-selected is-connected is-dimmed");
    if (!agentId) return;

    const targetNode = this.cy.getElementById(agentId);
    if (!targetNode || targetNode.empty()) return;

    const focusSet = targetNode.closedNeighborhood();
    const parentHolon = targetNode.parent();
    if (parentHolon && parentHolon.nonempty()) {
      focusSet.merge(parentHolon);
      focusSet.merge(parentHolon.connectedEdges());
      focusSet.merge(parentHolon.connectedEdges().connectedNodes());
    }

    this.cy.elements().not(focusSet).not('[kind = "holon"]').addClass("is-dimmed");
    focusSet.not(targetNode).addClass("is-connected");
    targetNode.addClass("is-selected");
  }

  exportPng2x(organizationName = "organization") {
    if (!this.cy) return false;
    const p = PALETTES[this.theme];

    // Temporarily lift dimming so exported schematic figure is publication-clean
    const dimmed = this.cy.elements(".is-dimmed");
    dimmed.removeClass("is-dimmed");

    const blob = this.cy.png({
      output: "blob",
      full: true,
      scale: 2,
      bg: p.exportBg,
    });

    dimmed.addClass("is-dimmed");

    const slug =
      String(organizationName)
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "") || "organization";

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${slug}_architecture_blueprint.png`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    return true;
  }

  mountGraph(graph) {
    this.graph = graph;
    this.selectedAgentId = null;

    const cytoscapeFn = ensureCytoscapeElkRegistered();
    if (this.cy) {
      this.cy.destroy();
      this.cy = null;
    }

    const elements = this._buildElements(graph);
    this.cy = cytoscapeFn({
      container: this.mountEl,
      elements,
      style: this._buildStylesheet(),
      minZoom: 0.22,
      maxZoom: 3.0,
      wheelSensitivity: 0.22,
    });

    this._wireInteractions();
    this._applyVisibility();

    if (this.isActive) {
      this._runLayout();
    } else {
      this.needsFitOnActivate = true;
    }
  }

  _runLayout() {
    if (!this.cy) return;
    const layout = this.cy.layout({
      name: "elk",
      fit: true,
      padding: 52,
      animate: false,
      elk: {
        algorithm: "layered",
        "elk.direction": "DOWN",
        "elk.hierarchyHandling": "INCLUDE_CHILDREN",
        "elk.edgeRouting": "ORTHOGONAL",
        "elk.layered.spacing.nodeNodeBetweenLayers": 78,
        "elk.layered.spacing.edgeNodeBetweenLayers": 34,
        "elk.layered.spacing.edgeEdgeBetweenLayers": 24,
        "elk.spacing.nodeNode": 42,
        "elk.spacing.edgeNode": 26,
        "elk.spacing.componentComponent": 64,
        "elk.padding": "[top=54,left=24,bottom=24,right=24]",
        "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
        "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
      },
    });
    layout.run();
  }

  _wireInteractions() {
    if (!this.cy) return;

    this.cy.on("tap", 'node[kind = "coordinator"], node[kind = "worker"]', (evt) => {
      const agentId = evt.target.data("agentId");
      if (!agentId) return;
      this.selectAgent(agentId);
      if (this.onSelectAgent) this.onSelectAgent(agentId);
    });

    this.cy.on("tap", (evt) => {
      if (evt.target === this.cy || evt.target.data("kind") === "holon") {
        this.selectAgent(null);
        if (this.onClearSelection) this.onClearSelection();
      }
    });
  }

  _applyVisibility() {
    if (!this.cy) return;
    this.cy.batch(() => {
      const delEdges = this.cy.edges('[kind = "delegation"]');
      delEdges.style("display", this.showDelegations ? "element" : "none");

      const trapElems = this.cy.elements('edge[kind = "trap"], node[kind = "terminal"]');
      trapElems.style("display", this.showTraps ? "element" : "none");
    });
  }

  _buildElements(graph) {
    const elements = [];

    // 1. Compound Holon Container Nodes
    const holonNodeIds = new Set();
    for (const holon of graph.holons) {
      const hid = `holon:${holon.holonId}`;
      holonNodeIds.add(hid);
      const entryPrefix = holon.isEntry ? "★ ENTRY · " : "";
      const label = `${entryPrefix}${holon.holonId}\n${holon.holonType} · max ${holon.maxArtifactTokens} tok`;
      elements.push({
        group: "nodes",
        data: {
          id: hid,
          holonId: holon.holonId,
          kind: "holon",
          isEntry: holon.isEntry ? "yes" : "no",
          label,
        },
      });
    }

    // 2. Coordinator & Worker Nodes (Workers parented inside their primary Holon container)
    for (const agent of graph.agents) {
      const isCoord = agent.tier !== "tier_3_worker";
      if (isCoord) {
        elements.push({
          group: "nodes",
          data: {
            id: agent.agentId,
            agentId: agent.agentId,
            kind: "coordinator",
            tier: agent.tier,
            w: COORD_WIDTH,
            h: COORD_HEIGHT,
            cardSvg: buildCoordinatorSvg(agent, this.theme),
          },
        });
      } else {
        const primaryHolon =
          agent.holonIds.length > 0 && holonNodeIds.has(`holon:${agent.holonIds[0]}`)
            ? `holon:${agent.holonIds[0]}`
            : undefined;
        elements.push({
          group: "nodes",
          data: {
            id: agent.agentId,
            agentId: agent.agentId,
            parent: primaryHolon,
            kind: "worker",
            tier: agent.tier,
            w: WORKER_WIDTH,
            h: WORKER_HEIGHT,
            cardSvg: buildWorkerSvg(agent, this.theme),
          },
        });
      }
    }

    // 3. Terminal `__END__` Stop Node (if any terminal trap exists)
    const hasTerminal = graph.traps.some((t) => t.isTerminal);
    if (hasTerminal) {
      elements.push({
        group: "nodes",
        data: {
          id: "__END__",
          kind: "terminal",
          w: TERMINAL_SIZE,
          h: TERMINAL_SIZE,
          cardSvg: buildTerminalEndSvg(this.theme),
        },
      });
    }

    // 4. Orthogonal Delegation Hierarchy Arrows (`delegates_to`)
    for (const edge of graph.delegationEdges) {
      elements.push({
        group: "edges",
        data: {
          id: `del:${edge.id}`,
          source: edge.sourceId,
          target: edge.targetId,
          kind: "delegation",
          sourceTier: edge.sourceTier,
        },
      });
    }

    // 5. Labeled Workflow Trap Arrows between Compound Holon Boxes (& `__END__`)
    const bypassTrapIds = detectBypassTraps(graph.traps);
    for (const trap of graph.traps) {
      const srcId = `holon:${trap.sourceHolonId}`;
      const dstId = trap.isTerminal ? "__END__" : `holon:${trap.targetHolonId}`;
      if (!holonNodeIds.has(srcId)) continue;
      if (!trap.isTerminal && !holonNodeIds.has(dstId)) continue;

      elements.push({
        group: "edges",
        data: {
          id: `trap:${trap.id}`,
          source: srcId,
          target: dstId,
          kind: "trap",
          exitSignal: trap.exitSignal,
          terminal: trap.isTerminal ? "yes" : "no",
          bypass: bypassTrapIds.has(trap.id) ? "yes" : "no",
        },
      });
    }

    return elements;
  }

  _buildStylesheet() {
    const p = PALETTES[this.theme];

    return [
      // Coordinator & Worker SVG Card Nodes
      {
        selector: 'node[kind = "coordinator"], node[kind = "worker"]',
        style: {
          shape: "round-rectangle",
          width: "data(w)",
          height: "data(h)",
          "background-opacity": 0,
          "background-image": "data(cardSvg)",
          "background-fit": "contain",
          "border-width": 0,
          "z-index": 10,
        },
      },
      // Terminal `__END__` Double-Bordered Stop Node
      {
        selector: 'node[kind = "terminal"]',
        style: {
          shape: "ellipse",
          width: "data(w)",
          height: "data(h)",
          "background-opacity": 0,
          "background-image": "data(cardSvg)",
          "background-fit": "contain",
          "border-width": 0,
          "z-index": 10,
        },
      },
      // Compound Holon Group Boxes
      {
        selector: 'node[kind = "holon"]',
        style: {
          shape: "round-rectangle",
          "background-color": p.holonBg,
          "border-width": 2,
          "border-style": "dashed",
          "border-color": p.holonBorder,
          padding: "46px",
          label: "data(label)",
          "text-wrap": "wrap",
          "text-max-width": "380px",
          "text-valign": "top",
          "text-halign": "center",
          "text-margin-y": 24,
          "font-family": "Consolas, 'JetBrains Mono', monospace",
          "font-size": 11,
          "font-weight": 700,
          color: p.holonTitle,
          "z-index": 1,
        },
      },
      {
        selector: 'node[kind = "holon"][isEntry = "yes"]',
        style: {
          "background-color": p.holonEntryBg,
          "border-color": p.holonEntryBorder,
          "border-width": 2.4,
        },
      },
      // Solid Muted Slate Orthogonal `delegates_to` Hierarchy Edges
      {
        selector: 'edge[kind = "delegation"]',
        style: {
          "curve-style": "taxi",
          "taxi-direction": "downward",
          "taxi-turn": "34px",
          "taxi-turn-min-distance": 12,
          width: 1.75,
          "line-color": p.delegationLine,
          "target-arrow-shape": "triangle",
          "target-arrow-color": p.delegationLine,
          "arrow-scale": 0.9,
          opacity: 0.78,
          "z-index": 3,
        },
      },
      // Bold Colored Labeled `trap_lookup` Workflow Edges
      {
        selector: 'edge[kind = "trap"]',
        style: {
          "curve-style": "round-taxi",
          "taxi-direction": "downward",
          "taxi-turn": "50%",
          "corner-radius": 10,
          width: 2.8,
          "line-color": p.trapLine,
          "target-arrow-shape": "triangle",
          "target-arrow-color": p.trapLine,
          "arrow-scale": 1.15,
          label: "data(exitSignal)",
          "font-family": "Consolas, 'JetBrains Mono', monospace",
          "font-size": 10,
          "font-weight": 700,
          color: p.trapLabelText,
          "text-background-color": p.trapLabelBg,
          "text-background-opacity": 1,
          "text-background-padding": "4px",
          "text-background-shape": "roundrectangle",
          "text-border-color": p.trapLabelBorder,
          "text-border-width": 1.2,
          "text-border-opacity": 1,
          "z-index": 15,
        },
      },
      // Bypass workflow traps arc cleanly around intermediate holons
      {
        selector: 'edge[kind = "trap"][bypass = "yes"]',
        style: {
          "curve-style": "unbundled-bezier",
          "control-point-distances": [-135],
          "control-point-weights": [0.5],
          "edge-distances": "node-position",
        },
      },
      // Terminal `-> __END__` workflow traps
      {
        selector: 'edge[kind = "trap"][terminal = "yes"]',
        style: {
          "line-color": p.terminalLine,
          "target-arrow-color": p.terminalLine,
          color: p.terminalLabelText,
          "text-background-color": p.terminalLabelBg,
          "text-border-color": p.terminalLabelBorder,
        },
      },
      // Interactive Selection & Neighborhood Highlighting
      {
        selector: "node.is-selected",
        style: {
          "border-width": 3,
          "border-color": p.cardBorderSelected,
          "overlay-color": p.cardBorderSelected,
          "overlay-padding": 5,
          "overlay-opacity": 0.14,
        },
      },
      {
        selector: "edge.is-connected",
        style: {
          width: 3.1,
          opacity: 1,
          "z-index": 25,
        },
      },
      {
        selector: ".is-dimmed",
        style: {
          opacity: 0.22,
        },
      },
    ];
  }
}
