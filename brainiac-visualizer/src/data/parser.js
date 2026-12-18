/**
 * Normalizes BOTH `spawned_snapshot.json` (emitted by `brainiac-agents spawn --export`)
 * AND raw `bootstrapped_runtime.json` (emitted by Zone 4 `brainiac-backend`) into a single
 * clean, immutable graph model for 3D rendering and inspection.
 */

const TERMINAL_HOLON_ID = "__END__";

function normalizeToolsFromSnapshot(rawTools) {
  if (!rawTools) return [];
  const list = Array.isArray(rawTools) ? rawTools : Object.values(rawTools);
  return list.map((item) => {
    if (typeof item === "string") {
      return {
        toolId: item,
        description: `Domain operation ${item}`,
        parameters: [],
        returns: "Any",
      };
    }
    const params = Array.isArray(item.parameters)
      ? item.parameters.map((p) => ({
          name: String(p.name ?? "arg"),
          paramType: String(p.param_type ?? p.domain_type ?? p.type ?? "Any"),
        }))
      : [];
    return {
      toolId: String(item.tool_id ?? item.toolId ?? "unknown.tool"),
      description: String(item.description ?? ""),
      parameters: params,
      returns: String(item.returns ?? item.returns_type ?? "void"),
    };
  });
}

function normalizeHolons(rawHolonsById, entryHolonId) {
  if (!rawHolonsById || typeof rawHolonsById !== "object") return [];
  const holons = [];
  for (const [key, entry] of Object.entries(rawHolonsById)) {
    if (!entry || typeof entry !== "object") continue;
    const spec = entry.spec && typeof entry.spec === "object" ? entry.spec : entry;
    const holonId = String(spec.holon_id ?? key);
    const memberAgentIds = Array.isArray(spec.member_agent_ids)
      ? spec.member_agent_ids.map(String)
      : [];
    holons.push({
      holonId,
      holonType: String(spec.holon_type ?? "sequential_dag"),
      description: String(spec.description ?? ""),
      memberAgentIds,
      maxArtifactTokens: Number(spec.max_artifact_tokens ?? 1024),
      isEntry: holonId === entryHolonId,
    });
  }
  return holons;
}

function normalizeTraps(rawTrapLookup) {
  if (!rawTrapLookup || typeof rawTrapLookup !== "object") return [];
  const traps = [];
  for (const [rawKey, rawTarget] of Object.entries(rawTrapLookup)) {
    const commaIdx = rawKey.indexOf(",");
    if (commaIdx === -1) continue;
    const sourceHolonId = rawKey.slice(0, commaIdx).trim();
    const exitSignal = rawKey.slice(commaIdx + 1).trim();
    const targetHolonId = String(rawTarget).trim();
    traps.push({
      id: `${sourceHolonId}:${exitSignal}->${targetHolonId}`,
      sourceHolonId,
      exitSignal,
      targetHolonId,
      isTerminal: targetHolonId === TERMINAL_HOLON_ID,
    });
  }
  return traps;
}

export function parseBrainiacArtifact(raw) {
  if (!raw || typeof raw !== "object") {
    throw new Error("Artifact payload must be a JSON object.");
  }

  const isSnapshot = Array.isArray(raw.agents);
  const isRuntimeContract =
    !isSnapshot && raw.agents_by_id && typeof raw.agents_by_id === "object";

  if (!isSnapshot && !isRuntimeContract) {
    throw new Error(
      "Unrecognized JSON schema: expected `agents` (spawned_snapshot.json) or `agents_by_id` (bootstrapped_runtime.json)."
    );
  }

  const sourceKind = isSnapshot ? "spawned_snapshot" : "bootstrapped_runtime";
  const organizationName = String(raw.organization_name ?? "Unnamed Organization");
  const manifestSignature = String(raw.manifest_signature ?? "UNSIGNED");
  const entryHolonId = raw.entry_holon_id ? String(raw.entry_holon_id) : null;

  const holons = normalizeHolons(raw.holons_by_id, entryHolonId);
  const holonsById = new Map(holons.map((h) => [h.holonId, h]));

  const agentHolonMap = new Map();
  for (const holon of holons) {
    for (const memberId of holon.memberAgentIds) {
      if (!agentHolonMap.has(memberId)) agentHolonMap.set(memberId, []);
      agentHolonMap.get(memberId).push(holon.holonId);
    }
  }

  const agents = [];
  if (isSnapshot) {
    for (const item of raw.agents) {
      const agentId = String(item.agent_id);
      const tier = String(item.tier);
      const mappedRole = item.mapped_blueprint_role_id ?? null;
      const instanceId = item.instance_id ? String(item.instance_id) : null;
      agents.push({
        agentId,
        instanceId,
        shortInstanceId: instanceId ? instanceId.split("-")[0] : "contract",
        role: String(item.role ?? agentId),
        mappedBlueprintRoleId: mappedRole,
        isCustomRole: tier === "tier_3_worker" && !mappedRole,
        tier,
        specialty: item.specialty ? String(item.specialty) : null,
        status: String(item.status ?? "ready"),
        description: String(item.description ?? ""),
        systemPrompt: String(item.system_prompt ?? ""),
        delegatesTo: Array.isArray(item.delegates_to) ? item.delegates_to.map(String) : [],
        tools: normalizeToolsFromSnapshot(item.bound_tools),
        holonIds: agentHolonMap.get(agentId) ?? [],
      });
    }
  } else {
    for (const [key, compiled] of Object.entries(raw.agents_by_id)) {
      const spec = compiled.spec ?? compiled;
      const agentId = String(spec.agent_id ?? key);
      const tier = String(spec.tier);
      const mappedRole = spec.mapped_blueprint_role_id ?? null;
      const toolIds = Array.isArray(spec.allowed_tool_ids) ? spec.allowed_tool_ids : [];
      agents.push({
        agentId,
        instanceId: null,
        shortInstanceId: "preview",
        role: String(spec.role ?? agentId),
        mappedBlueprintRoleId: mappedRole,
        isCustomRole: tier === "tier_3_worker" && !mappedRole,
        tier,
        specialty: spec.specialty ? String(spec.specialty) : null,
        status: "contract",
        description: String(spec.description ?? ""),
        systemPrompt: String(compiled.system_prompt ?? ""),
        delegatesTo: Array.isArray(spec.delegates_to) ? spec.delegates_to.map(String) : [],
        tools: normalizeToolsFromSnapshot(toolIds),
        holonIds: agentHolonMap.get(agentId) ?? [],
      });
    }
  }

  const agentsById = new Map(agents.map((a) => [a.agentId, a]));

  const delegationEdges = [];
  for (const agent of agents) {
    for (const targetId of agent.delegatesTo) {
      const target = agentsById.get(targetId);
      if (!target) continue;
      delegationEdges.push({
        id: `${agent.agentId}->${targetId}`,
        sourceId: agent.agentId,
        targetId,
        sourceTier: agent.tier,
        targetTier: target.tier,
      });
    }
  }

  const traps = normalizeTraps(raw.trap_lookup);

  const coordinatorCount = agents.filter((a) => a.tier !== "tier_3_worker").length;
  const workerCount = agents.filter((a) => a.tier === "tier_3_worker").length;
  const totalToolsBound = agents.reduce((acc, a) => acc + a.tools.length, 0);

  const rawMetrics = raw.metrics && typeof raw.metrics === "object" ? raw.metrics : null;
  const metrics = {
    agentCount: Number(rawMetrics?.agent_count ?? agents.length),
    coordinatorCount: Number(rawMetrics?.coordinator_count ?? coordinatorCount),
    workerCount: Number(rawMetrics?.worker_count ?? workerCount),
    totalToolsBound: Number(rawMetrics?.total_tools_bound ?? totalToolsBound),
    loadMs: rawMetrics?.load_ms != null ? Number(rawMetrics.load_ms) : null,
    spawnMs: rawMetrics?.spawn_ms != null ? Number(rawMetrics.spawn_ms) : null,
    totalMs: rawMetrics?.total_ms != null ? Number(rawMetrics.total_ms) : null,
  };

  return {
    sourceKind,
    organizationName,
    manifestSignature,
    entryHolonId,
    agents,
    agentsById,
    holons,
    holonsById,
    delegationEdges,
    traps,
    metrics,
  };
}
