/**
 * Pure deterministic 3D heliocentric & holon-cluster orbital kinematics.
 * Zero Three.js imports — returns plain `{ x, y, z }` coordinates for any timestamp `t`.
 *
 * Hierarchy layout:
 *  - Tier 1 Coordinator(s): Central Sun at (0, 0, 0) (or tight binary core if > 1)
 *  - Tier 2 Coordinator(s): Inner orbital belt (R = 16)
 *  - Tier 3 Workers:        Outer orbital belt (R = 38), clustered around their Holon anchor
 *  - Bound Tools:           Inclined moon orbits around each parent Tier 3 Worker
 *  - `__END__` Gateway:     Outer celestial exit spire for terminal DHMT trap hyperlanes
 */

const TAU = Math.PI * 2;

export const ORBIT_RADII = Object.freeze({
  TIER_1_BINARY: 4.2,
  TIER_2_RING: 16.5,
  OUTER_HOLON_RING: 38.0,
  TERMINAL_GATEWAY: 53.0,
});

const ANGULAR_SPEED = Object.freeze({
  TIER_1: 0.18,
  TIER_2: 0.085,
  OUTER_BELT: 0.036,
  LOCAL_CLUSTER: 0.19,
  TOOL_MOON: 0.85,
});

function orderHolonsTopologically(holons, entryHolonId, traps) {
  if (holons.length <= 1) return [...holons];

  const byId = new Map(holons.map((h) => [h.holonId, h]));
  const adj = new Map(holons.map((h) => [h.holonId, []]));
  for (const trap of traps) {
    if (!trap.isTerminal && adj.has(trap.sourceHolonId) && byId.has(trap.targetHolonId)) {
      adj.get(trap.sourceHolonId).push(trap.targetHolonId);
    }
  }

  const ordered = [];
  const visited = new Set();

  function bfs(startId) {
    const queue = [startId];
    visited.add(startId);
    while (queue.length > 0) {
      const curr = queue.shift();
      ordered.push(byId.get(curr));
      for (const nextId of adj.get(curr) ?? []) {
        if (!visited.has(nextId)) {
          visited.add(nextId);
          queue.push(nextId);
        }
      }
    }
  }

  if (entryHolonId && byId.has(entryHolonId)) {
    bfs(entryHolonId);
  }
  for (const h of holons) {
    if (!visited.has(h.holonId)) {
      bfs(h.holonId);
    }
  }
  return ordered;
}

export function computeOrbitalLayout(graph) {
  const tier1 = graph.agents.filter((a) => a.tier === "tier_1_coordinator");
  const tier2 = graph.agents.filter((a) => a.tier === "tier_2_coordinator");
  const tier3 = graph.agents.filter((a) => a.tier === "tier_3_worker");

  const agentOrbits = new Map();
  const holonOrbits = new Map();
  const moonOrbits = [];
  const heliocentricRings = [];

  // 1. Tier-1 Central Sun(s)
  if (tier1.length > 1) {
    heliocentricRings.push({ radius: ORBIT_RADII.TIER_1_BINARY, y: 0, kind: "tier1" });
  }
  tier1.forEach((agent, idx) => {
    const radius = tier1.length === 1 ? 0 : ORBIT_RADII.TIER_1_BINARY;
    const baseAngle = tier1.length === 1 ? 0 : (idx / tier1.length) * TAU;
    agentOrbits.set(agent.agentId, {
      agentId: agent.agentId,
      kind: "heliocentric",
      radius,
      baseAngle,
      angularSpeed: radius === 0 ? 0 : ANGULAR_SPEED.TIER_1,
      yOffset: 0,
    });
  });

  // 2. Tier-2 Inner Ring Planets
  if (tier2.length > 0) {
    heliocentricRings.push({ radius: ORBIT_RADII.TIER_2_RING, y: 0, kind: "tier2" });
  }
  tier2.forEach((agent, idx) => {
    const baseAngle = (idx / Math.max(1, tier2.length)) * TAU + Math.PI * 0.22;
    agentOrbits.set(agent.agentId, {
      agentId: agent.agentId,
      kind: "heliocentric",
      radius: ORBIT_RADII.TIER_2_RING,
      baseAngle,
      angularSpeed: ANGULAR_SPEED.TIER_2,
      yOffset: (idx % 2 === 0 ? 1 : -1) * 0.65,
    });
  });

  // 3. Outer Belt: Holon Sector Anchors + Clustered Tier-3 Worlds
  const orderedHolons = orderHolonsTopologically(graph.holons, graph.entryHolonId, graph.traps);
  const placedWorkers = new Set();

  const unclusteredWorkers = tier3.filter((w) => w.holonIds.length === 0);
  const totalOuterSectors = Math.max(1, orderedHolons.length + unclusteredWorkers.length);

  if (tier3.length > 0 || orderedHolons.length > 0) {
    heliocentricRings.push({ radius: ORBIT_RADII.OUTER_HOLON_RING, y: 0, kind: "tier3" });
  }

  orderedHolons.forEach((holon, sectorIdx) => {
    const sectorAngle = (sectorIdx / totalOuterSectors) * TAU;
    const members = holon.memberAgentIds.filter((id) => graph.agentsById.has(id));
    const localRadius = members.length <= 1 ? 0 : Math.min(7.2, 4.6 + members.length * 0.65);
    const haloRadius = members.length <= 1 ? 4.8 : localRadius + 3.6;

    holonOrbits.set(holon.holonId, {
      holonId: holon.holonId,
      orbitRadius: ORBIT_RADII.OUTER_HOLON_RING,
      baseAngle: sectorAngle,
      angularSpeed: ANGULAR_SPEED.OUTER_BELT,
      haloRadius,
      yOffset: 0,
      isEntry: holon.isEntry,
    });

    members.forEach((memberId, mIdx) => {
      if (placedWorkers.has(memberId) || agentOrbits.has(memberId)) return;
      placedWorkers.add(memberId);
      const localAngle = (mIdx / Math.max(1, members.length)) * TAU;
      agentOrbits.set(memberId, {
        agentId: memberId,
        kind: "holon_satellite",
        parentHolonId: holon.holonId,
        localRadius,
        localBaseAngle: localAngle,
        localAngularSpeed: localRadius === 0 ? 0 : ANGULAR_SPEED.LOCAL_CLUSTER,
        yOffset: members.length <= 1 ? 0 : ((mIdx % 3) - 1) * 0.55,
      });
    });
  });

  unclusteredWorkers.forEach((worker, idx) => {
    const sectorIdx = orderedHolons.length + idx;
    const sectorAngle = (sectorIdx / totalOuterSectors) * TAU;
    agentOrbits.set(worker.agentId, {
      agentId: worker.agentId,
      kind: "heliocentric",
      radius: ORBIT_RADII.OUTER_HOLON_RING,
      baseAngle: sectorAngle,
      angularSpeed: ANGULAR_SPEED.OUTER_BELT,
      yOffset: 0,
    });
  });

  // 4. Tool Moons orbiting each Tier-3 Worker
  for (const worker of tier3) {
    const count = worker.tools.length;
    worker.tools.forEach((tool, tIdx) => {
      const moonRadius = 2.65 + (tIdx % 2) * 0.55;
      const baseAngle = (tIdx / Math.max(1, count)) * TAU;
      const tilt = ((tIdx % 3) - 1) * 0.28;
      moonOrbits.push({
        key: `${worker.agentId}::${tool.toolId}`,
        parentAgentId: worker.agentId,
        tool,
        moonRadius,
        baseAngle,
        angularSpeed: ANGULAR_SPEED.TOOL_MOON * (tIdx % 2 === 0 ? 1 : -0.82),
        tilt,
      });
    });
  }

  // 5. Terminal `__END__` Gateway Spire (positioned between last & entry sector)
  const hasTerminalTrap = graph.traps.some((t) => t.isTerminal);
  const terminalAngle =
    orderedHolons.length > 0
      ? ((orderedHolons.length - 0.38) / totalOuterSectors) * TAU
      : Math.PI * 1.65;

  const terminalGateway = hasTerminalTrap
    ? {
        orbitRadius: ORBIT_RADII.TERMINAL_GATEWAY,
        baseAngle: terminalAngle,
        angularSpeed: ANGULAR_SPEED.OUTER_BELT,
        yOffset: 6.5,
      }
    : null;

  return {
    heliocentricRings,
    agentOrbits,
    holonOrbits,
    moonOrbits,
    terminalGateway,
  };
}

export function evaluateOrbitalPositions(layout, elapsedSeconds) {
  const holonPositions = new Map();
  for (const [holonId, hOrbit] of layout.holonOrbits.entries()) {
    const theta = hOrbit.baseAngle + elapsedSeconds * hOrbit.angularSpeed;
    holonPositions.set(holonId, {
      x: Math.cos(theta) * hOrbit.orbitRadius,
      y: hOrbit.yOffset,
      z: Math.sin(theta) * hOrbit.orbitRadius,
      haloRadius: hOrbit.haloRadius,
      angle: theta,
    });
  }

  const agentPositions = new Map();
  for (const [agentId, aOrbit] of layout.agentOrbits.entries()) {
    if (aOrbit.kind === "holon_satellite") {
      const parent = holonPositions.get(aOrbit.parentHolonId) ?? { x: 0, y: 0, z: 0 };
      const alpha = aOrbit.localBaseAngle + elapsedSeconds * aOrbit.localAngularSpeed;
      agentPositions.set(agentId, {
        x: parent.x + Math.cos(alpha) * aOrbit.localRadius,
        y: parent.y + aOrbit.yOffset,
        z: parent.z + Math.sin(alpha) * aOrbit.localRadius,
      });
    } else {
      const theta = aOrbit.baseAngle + elapsedSeconds * aOrbit.angularSpeed;
      agentPositions.set(agentId, {
        x: Math.cos(theta) * aOrbit.radius,
        y: aOrbit.yOffset,
        z: Math.sin(theta) * aOrbit.radius,
      });
    }
  }

  const moonPositions = new Map();
  for (const mOrbit of layout.moonOrbits) {
    const parent = agentPositions.get(mOrbit.parentAgentId) ?? { x: 0, y: 0, z: 0 };
    const phi = mOrbit.baseAngle + elapsedSeconds * mOrbit.angularSpeed;
    const localX = Math.cos(phi) * mOrbit.moonRadius;
    const localZ = Math.sin(phi) * mOrbit.moonRadius;
    const localY = Math.sin(phi) * mOrbit.moonRadius * mOrbit.tilt;
    moonPositions.set(mOrbit.key, {
      x: parent.x + localX,
      y: parent.y + localY,
      z: parent.z + localZ,
      parentX: parent.x,
      parentY: parent.y,
      parentZ: parent.z,
    });
  }

  let terminalPosition = null;
  if (layout.terminalGateway) {
    const g = layout.terminalGateway;
    const theta = g.baseAngle + elapsedSeconds * g.angularSpeed;
    terminalPosition = {
      x: Math.cos(theta) * g.orbitRadius,
      y: g.yOffset,
      z: Math.sin(theta) * g.orbitRadius,
    };
  }

  return {
    holonPositions,
    agentPositions,
    moonPositions,
    terminalPosition,
  };
}
