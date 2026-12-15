// The Detailed body: muscles and tendons as real 3D shapes (three.js), each coloured by its own
// estimate on the app's load scale. Tap a muscle (or pick it in the list) and the camera flies in
// to it while everything else fades to a ghost, so deep muscles can be seen too.
//
// Model: public/models/anatomy.bin, built by tools/anatomy/build_anatomy.py from BodyParts3D 4.0
// ((c) The Database Center for Life Science, CC BY 4.0; public/models/LICENSE.txt). The skeleton
// and the skin outline are context only: never coloured, never selectable.
//
// Controls: drag = turn, pinch or Ctrl/Cmd + wheel = zoom (a plain scroll scrolls the page), shift-drag or two fingers = move up and down,
// arrow keys = turn, + and - = zoom, Escape = back to the whole body, click / tap = select.

import { glowColor, GLOW_BASE } from "./avatar3d";

let THREE = null;
async function three() { if (!THREE) THREE = await import("three"); return THREE; }

export const ANATOMY_MODEL_VERSION = 3; // bump when anatomy.bin is rebuilt so phones don't keep a cached copy

const sRGBtoLinear = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
const TENDON_TONE = [0xe9, 0xe4, 0xd6]; // tendons, fascia and ligaments are drawn paler than muscle
const SELECT_TONE = [0x8f, 0xe3, 0xb9]; // the app's mint: selection never reads as a load colour

let modelPromise = null;
/** Fetches and unpacks anatomy.bin once. */
export function loadAnatomy() {
  if (!modelPromise) {
    modelPromise = (async () => {
      const r = await fetch(`/models/anatomy.bin?v=${ANATOMY_MODEL_VERSION}`);
      if (!r.ok) throw new Error("Anatomy model missing: run tools/anatomy/build_anatomy.py");
      const buf = await r.arrayBuffer();
      const hl = new DataView(buf).getUint32(0, true);
      const meta = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl)).replace(/\0+$/, "").trim());
      const base = 4 + hl;
      const out = { meta };
      for (const [key, info] of Object.entries(meta.meshes)) {
        const q = new Uint16Array(buf, base + info.pos, info.vertices * 3);
        const pos = new Float32Array(info.vertices * 3);
        for (let i = 0; i < pos.length; i++) { const k = i % 3; pos[i] = meta.min[k] + (q[i] / 65535) * (meta.max[k] - meta.min[k]); }
        out[key] = { pos, index: new Uint32Array(buf, base + info.idx, info.indices) };
        if (info.sid !== undefined) { out[key].sid = new Uint8Array(buf, base + info.sid, info.vertices); out[key].side = new Uint8Array(buf, base + info.side, info.vertices); }
      }
      return out;
    })().catch((error) => { modelPromise = null; throw error; });
  }
  return modelPromise;
}

/** The muscles and tendons in the model: id, region and kind, in drawing order. */
export async function anatomyStructures() {
  const { meta } = await loadAnatomy();
  return meta.structures.map(({ id, name, kind, region, drawn }) => ({ id, name, kind, region, drawn: !!drawn }));
}

export async function mountAnatomy(host, { onSelect = () => {}, onHover = () => {}, reducedMotion = false, intro = true } = {}) {
  const T = await three();
  const A = await loadAnatomy();
  const S = A.meta.structures, stature = A.meta.stature_m;
  const indexOfId = new Map(S.map((s, i) => [s.id, i]));
  const zMid = (A.meta.min[2] + A.meta.max[2]) / 2;

  host.innerHTML = "";
  if (getComputedStyle(host).position === "static") host.style.position = "relative";
  const canvas = document.createElement("canvas");
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "3D body showing muscles and tendons, each coloured by its estimate. Arrow keys turn it, plus and minus zoom, Escape shows the whole body. The same muscles are listed beside it.");
  canvas.style.cssText = "width:100%;height:100%;display:block;touch-action:pan-y;cursor:grab";
  host.append(canvas);
  const tip = document.createElement("div");
  tip.style.cssText = "position:absolute;pointer-events:none;color:#F2EFE9;text-shadow:0 0 10px #0a0a0b,0 0 3px #0a0a0b;padding:0;font:500 11px/1.3 var(--font-mono, monospace);letter-spacing:.04em;display:none;white-space:nowrap;z-index:2";
  host.append(tip);

  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(30, 1, 0.02, 30);
  scene.add(new T.HemisphereLight(0xfff1e4, 0x22201c, 0.95));
  const key = new T.DirectionalLight(0xfff4ea, 1.9); scene.add(key);
  const rim = new T.DirectionalLight(0xe6e1d8, 0.9); scene.add(rim);
  scene.add(camera); // lights ride with the camera so the lit side always faces the viewer
  camera.add(key); camera.add(rim);
  key.position.set(0.9, 1.4, 1.6); rim.position.set(-1.6, 0.4, -1.2);
  camera.add(key.target); key.target.position.set(0, 0, -3);
  camera.add(rim.target); rim.target.position.set(0, 0, -3);

  // ---- Muscles and tendons -----------------------------------------------------------------
  const NV = A.muscle.pos.length / 3;
  const geo = new T.BufferGeometry();
  geo.setAttribute("position", new T.BufferAttribute(A.muscle.pos, 3));
  const colors = new Float32Array(NV * 3);
  const colorAttr = new T.BufferAttribute(colors, 3); colorAttr.setUsage(T.DynamicDrawUsage);
  geo.setAttribute("color", colorAttr);
  const sidf = new Float32Array(NV), pickId = new Float32Array(NV * 2);
  for (let i = 0; i < NV; i++) { sidf[i] = A.muscle.sid[i]; pickId[i * 2] = A.muscle.sid[i] + 1; pickId[i * 2 + 1] = A.muscle.side[i] + 1; }
  geo.setAttribute("sidf", new T.BufferAttribute(sidf, 1));
  geo.setAttribute("pickId", new T.BufferAttribute(pickId, 2));
  geo.setIndex(new T.BufferAttribute(A.muscle.index, 1));
  geo.computeVertexNormals();
  geo.computeBoundingSphere();
  const totalIndices = A.muscle.index.length;

  const shared = { uSel: { value: -9 }, uHover: { value: -9 }, uPulse: { value: 0 }, uSelTone: { value: new T.Vector3(...SELECT_TONE.map(sRGBtoLinear)) } };
  const withHighlight = (mat) => {
    mat.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, shared);
      sh.vertexShader = sh.vertexShader.replace("#include <common>", "#include <common>\nattribute float sidf;\nvarying float vSid;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvSid = sidf;");
      sh.fragmentShader = sh.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vSid;\nuniform float uSel;\nuniform float uHover;\nuniform float uPulse;\nuniform vec3 uSelTone;")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          float isSel = 1.0 - step(0.5, abs(vSid - uSel)), isHover = 1.0 - step(0.5, abs(vSid - uHover));
          // The selected structure keeps its load colour: it only brightens and dims a little, with a hint of mint.
          totalEmissiveRadiance += diffuseColor.rgb * isSel * (0.1 + 0.22 * uPulse) + uSelTone * isSel * uPulse * 0.05 + diffuseColor.rgb * isHover * 0.22;`);
    };
    return mat;
  };
  const solidMat = withHighlight(new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.46, metalness: 0.02 }));
  const ghostMat = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, transparent: true, opacity: 1, depthWrite: false });
  const muscles = new T.Mesh(geo, [solidMat, ghostMat]);
  scene.add(muscles);

  const meshOf = (part, material) => {
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.BufferAttribute(part.pos, 3));
    g.setIndex(new T.BufferAttribute(part.index, 1));
    g.computeVertexNormals();
    return new T.Mesh(g, material);
  };
  const boneMat = new T.MeshStandardMaterial({ color: 0x6f6d66, roughness: 0.95, transparent: true, opacity: 1 });
  const bones = meshOf(A.bone, boneMat);
  scene.add(bones);
  // The skin: an outline that glows at its edges. Solid for the opening reveal, then a faint shell.
  const skinMat = new T.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: { uSolid: { value: 0 }, uShell: { value: 1 }, uRim: { value: new T.Vector3(...[0xd8, 0xf0, 0xdc].map(sRGBtoLinear)) }, uBody: { value: new T.Vector3(...[0x16, 0x1d, 0x1a].map(sRGBtoLinear)) } },
    vertexShader: "varying vec3 vN; varying vec3 vV; void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); vN = normalize(normalMatrix * normal); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }",
    fragmentShader: `uniform float uSolid; uniform float uShell; uniform vec3 uRim; uniform vec3 uBody; varying vec3 vN; varying vec3 vV;
      void main(){
        float ndv = abs(dot(normalize(vN), normalize(vV))), fres = pow(1.0 - ndv, 2.4);
        vec3 col = mix(uRim, uBody + uRim * fres * 0.55, uSolid);
        float alpha = mix(fres * 0.34 * uShell, 1.0, uSolid);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }`,
  });
  const skin = meshOf(A.skin, skinMat);
  skin.renderOrder = 5;
  scene.add(skin);

  // Index ranges: a structure's two sides are adjacent, and structures are sorted by region.
  const rangeOf = (i) => [S[i].sides.left.i[0], S[i].sides.left.i[1] + S[i].sides.right.i[1]];
  const regionRange = (region) => {
    const idx = S.map((s, i) => (s.region === region ? i : -1)).filter((i) => i >= 0);
    if (!idx.length) return null;
    const a = rangeOf(idx[0])[0], last = rangeOf(idx.at(-1));
    return [a, last[0] + last[1] - a];
  };
  function setFocusRange(range) {
    geo.clearGroups();
    if (!range) { geo.addGroup(0, totalIndices, 0); return; }
    const [a, n] = range;
    if (a > 0) geo.addGroup(0, a, 1);
    geo.addGroup(a, n, 0);
    if (a + n < totalIndices) geo.addGroup(a + n, totalIndices - a - n, 1);
  }
  setFocusRange(null);

  // ---- Picking: structure and side ids drawn flat into one pixel -----------------------------
  const pickTarget = new T.WebGLRenderTarget(1, 1);
  const pickMat = new T.ShaderMaterial({
    glslVersion: T.GLSL3,
    vertexShader: "in vec2 pickId; flat out vec2 vId; void main(){ vId = pickId; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }",
    fragmentShader: "flat in vec2 vId; out vec4 outColor; void main(){ outColor = vec4(vId.x/255.0, vId.y/255.0, 0.0, 1.0); }",
  });
  const pickScene = new T.Scene();
  const pickMesh = new T.Mesh(geo, pickMat);
  pickScene.add(pickMesh);
  const pickBones = new T.Mesh(bones.geometry, new T.MeshBasicMaterial({ color: 0x000000 }));
  pickScene.add(pickBones);
  const pixel = new Uint8Array(4);
  function pick(clientX, clientY) {
    try {
      const r = canvas.getBoundingClientRect(), dpr = renderer.getPixelRatio();
      camera.setViewOffset(r.width * dpr, r.height * dpr, (clientX - r.left) * dpr, (clientY - r.top) * dpr, 1, 1);
      const tm = renderer.toneMapping; renderer.toneMapping = T.NoToneMapping;
      // While one region is in focus, only it can be picked: the ghosts in front must not block it.
      const groups = geo.groups.slice();
      if (focus.range) { pickMesh.geometry.clearGroups(); pickMesh.geometry.setDrawRange(focus.range[0], focus.range[1]); }
      renderer.setRenderTarget(pickTarget); renderer.setClearColor(0x000000, 0); renderer.clear();
      renderer.render(pickScene, camera);
      renderer.setRenderTarget(null); camera.clearViewOffset(); renderer.toneMapping = tm;
      geo.setDrawRange(0, Infinity); geo.clearGroups(); for (const g of groups) geo.addGroup(g.start, g.count, g.materialIndex);
      renderer.readRenderTargetPixels(pickTarget, 0, 0, 1, 1, pixel);
      if (!pixel[0]) return null;
      return { index: pixel[0] - 1, id: S[pixel[0] - 1].id, side: pixel[1] === 2 ? "right" : "left" };
    } catch { return null; }
  }

  let raf = 0, alive = true, dirty = true, last = performance.now(), hovered = null, painted = false;
  function wake() { dirty = true; if (!raf && alive) raf = requestAnimationFrame(loop); }

  // ---- Camera --------------------------------------------------------------------------------
  const tanHalf = Math.tan((camera.fov * Math.PI) / 360);
  const homeFor = () => ({ yaw: 0.32, pitch: 0.05, dist: Math.max((stature * 0.54) / tanHalf, 0.4 / tanHalf / Math.max(0.3, camera.aspect)), tx: 0, ty: stature * 0.5, tz: zMid });
  let home = homeFor();
  const cur = { ...home }, goal = { ...home };
  const clampPitch = (p) => clamp(p, -0.6, 1.3);
  const clampDist = (d) => clamp(d, 0.16, 8);
  function placeCamera() {
    const cp = Math.cos(cur.pitch);
    camera.position.set(cur.tx + cur.dist * Math.sin(cur.yaw) * cp, cur.ty + cur.dist * Math.sin(cur.pitch), cur.tz + cur.dist * Math.cos(cur.yaw) * cp);
    camera.lookAt(cur.tx, cur.ty, cur.tz);
  }
  const flyTo = (next) => { Object.assign(goal, next); if (reducedMotion) Object.assign(cur, goal); wake(); };
  const settled = () => Math.abs(Math.atan2(Math.sin(goal.yaw - cur.yaw), Math.cos(goal.yaw - cur.yaw))) < 0.001 && ["pitch", "dist", "tx", "ty", "tz"].every((k) => Math.abs(goal[k] - cur[k]) < 0.0008);

  // ---- Colour: each structure eases from its old colour to its new one ---------------------------
  const curRgb = new Float32Array(S.length * 3), goalRgb = new Float32Array(S.length * 3);
  let values = {}, labels = {}, colourMoving = false;
  const colourFor = (i) => {
    const v = values[S[i].id] || 0;
    const rgb = v > 0 ? glowColor(clamp(v, 0.04, 1)) : GLOW_BASE;
    const pale = S[i].kind === "muscle" ? 0 : 0.34;
    return rgb.map((c, k) => sRGBtoLinear(c + (TENDON_TONE[k] - c) * pale));
  };
  function writeStructure(i) {
    const r = curRgb[i * 3], g = curRgb[i * 3 + 1], b = curRgb[i * 3 + 2];
    for (const side of ["left", "right"]) {
      const [v0, n] = S[i].sides[side].v;
      for (let v = v0; v < v0 + n; v++) { colors[v * 3] = r; colors[v * 3 + 1] = g; colors[v * 3 + 2] = b; }
    }
  }
  function setValues(next, nextLabels = {}) {
    values = next || {}; labels = nextLabels;
    for (let i = 0; i < S.length; i++) goalRgb.set(colourFor(i), i * 3);
    if (reducedMotion || !painted) { curRgb.set(goalRgb); for (let i = 0; i < S.length; i++) writeStructure(i); colorAttr.needsUpdate = true; painted = true; } else colourMoving = true;
    wake();
  }
  setValues({});

  // ---- Focus: one structure or one region in front, the rest as ghosts ------------------------------
  const focus = { range: null, ghost: 1, ghostGoal: 1, selected: null, region: null };
  // The box round some structures (one side, or both), and the camera distance that fits it in the stage.
  const boxOf = (indices, side) => {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const i of indices) for (const sd of side ? [side] : ["left", "right"]) {
      const b = S[i].sides[sd].b;
      for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], b[k]); hi[k] = Math.max(hi[k], b[k + 3]); }
    }
    const hy = (hi[1] - lo[1]) / 2, hw = Math.hypot(hi[0] - lo[0], hi[2] - lo[2]) / 2;
    return { c: lo.map((v, k) => (v + hi[k]) / 2), dist: Math.max(hy / tanHalf, hw / tanHalf / camera.aspect) * 1.3 };
  };
  function frame(indices, side) {
    // Both sides when that costs little zoom (the trunk, a pair close together); otherwise one side, so it fills the view.
    const one = boxOf(indices, side || "left"), both = boxOf(indices, null);
    const s = both.dist < one.dist * 1.35 ? both : one;
    // Look from where the structures face outward (away from the nearest bones; `o` in the model).
    let sx = 0, sz = 0;
    for (const i of indices) for (const sd of s === both ? ["left", "right"] : [side || "left"]) { const { o, r } = S[i].sides[sd]; sx += Math.sin(o) / r; sz += Math.cos(o) / r; }
    const yaw = Math.hypot(sx, sz) > 1e-6 ? Math.atan2(sx, sz) : 0;
    flyTo({ yaw, pitch: s.c[1] < 0.12 ? 0.42 : 0.08, dist: clampDist(Math.max(0.28, s.dist)), tx: s.c[0], ty: s.c[1], tz: s.c[2] });
  }
  function applyFocus() {
    const i = focus.selected !== null ? indexOfId.get(focus.selected) : undefined;
    const range = i !== undefined ? rangeOf(i) : focus.region ? regionRange(focus.region) : null;
    focus.range = range;
    setFocusRange(range);
    focus.ghostGoal = range ? 0.07 : 1;
    if (!range) { focus.ghost = 1; }
    else if (focus.ghost > 0.99) focus.ghost = reducedMotion ? focus.ghostGoal : 0.85;
    shared.uSel.value = i !== undefined ? i : -9;
    wake();
  }
  function select(id, side) {
    focus.selected = id && indexOfId.has(id) ? id : null;
    if (focus.selected) frame([indexOfId.get(focus.selected)], side);
    else if (focus.region) focusRegion(focus.region);
    else flyTo(home);
    applyFocus();
  }
  function focusRegion(region) {
    focus.region = region || null;
    focus.selected = null;
    const idx = region ? S.map((s, i) => (s.region === region ? i : -1)).filter((i) => i >= 0) : [];
    if (idx.length) frame(idx); else { focus.region = null; flyTo(home); }
    applyFocus();
  }

  // ---- Loop: asleep unless something moves -------------------------------------------------------
  const introState = { t: intro && !reducedMotion ? 0 : 1 };
  if (introState.t < 1) { skinMat.uniforms.uSolid.value = 1; Object.assign(cur, { yaw: home.yaw - 0.9, dist: home.dist * 1.18 }); }
  const layers = { skin: true, bones: true };
  function loop(now) {
    raf = 0;
    if (!alive) return;
    if (!canvas.isConnected) { destroy(); return; }
    const dt = Math.min(0.05, (now - last) / 1000 || 0.016); last = now;
    let moving = false;
    if (introState.t < 1) {
      introState.t = Math.min(1, introState.t + dt / 1.5);
      const e = clamp((introState.t - 0.18) / 0.82, 0, 1);
      skinMat.uniforms.uSolid.value = 1 - e * e * (3 - 2 * e);
      moving = true;
    }
    if (!settled()) {
      const k = 1 - Math.exp(-dt * 5.2);
      cur.yaw += Math.atan2(Math.sin(goal.yaw - cur.yaw), Math.cos(goal.yaw - cur.yaw)) * k;
      for (const key of ["pitch", "dist", "tx", "ty", "tz"]) cur[key] += (goal[key] - cur[key]) * k;
      moving = true;
    }
    if (Math.abs(focus.ghost - focus.ghostGoal) > 0.004) { focus.ghost += (focus.ghostGoal - focus.ghost) * (1 - Math.exp(-dt * 7)); moving = true; } else focus.ghost = focus.ghostGoal;
    ghostMat.opacity = focus.ghost;
    boneMat.opacity = layers.bones ? (focus.range ? 0.35 + 0.65 * focus.ghost : 1) : 0;
    bones.visible = boneMat.opacity > 0.01;
    boneMat.depthWrite = boneMat.opacity > 0.98;
    if (colourMoving) {
      const k = 1 - Math.exp(-dt * 6); let far = false;
      for (let i = 0; i < S.length; i++) {
        let changed = false;
        for (let c = 0; c < 3; c++) { const d = goalRgb[i * 3 + c] - curRgb[i * 3 + c]; if (Math.abs(d) > 0.002) { curRgb[i * 3 + c] += d * k; changed = true; far = true; } else if (d) { curRgb[i * 3 + c] = goalRgb[i * 3 + c]; changed = true; } }
        if (changed) writeStructure(i);
      }
      colorAttr.needsUpdate = true; colourMoving = far; moving = true;
    }
    if (focus.selected && !reducedMotion) { shared.uPulse.value = 0.55 + 0.45 * Math.sin(now / 300); moving = true; } else shared.uPulse.value = focus.selected ? 0.7 : 0;
    if (dirty || moving) { placeCamera(); renderer.render(scene, camera); dirty = false; }
    if (moving) raf = requestAnimationFrame(loop);
  }
  function resize() {
    const w = host.clientWidth || 300, h = host.clientHeight || 400;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
    const atHome = !focus.range && ["yaw", "pitch", "dist", "tx", "ty", "tz"].every((k) => goal[k] === home[k]);
    home = homeFor();
    if (atHome) { Object.assign(goal, home); if (introState.t >= 1) Object.assign(cur, { dist: home.dist }); }
    wake();
  }
  const ro = new ResizeObserver(resize); ro.observe(host);
  resize();

  // ---- Pointer and keyboard ------------------------------------------------------------------------
  function hover(hit, e) {
    const id = hit ? hit.id : null;
    if (id !== hovered) { hovered = id; shared.uHover.value = hit ? hit.index : -9; onHover(id); wake(); }
    if (hit && e) {
      const r = host.getBoundingClientRect();
      tip.textContent = labels[hit.id] || S[hit.index].name;
      tip.style.display = "block";
      tip.style.left = `${clamp(e.clientX - r.left + 14, 4, r.width - tip.offsetWidth - 4)}px`;
      tip.style.top = `${clamp(e.clientY - r.top + 14, 4, r.height - tip.offsetHeight - 4)}px`;
    } else tip.style.display = "none";
  }
  const pointers = new Map();
  let drag = null, moved = 0, pinch0 = null, lastHover = 0;
  const hold = () => { Object.assign(goal, cur); };
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    hold();
    if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch0 = { d: Math.hypot(a.x - b.x, a.y - b.y), dist: cur.dist, my: (a.y + b.y) / 2 }; }
    drag = { x: e.clientX, y: e.clientY, pan: e.shiftKey || e.button === 2 };
    moved = 0; canvas.style.cursor = "grabbing";
  });
  canvas.addEventListener("pointermove", (e) => {
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 2 && pinch0) {
      const [a, b] = [...pointers.values()];
      cur.dist = goal.dist = clampDist(pinch0.dist * (pinch0.d / Math.max(1, Math.hypot(a.x - b.x, a.y - b.y))));
      const my = (a.y + b.y) / 2; cur.ty = goal.ty = clamp(cur.ty + (my - pinch0.my) * 0.0012 * cur.dist, 0.02, stature); pinch0.my = my;
      moved += 10; wake(); return;
    }
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      moved += Math.abs(dx) + Math.abs(dy);
      if (drag.pan) cur.ty = goal.ty = clamp(cur.ty + dy * 0.001 * cur.dist, 0.02, stature);
      else { cur.yaw = goal.yaw = cur.yaw - dx * 0.008; cur.pitch = goal.pitch = clampPitch(cur.pitch + dy * 0.006); }
      drag.x = e.clientX; drag.y = e.clientY; wake(); return;
    }
    const now = performance.now();
    if (now - lastHover > 40 && e.pointerType !== "touch") { lastHover = now; hover(pick(e.clientX, e.clientY), e); }
  });
  const end = (e) => {
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch0 = null;
    if (drag && moved < 6 && e.type === "pointerup") { const hit = pick(e.clientX, e.clientY); onSelect(hit && hit.id !== focus.selected ? hit.id : null, hit ? hit.side : null); }
    if (!pointers.size) { drag = null; canvas.style.cursor = "grab"; }
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  canvas.addEventListener("pointerleave", () => hover(null));
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  // Scrolling the page never moves the body: the wheel zooms only as a pinch on a trackpad or with
  // Ctrl / Cmd held (browsers send both as a wheel event with ctrlKey or metaKey). A plain scroll passes through.
  canvas.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault(); hold(); cur.dist = goal.dist = clampDist(cur.dist * (1 + clamp(e.deltaY, -60, 60) * 0.006)); wake();
  }, { passive: false });
  canvas.addEventListener("keydown", (e) => {
    const k = e.key;
    hold();
    if (k === "ArrowLeft") goal.yaw += 0.2; else if (k === "ArrowRight") goal.yaw -= 0.2;
    else if (k === "ArrowUp") goal.pitch = clampPitch(goal.pitch + 0.12); else if (k === "ArrowDown") goal.pitch = clampPitch(goal.pitch - 0.12);
    else if (k === "+" || k === "=") goal.dist = clampDist(goal.dist * 0.85); else if (k === "-" || k === "_") goal.dist = clampDist(goal.dist * 1.18);
    else if (k === "Escape") onSelect(null, null);
    else return;
    e.preventDefault(); if (reducedMotion) Object.assign(cur, goal); wake();
  });

  function destroy() {
    if (!alive) return;
    alive = false; cancelAnimationFrame(raf); ro.disconnect();
    for (const m of [muscles, bones, skin, pickBones]) { m.geometry.dispose(); }
    for (const m of [solidMat, ghostMat, boneMat, skinMat, pickMat, pickBones.material]) m.dispose();
    pickTarget.dispose(); renderer.dispose(); renderer.forceContextLoss?.();
    canvas.remove(); tip.remove();
  }
  wake();

  const YAW = { front: 0, back: Math.PI, left: Math.PI / 2, right: -Math.PI / 2 };
  return {
    structures: S.map(({ id, name, kind, region, drawn }) => ({ id, name, kind, region, drawn: !!drawn })),
    setValues,
    /** Fly to one muscle or tendon (null: back to the region in focus, or the whole body). */
    select,
    /** Fly to a region and ghost the rest (null: the whole body). */
    focusRegion,
    view(name) { if (name in YAW) flyTo({ yaw: YAW[name] + (name === "front" && !focus.range ? 0 : 0), pitch: 0.05 }); },
    setLayers(next) { Object.assign(layers, next); skinMat.uniforms.uShell.value = layers.skin ? 1 : 0; wake(); },
    reset() { focus.region = null; focus.selected = null; applyFocus(); flyTo(home); },
    snapshot() { placeCamera(); renderer.render(scene, camera); return canvas.toDataURL("image/png"); },
    /** Test and screenshot helper: finish every running animation now. */
    settle() { introState.t = 1; skinMat.uniforms.uSolid.value = 0; Object.assign(cur, goal); focus.ghost = focus.ghostGoal; curRgb.set(goalRgb); for (let i = 0; i < S.length; i++) writeStructure(i); colorAttr.needsUpdate = true; colourMoving = false; wake(); },
    destroy,
  };
}
