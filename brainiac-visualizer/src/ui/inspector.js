/**
 * Right-side glassmorphism Inspector Drawer displaying full spawned agent details:
 * `agent_id`, `instance_id`, `status`, `tier`, `specialty`, Blueprint vs Custom badge,
 * clickable `delegates_to` targets, bound tools + IR parameters, holons, and `system_prompt`.
 */

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatToolSignature(tool) {
  const params = tool.parameters
    .map((p) => `${p.name}: ${p.paramType}`)
    .join(", ");
  return `${tool.toolId}(${params}) -> ${tool.returns}`;
}

export class InspectorDrawer {
  constructor(drawerEl, { onSelectAgent, onClose }) {
    this.drawerEl = drawerEl;
    this.onSelectAgent = onSelectAgent;
    this.onClose = onClose;
  }

  hide() {
    this.drawerEl.classList.add("hidden");
  }

  show(agent, graph, highlightedToolId = null) {
    if (!agent) {
      this.hide();
      return;
    }

    const originBadge =
      agent.tier !== "tier_3_worker"
        ? `<span class="badge origin-blueprint">hierarchy · coordinator</span>`
        : agent.isCustomRole
          ? `<span class="badge origin-custom">custom org role</span>`
          : `<span class="badge origin-blueprint">blueprint · ${escapeHtml(agent.mappedBlueprintRoleId)}</span>`;

    const specialtyBadge = agent.specialty
      ? `<span class="badge">${escapeHtml(agent.specialty)}</span>`
      : "";

    const instanceDisplay = agent.instanceId
      ? escapeHtml(agent.instanceId)
      : "Not spawned (raw contract preview — run brainiac-agents spawn --export)";

    const delegatesHtml =
      agent.delegatesTo.length > 0
        ? `<div class="kv-block">
            <div class="kv-label">Authorized Delegation Targets (${agent.delegatesTo.length})</div>
            <div class="chip-group">
              ${agent.delegatesTo
                .map(
                  (tid) =>
                    `<button class="agent-chip" data-target-agent="${escapeHtml(tid)}">${escapeHtml(tid)}</button>`
                )
                .join("")}
            </div>
          </div>`
        : "";

    const toolsHtml =
      agent.tools.length > 0
        ? `<div class="kv-block">
            <div class="kv-label">Scoped Bound Tools (${agent.tools.length})</div>
            ${agent.tools
              .map((tool) => {
                const hi = tool.toolId === highlightedToolId ? " highlighted" : "";
                return `<div class="tool-card${hi}">
                  <div class="tool-sig">${escapeHtml(formatToolSignature(tool))}</div>
                  <div class="tool-desc">${escapeHtml(tool.description)}</div>
                </div>`;
              })
              .join("")}
          </div>`
        : `<div class="kv-block">
            <div class="kv-label">Scoped Bound Tools</div>
            <div class="uuid-box">0 tools bound (strictly delegation-only)</div>
          </div>`;

    const holonsHtml =
      agent.holonIds.length > 0
        ? `<div class="kv-block">
            <div class="kv-label">Holon Membership & Outgoing DHMT Traps</div>
            <div class="uuid-box">
              ${agent.holonIds
                .map((hid) => {
                  const outgoing = graph.traps
                    .filter((t) => t.sourceHolonId === hid)
                    .map((t) => `${t.exitSignal} → ${t.targetHolonId}`);
                  const routes =
                    outgoing.length > 0 ? `<br/>↳ ${escapeHtml(outgoing.join(" | "))}` : "";
                  return `<strong>${escapeHtml(hid)}</strong>${routes}`;
                })
                .join("<br/>")}
            </div>
          </div>`
        : "";

    this.drawerEl.innerHTML = `
      <div class="inspector-header">
        <div>
          <div class="hud-eyebrow">${escapeHtml(agent.tier)}</div>
          <h2 class="inspector-title">${escapeHtml(agent.agentId)}</h2>
          <div class="inspector-role">${escapeHtml(agent.role)} — ${escapeHtml(agent.description)}</div>
        </div>
        <button class="close-btn" id="inspector-close-btn" title="Close Inspector">✕</button>
      </div>

      <div class="badge-row">
        <span class="badge status-ready">● ${escapeHtml(agent.status)}</span>
        ${originBadge}
        ${specialtyBadge}
      </div>

      <div class="kv-block">
        <div class="kv-label">Spawned Instance UUID</div>
        <div class="uuid-box">${instanceDisplay}</div>
      </div>

      ${delegatesHtml}
      ${toolsHtml}
      ${holonsHtml}

      <div class="kv-block">
        <div class="kv-label">Compiled Persona System Prompt</div>
        <pre class="prompt-pre">${escapeHtml(agent.systemPrompt)}</pre>
      </div>
    `;

    this.drawerEl.classList.remove("hidden");

    this.drawerEl
      .querySelector("#inspector-close-btn")
      ?.addEventListener("click", () => {
        this.hide();
        if (this.onClose) this.onClose();
      });

    this.drawerEl.querySelectorAll("[data-target-agent]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-target-agent");
        if (targetId && this.onSelectAgent) {
          this.onSelectAgent(targetId);
        }
      });
    });
  }
}
