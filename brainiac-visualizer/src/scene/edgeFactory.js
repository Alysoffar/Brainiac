/**
 * Builds and animates:
 *  1. Heliocentric orbital rings
 *  2. Glowing delegation beams (Tier 1 -> Tier 2 -> Tier 3) with traveling energy pulses
 *  3. Translucent Holon cluster halos & floating holon badges
 *  4. Curved 3D DHMT Trap-Table hyperlanes with streaming photon particles & signal tags
 */

import * as THREE from "three";
import { CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";

const CURVE_SEGMENTS = 36;
const HYPERLANE_PARTICLES = 4;

function buildCircleLine(radius, colorHex, opacity) {
  const pts = [];
  const segs = 128;
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(a) * radius, 0, Math.sin(a) * radius));
  }
  return new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(pts),
    new THREE.LineBasicMaterial({
      color: colorHex,
      transparent: true,
      opacity,
    })
  );
}

export function buildSolarEdges(graph, layout) {
  const rootGroup = new THREE.Group();
  const orbitsGroup = new THREE.Group();
  const delegationsGroup = new THREE.Group();
  const holonsGroup = new THREE.Group();
  rootGroup.add(orbitsGroup, delegationsGroup, holonsGroup);

  const labelObjects = [];

  // 1. Heliocentric Orbital Rings
  for (const ring of layout.heliocentricRings) {
    const color = ring.kind === "tier2" ? 0x38bdf8 : 0x6366f1;
    const line = buildCircleLine(ring.radius, color, 0.26);
    line.position.y = ring.y;
    orbitsGroup.add(line);
  }

  // 2. Delegation Beams + Traveling Energy Pulses
  const delegationActors = [];
  for (const edge of graph.delegationEdges) {
    const isTopTier = edge.sourceTier === "tier_1_coordinator";
    const beamColor = isTopTier ? 0xffb545 : 0x38bdf8;

    const positions = new Float32Array((CURVE_SEGMENTS + 1) * 3);
    const geom = new THREE.BufferGeometry();
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));

    const line = new THREE.Line(
      geom,
      new THREE.LineBasicMaterial({
        color: beamColor,
        transparent: true,
        opacity: isTopTier ? 0.62 : 0.36,
        blending: THREE.AdditiveBlending,
      })
    );
    delegationsGroup.add(line);

    const pulseMesh = new THREE.Mesh(
      new THREE.SphereGeometry(isTopTier ? 0.34 : 0.24, 12, 12),
      new THREE.MeshBasicMaterial({
        color: isTopTier ? 0xffe082 : 0xbae6fd,
      })
    );
    delegationsGroup.add(pulseMesh);

    delegationActors.push({
      edge,
      geom,
      pulseMesh,
      arcHeight: isTopTier ? 3.2 : 2.1,
      phaseOffset: Math.random(),
      curve: new THREE.QuadraticBezierCurve3(
        new THREE.Vector3(),
        new THREE.Vector3(),
        new THREE.Vector3()
      ),
    });
  }

  // 3. Translucent Holon Cluster Halos
  const holonActors = new Map();
  for (const holon of graph.holons) {
    const orbit = layout.holonOrbits.get(holon.holonId);
    if (!orbit) continue;

    const group = new THREE.Group();
    const accent = holon.isEntry ? 0xffb545 : 0x22d3ee;

    const disc = new THREE.Mesh(
      new THREE.CircleGeometry(orbit.haloRadius, 56),
      new THREE.MeshBasicMaterial({
        color: accent,
        transparent: true,
        opacity: holon.isEntry ? 0.085 : 0.055,
        side: THREE.DoubleSide,
        depthWrite: false,
      })
    );
    disc.rotation.x = -Math.PI / 2;
    disc.position.y = -0.7;
    group.add(disc);

    const boundary = buildCircleLine(orbit.haloRadius, accent, holon.isEntry ? 0.55 : 0.38);
    boundary.position.y = -0.68;
    group.add(boundary);

    const badgeEl = document.createElement("div");
    badgeEl.className = `holon-label${holon.isEntry ? " entry" : ""}`;
    badgeEl.textContent = `${holon.isEntry ? "★ ENTRY · " : ""}${holon.holonId} (${holon.holonType})`;
    const label = new CSS2DObject(badgeEl);
    label.position.set(0, -1.2, orbit.haloRadius + 0.8);
    group.add(label);
    labelObjects.push(label);

    holonsGroup.add(group);
    holonActors.set(holon.holonId, group);
  }

  // 4. Curved DHMT Trap-Table Hyperlanes + Streaming Light Particles
  const hyperlaneActors = [];
  graph.traps.forEach((trap, idx) => {
    const laneColor = trap.isTerminal ? 0xf43f8e : 0x22d3ee;
    const positions = new Float32Array((CURVE_SEGMENTS + 1) * 3);
    const geom = new THREE.BufferGeometry();
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));

    const line = new THREE.Line(
      geom,
      new THREE.LineBasicMaterial({
        color: laneColor,
        transparent: true,
        opacity: 0.65,
        blending: THREE.AdditiveBlending,
      })
    );
    holonsGroup.add(line);

    const particles = [];
    for (let p = 0; p < HYPERLANE_PARTICLES; p++) {
      const pMesh = new THREE.Mesh(
        new THREE.SphereGeometry(0.28, 10, 10),
        new THREE.MeshBasicMaterial({
          color: trap.isTerminal ? 0xfda4af : 0xa5f3fc,
        })
      );
      holonsGroup.add(pMesh);
      particles.push({ mesh: pMesh, offset: p / HYPERLANE_PARTICLES });
    }

    const sigEl = document.createElement("div");
    sigEl.className = `trap-signal-label${trap.isTerminal ? " terminal" : ""}`;
    sigEl.textContent = trap.exitSignal;
    const sigLabel = new CSS2DObject(sigEl);
    holonsGroup.add(sigLabel);
    labelObjects.push(sigLabel);

    hyperlaneActors.push({
      trap,
      geom,
      particles,
      sigLabel,
      elevation: 6.5 + (idx % 3) * 2.4,
      curve: new THREE.QuadraticBezierCurve3(
        new THREE.Vector3(),
        new THREE.Vector3(),
        new THREE.Vector3()
      ),
    });
  });

  const tmpMid = new THREE.Vector3();

  return {
    rootGroup,
    labelObjects,
    setOrbitsVisible(v) {
      orbitsGroup.visible = v;
    },
    setDelegationsVisible(v) {
      delegationsGroup.visible = v;
    },
    setHolonsVisible(v) {
      holonsGroup.visible = v;
    },
    setLabelsVisible(v) {
      for (const lbl of labelObjects) {
        lbl.visible = v;
      }
    },
    update(frameState, wallClockSeconds) {
      // Update Holon cluster anchors
      for (const [holonId, group] of holonActors.entries()) {
        const hp = frameState.holonPositions.get(holonId);
        if (hp) group.position.set(hp.x, hp.y, hp.z);
      }

      // Update Delegation Beams & Traveling Pulses
      for (const actor of delegationActors) {
        const s = frameState.agentPositions.get(actor.edge.sourceId);
        const t = frameState.agentPositions.get(actor.edge.targetId);
        if (!s || !t) continue;

        actor.curve.v0.set(s.x, s.y, s.z);
        actor.curve.v2.set(t.x, t.y, t.z);
        actor.curve.v1.set(
          (s.x + t.x) * 0.5,
          Math.max(s.y, t.y) + actor.arcHeight,
          (s.z + t.z) * 0.5
        );

        const attr = actor.geom.getAttribute("position");
        for (let i = 0; i <= CURVE_SEGMENTS; i++) {
          actor.curve.getPoint(i / CURVE_SEGMENTS, tmpMid);
          attr.setXYZ(i, tmpMid.x, tmpMid.y, tmpMid.z);
        }
        attr.needsUpdate = true;

        const u = (wallClockSeconds * 0.45 + actor.phaseOffset) % 1;
        actor.curve.getPoint(u, tmpMid);
        actor.pulseMesh.position.copy(tmpMid);
      }

      // Update DHMT Trap Hyperlanes & Streaming Photon Particles
      for (const lane of hyperlaneActors) {
        const src = frameState.holonPositions.get(lane.trap.sourceHolonId);
        const dst = lane.trap.isTerminal
          ? frameState.terminalPosition
          : frameState.holonPositions.get(lane.trap.targetHolonId);
        if (!src || !dst) continue;

        lane.curve.v0.set(src.x, src.y, src.z);
        lane.curve.v2.set(dst.x, dst.y, dst.z);
        // Push control point slightly outward from Sun + elevated arc
        const midX = (src.x + dst.x) * 0.56;
        const midZ = (src.z + dst.z) * 0.56;
        lane.curve.v1.set(midX, Math.max(src.y, dst.y) + lane.elevation, midZ);

        const attr = lane.geom.getAttribute("position");
        for (let i = 0; i <= CURVE_SEGMENTS; i++) {
          lane.curve.getPoint(i / CURVE_SEGMENTS, tmpMid);
          attr.setXYZ(i, tmpMid.x, tmpMid.y, tmpMid.z);
        }
        attr.needsUpdate = true;

        lane.curve.getPoint(0.5, tmpMid);
        lane.sigLabel.position.copy(tmpMid);

        for (const p of lane.particles) {
          const u = (wallClockSeconds * 0.32 + p.offset) % 1;
          lane.curve.getPoint(u, tmpMid);
          p.mesh.position.copy(tmpMid);
        }
      }
    },
  };
}
