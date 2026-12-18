/**
 * Three.js WebGLRenderer + CSS2DRenderer + OrbitControls + UnrealBloomPass
 * + Deep-Space Starfield + Equatorial Reference Grid + Raycast Picking.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

const DEFAULT_CAM_POS = new THREE.Vector3(0, 44, 74);
const DEFAULT_CAM_TARGET = new THREE.Vector3(0, 0, 0);

export class SceneManager {
  constructor(mountEl) {
    this.mountEl = mountEl;
    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.FogExp2(0x030612, 0.0034);

    const w = mountEl.clientWidth || window.innerWidth;
    const h = mountEl.clientHeight || window.innerHeight;

    this.camera = new THREE.PerspectiveCamera(48, w / h, 0.2, 600);
    this.camera.position.copy(DEFAULT_CAM_POS);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    mountEl.appendChild(this.renderer.domElement);

    this.labelRenderer = new CSS2DRenderer();
    this.labelRenderer.setSize(w, h);
    this.labelRenderer.domElement.style.position = "absolute";
    this.labelRenderer.domElement.style.inset = "0";
    this.labelRenderer.domElement.style.pointerEvents = "none";
    mountEl.appendChild(this.labelRenderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.065;
    this.controls.minDistance = 8;
    this.controls.maxDistance = 210;
    this.controls.maxPolarAngle = Math.PI * 0.88;
    this.controls.target.copy(DEFAULT_CAM_TARGET);

    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.78, 0.42, 0.22);
    this.composer.addPass(this.bloomPass);
    this.composer.addPass(new OutputPass());

    this.worldRoot = new THREE.Group();
    this.scene.add(this.worldRoot);

    this._raycaster = new THREE.Raycaster();
    this._pointer = new THREE.Vector2();
    this._pickables = [];
    this._onPickCallback = null;
    this._pointerDownPos = { x: 0, y: 0 };
    this._cameraTransition = null;

    this._initLights();
    this._starfield = this._createStarfield();
    this._equatorialGrid = this._createEquatorialGrid();

    this._bindEvents();
  }

  _initLights() {
    const ambient = new THREE.AmbientLight(0x6c88c4, 0.72);
    this.scene.add(ambient);

    const sunLight = new THREE.PointLight(0xffb84d, 3.4, 170, 1.15);
    sunLight.position.set(0, 2, 0);
    this.scene.add(sunLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.85);
    rimLight.position.set(-45, 55, -35);
    this.scene.add(rimLight);
  }

  _createStarfield() {
    const starCount = 2600;
    const positions = new Float32Array(starCount * 3);
    const colors = new Float32Array(starCount * 3);
    const palette = [
      new THREE.Color(0xe2e8f0),
      new THREE.Color(0x93c5fd),
      new THREE.Color(0xfde68a),
      new THREE.Color(0xc4b5fd),
    ];

    for (let i = 0; i < starCount; i++) {
      const r = 115 + Math.random() * 230;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.cos(phi);
      positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);

      const col = palette[i % palette.length];
      const brightness = 0.55 + Math.random() * 0.45;
      colors[i * 3] = col.r * brightness;
      colors[i * 3 + 1] = col.g * brightness;
      colors[i * 3 + 2] = col.b * brightness;
    }

    const geom = new THREE.BufferGeometry();
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geom.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const mat = new THREE.PointsMaterial({
      size: 0.85,
      vertexColors: true,
      transparent: true,
      opacity: 0.82,
      depthWrite: false,
    });
    const stars = new THREE.Points(geom, mat);
    this.scene.add(stars);
    return stars;
  }

  _createEquatorialGrid() {
    const group = new THREE.Group();
    const grid = new THREE.GridHelper(130, 26, 0x1e3a6e, 0x0e1d3a);
    grid.position.y = -3.2;
    grid.material.transparent = true;
    grid.material.opacity = 0.22;
    grid.material.depthWrite = false;
    group.add(grid);

    for (const r of [16.5, 38, 53]) {
      const pts = [];
      const segs = 96;
      for (let i = 0; i <= segs; i++) {
        const a = (i / segs) * Math.PI * 2;
        pts.push(new THREE.Vector3(Math.cos(a) * r, -3.18, Math.sin(a) * r));
      }
      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        new THREE.LineBasicMaterial({
          color: 0x254b85,
          transparent: true,
          opacity: 0.16,
        })
      );
      group.add(line);
    }

    this.scene.add(group);
    return group;
  }

  setPickables(meshes, onPick) {
    this._pickables = meshes;
    this._onPickCallback = onPick;
  }

  clearWorld() {
    const removeCssLabels = (obj) => {
      for (const child of [...obj.children]) {
        removeCssLabels(child);
        if (child instanceof CSS2DObject && child.element?.parentNode) {
          child.element.parentNode.removeChild(child.element);
        }
      }
    };
    removeCssLabels(this.worldRoot);

    this.worldRoot.traverse((obj) => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) {
        if (Array.isArray(obj.material)) {
          obj.material.forEach((m) => m.dispose());
        } else {
          obj.material.dispose();
        }
      }
    });
    this.worldRoot.clear();
    this._pickables = [];
  }

  resetCamera() {
    this._cameraTransition = {
      startPos: this.camera.position.clone(),
      endPos: DEFAULT_CAM_POS.clone(),
      startTarget: this.controls.target.clone(),
      endTarget: DEFAULT_CAM_TARGET.clone(),
      progress: 0,
    };
  }

  focusPosition(pos, distance = 22) {
    const target = new THREE.Vector3(pos.x, pos.y, pos.z);
    const offsetDir = this.camera.position.clone().sub(this.controls.target);
    if (offsetDir.lengthSq() < 1) offsetDir.set(0, 12, 22);
    offsetDir.normalize().multiplyScalar(distance);
    offsetDir.y = Math.max(offsetDir.y, distance * 0.38);

    this._cameraTransition = {
      startPos: this.camera.position.clone(),
      endPos: target.clone().add(offsetDir),
      startTarget: this.controls.target.clone(),
      endTarget: target,
      progress: 0,
    };
  }

  render(dt) {
    if (this._starfield) {
      this._starfield.rotation.y += dt * 0.008;
    }

    if (this._cameraTransition) {
      const tr = this._cameraTransition;
      tr.progress = Math.min(1, tr.progress + dt * 2.6);
      const ease = 1 - Math.pow(1 - tr.progress, 3);
      this.camera.position.lerpVectors(tr.startPos, tr.endPos, ease);
      this.controls.target.lerpVectors(tr.startTarget, tr.endTarget, ease);
      if (tr.progress >= 1) {
        this._cameraTransition = null;
      }
    }

    this.controls.update();
    this.composer.render();
    this.labelRenderer.render(this.scene, this.camera);
  }

  _bindEvents() {
    window.addEventListener("resize", () => {
      const w = this.mountEl.clientWidth || window.innerWidth;
      const h = this.mountEl.clientHeight || window.innerHeight;
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h);
      this.composer.setSize(w, h);
      this.labelRenderer.setSize(w, h);
    });

    const dom = this.renderer.domElement;
    dom.addEventListener("pointerdown", (e) => {
      this._pointerDownPos = { x: e.clientX, y: e.clientY };
      // Cancel smooth fly-to if user grabs orbit controls
      this._cameraTransition = null;
    });

    dom.addEventListener("pointermove", (e) => {
      if (this._pickables.length === 0) return;
      const hit = this._raycast(e);
      dom.style.cursor = hit ? "pointer" : "grab";
    });

    dom.addEventListener("pointerup", (e) => {
      const dx = e.clientX - this._pointerDownPos.x;
      const dy = e.clientY - this._pointerDownPos.y;
      if (Math.hypot(dx, dy) > 5) return; // Dragged camera, not a click

      const hit = this._raycast(e);
      if (this._onPickCallback) {
        this._onPickCallback(hit ? hit.object.userData : null);
      }
    });
  }

  _raycast(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this._pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this._pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this._raycaster.setFromCamera(this._pointer, this.camera);
    const hits = this._raycaster.intersectObjects(this._pickables, false);
    return hits.length > 0 ? hits[0] : null;
  }
}
