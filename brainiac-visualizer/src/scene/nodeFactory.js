/**
 * Procedural 3D celestial meshes & floating CSS2D labels:
 *  - Tier 1 Coordinator: Glowing solar core + dual pulsing corona shells
 *  - Tier 2 Coordinator: Sapphire gas-giant planet + inclined ring
 *  - Tier 3 Workers:     Worlds colored by specialty + custom-role gyroscopic accent rings
 *  - Bound Tools:        Faceted crystalline moons + local moon orbit rings
 *  - Terminal `__END__`: Magenta-cyan warp beacon spire
 */

import * as THREE from "three";
import { CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";

const SPECIALTY_COLORS = Object.freeze({
  analytical_reasoner: 0xa855f7,
  memory_specialist: 0x10b981,
  sandbox_coder: 0xf97316,
  default: 0x60a5fa,
});

function createAgentLabel(agent) {
  const el = document.createElement("div");
  el.className = "node-label";

  const idLine = document.createElement("div");
  idLine.className = "node-label-id";
  idLine.textContent = agent.agentId;
  el.appendChild(idLine);

  const subLine = document.createElement("div");
  subLine.className = "node-label-sub";
  const badge = agent.instanceId ? `#${agent.shortInstanceId}` : "preview";
  subLine.textContent = `${agent.role} · ${badge}`;
  el.appendChild(subLine);

  return new CSS2DObject(el);
}

function buildLocalOrbitCircle(radius, tilt, colorHex) {
  const pts = [];
  const segs = 48;
  for (let i = 0; i <= segs; i++) {
    const phi = (i / segs) * Math.PI * 2;
    pts.push(
      new THREE.Vector3(
        Math.cos(phi) * radius,
        Math.sin(phi) * radius * tilt,
        Math.sin(phi) * radius
      )
    );
  }
  const geom = new THREE.BufferGeometry().setFromPoints(pts);
  const mat = new THREE.LineBasicMaterial({
    color: colorHex,
    transparent: true,
    opacity: 0.24,
  });
  return new THREE.Line(geom, mat);
}

export function buildSolarNodes(graph, layout) {
  const rootGroup = new THREE.Group();
  const toolsGroup = new THREE.Group();
  rootGroup.add(toolsGroup);

  const agentActors = new Map();
  const moonActors = new Map();
  const labelObjects = [];
  const pickableMeshes = [];
  let selectionHalo = null;
  let terminalSpire = null;

  // Selection indicator ring following whichever agent is currently inspected
  const selGeom = new THREE.RingGeometry(2.4, 2.75, 48);
  selGeom.rotateX(-Math.PI / 2);
  const selMat = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.85,
  });
  selectionHalo = new THREE.Mesh(selGeom, selMat);
  selectionHalo.visible = false;
  rootGroup.add(selectionHalo);

  for (const agent of graph.agents) {
    const group = new THREE.Group();
    let coreMesh;
    let bodyRadius = 1.35;
    let coronaMesh = null;
    let customGyroRing = null;

    if (agent.tier === "tier_1_coordinator") {
      bodyRadius = 3.1;
      coreMesh = new THREE.Mesh(
        new THREE.SphereGeometry(bodyRadius, 40, 40),
        new THREE.MeshStandardMaterial({
          color: 0xffc861,
          emissive: 0xff941a,
          emissiveIntensity: 1.55,
          roughness: 0.2,
        })
      );
      coronaMesh = new THREE.Mesh(
        new THREE.SphereGeometry(bodyRadius * 1.34, 32, 32),
        new THREE.MeshBasicMaterial({
          color: 0xffa726,
          transparent: true,
          opacity: 0.22,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })
      );
      group.add(coronaMesh);

      const eqRing = new THREE.Mesh(
        new THREE.TorusGeometry(bodyRadius * 1.62, 0.06, 12, 72),
        new THREE.MeshBasicMaterial({ color: 0xffd580, transparent: true, opacity: 0.55 })
      );
      eqRing.rotation.x = Math.PI / 2;
      group.add(eqRing);
    } else if (agent.tier === "tier_2_coordinator") {
      bodyRadius = 2.05;
      coreMesh = new THREE.Mesh(
        new THREE.SphereGeometry(bodyRadius, 32, 32),
        new THREE.MeshStandardMaterial({
          color: 0x38bdf8,
          emissive: 0x0284c7,
          emissiveIntensity: 0.85,
          roughness: 0.28,
          metalness: 0.2,
        })
      );
      const planetRing = new THREE.Mesh(
        new THREE.RingGeometry(bodyRadius * 1.35, bodyRadius * 1.85, 56),
        new THREE.MeshBasicMaterial({
          color: 0x7dd3fc,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.42,
        })
      );
      planetRing.rotation.x = Math.PI * 0.42;
      planetRing.rotation.y = Math.PI * 0.12;
      group.add(planetRing);
    } else {
      bodyRadius = 1.35;
      const specColor =
        SPECIALTY_COLORS[agent.specialty] ?? SPECIALTY_COLORS.default;
      coreMesh = new THREE.Mesh(
        new THREE.SphereGeometry(bodyRadius, 28, 28),
        new THREE.MeshStandardMaterial({
          color: specColor,
          emissive: specColor,
          emissiveIntensity: 0.52,
          roughness: 0.35,
          metalness: 0.18,
        })
      );

      // Custom org-specific roles get a vivid dual-axis accent ring
      if (agent.isCustomRole) {
        customGyroRing = new THREE.Group();
        const r1 = new THREE.Mesh(
          new THREE.TorusGeometry(bodyRadius * 1.48, 0.055, 10, 48),
          new THREE.MeshBasicMaterial({ color: 0xf43f8e })
        );
        r1.rotation.x = Math.PI * 0.36;
        customGyroRing.add(r1);

        const r2 = new THREE.Mesh(
          new THREE.TorusGeometry(bodyRadius * 1.66, 0.035, 10, 48),
          new THREE.MeshBasicMaterial({
            color: 0xfbbf24,
            transparent: true,
            opacity: 0.7,
          })
        );
        r2.rotation.x = -Math.PI * 0.32;
        r2.rotation.y = Math.PI * 0.25;
        customGyroRing.add(r2);
        group.add(customGyroRing);
      }
    }

    coreMesh.userData = { kind: "agent", agentId: agent.agentId };
    pickableMeshes.push(coreMesh);
    group.add(coreMesh);

    const label = createAgentLabel(agent);
    label.position.set(0, bodyRadius + 1.1, 0);
    group.add(label);
    labelObjects.push(label);

    rootGroup.add(group);
    agentActors.set(agent.agentId, {
      agent,
      group,
      coreMesh,
      bodyRadius,
      coronaMesh,
      customGyroRing,
      localMoonOrbitAnchors: [],
    });
  }

  // Tool Moons + Local Moon Orbit Trails
  const addedRadiiPerWorker = new Set();
  for (const mOrbit of layout.moonOrbits) {
    const parentActor = agentActors.get(mOrbit.parentAgentId);
    const parentColor =
      SPECIALTY_COLORS[parentActor?.agent.specialty] ?? 0xe2e8f0;

    const orbitTrackKey = `${mOrbit.parentAgentId}:${mOrbit.moonRadius}:${mOrbit.tilt}`;
    if (parentActor && !addedRadiiPerWorker.has(orbitTrackKey)) {
      addedRadiiPerWorker.add(orbitTrackKey);
      const localRing = buildLocalOrbitCircle(
        mOrbit.moonRadius,
        mOrbit.tilt,
        parentColor
      );
      toolsGroup.add(localRing);
      parentActor.localMoonOrbitAnchors.push(localRing);
    }

    const moonMesh = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.36, 0),
      new THREE.MeshStandardMaterial({
        color: 0xf8fafc,
        emissive: parentColor,
        emissiveIntensity: 0.75,
        roughness: 0.2,
        flatShading: true,
      })
    );
    moonMesh.userData = {
      kind: "tool",
      agentId: mOrbit.parentAgentId,
      toolId: mOrbit.tool.toolId,
    };
    pickableMeshes.push(moonMesh);
    toolsGroup.add(moonMesh);
    moonActors.set(mOrbit.key, moonMesh);
  }

  // Terminal `__END__` Warp Gateway Spire
  if (layout.terminalGateway) {
    terminalSpire = new THREE.Group();
    const diamond = new THREE.Mesh(
      new THREE.OctahedronGeometry(1.35, 0),
      new THREE.MeshStandardMaterial({
        color: 0xf43f8e,
        emissive: 0xe11d48,
        emissiveIntensity: 1.2,
        flatShading: true,
      })
    );
    terminalSpire.add(diamond);

    const halo = new THREE.Mesh(
      new THREE.TorusGeometry(2.2, 0.06, 12, 48),
      new THREE.MeshBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.7 })
    );
    halo.rotation.x = Math.PI / 2;
    terminalSpire.add(halo);

    const endDiv = document.createElement("div");
    endDiv.className = "trap-signal-label terminal";
    endDiv.textContent = "__END__ GATEWAY";
    const endLabel = new CSS2DObject(endDiv);
    endLabel.position.set(0, 2.5, 0);
    terminalSpire.add(endLabel);
    labelObjects.push(endLabel);

    rootGroup.add(terminalSpire);
  }

  let selectedAgentId = null;

  return {
    rootGroup,
    toolsGroup,
    pickableMeshes,
    labelObjects,
    setSelectedAgent(agentId) {
      selectedAgentId = agentId;
      selectionHalo.visible = Boolean(agentId && agentActors.has(agentId));
    },
    setToolsVisible(visible) {
      toolsGroup.visible = visible;
    },
    setLabelsVisible(visible) {
      for (const lbl of labelObjects) {
        lbl.visible = visible;
      }
    },
    update(frameState, elapsedSeconds) {
      for (const [agentId, actor] of agentActors.entries()) {
        const pos = frameState.agentPositions.get(agentId);
        if (!pos) continue;
        actor.group.position.set(pos.x, pos.y, pos.z);
        actor.coreMesh.rotation.y = elapsedSeconds * 0.4;

        if (actor.coronaMesh) {
          const pulse = 1 + Math.sin(elapsedSeconds * 2.4) * 0.06;
          actor.coronaMesh.scale.setScalar(pulse);
        }
        if (actor.customGyroRing) {
          actor.customGyroRing.rotation.y = elapsedSeconds * 0.85;
          actor.customGyroRing.rotation.z = Math.sin(elapsedSeconds * 0.6) * 0.25;
        }
        for (const localRing of actor.localMoonOrbitAnchors) {
          localRing.position.set(pos.x, pos.y, pos.z);
        }

        if (selectedAgentId === agentId) {
          const s = actor.bodyRadius * 1.15;
          selectionHalo.scale.setScalar(s);
          selectionHalo.position.set(pos.x, pos.y - 0.05, pos.z);
          selectionHalo.rotation.y = elapsedSeconds * 1.1;
        }
      }

      for (const [moonKey, moonMesh] of moonActors.entries()) {
        const mPos = frameState.moonPositions.get(moonKey);
        if (!mPos) continue;
        moonMesh.position.set(mPos.x, mPos.y, mPos.z);
        moonMesh.rotation.x = elapsedSeconds * 1.4;
        moonMesh.rotation.y = elapsedSeconds * 1.8;
      }

      if (terminalSpire && frameState.terminalPosition) {
        const tp = frameState.terminalPosition;
        terminalSpire.position.set(tp.x, tp.y, tp.z);
        terminalSpire.children[0].rotation.y = elapsedSeconds * 1.3;
      }
    },
  };
}
