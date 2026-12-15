// Ported unchanged in behaviour from the VITAL app (public/js/avatar3d.js): three.js is imported
// from the npm package and the selection pulse is mint. Mesh: MakeHuman base mesh, CC0 1.0
// (public/models/LICENSE.txt).
// Interactive realistic 3D body (Three.js) built from the MakeHuman CC0 base
// mesh (see scripts/build-human-mh.mjs). Regions are tinted by their share of
// logged training load on top of a natural skin tone — a sequential
// skin→amber→brown scale, deliberately not red/green, because this shows where
// training was concentrated, not a health state.
// Controls: drag = rotate, wheel/pinch = zoom, shift-drag / two-finger = move
// up/down, arrows = rotate, +/- = zoom, click/tap = select region.

let THREE = null;
export async function three() { if (!THREE) THREE = await import('three'); return THREE; }

export function webglAvailable() {
  try { const c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); } catch { return false; }
}

// Load scale (data-only mode): 0 → pale neutral, 1 → deep warm.
const STOPS = [[0, [0xe9, 0xe4, 0xd8]], [0.25, [0xf1, 0xd3, 0xa4]], [0.5, [0xe8, 0xa8, 0x6a]], [0.75, [0xc9, 0x74, 0x3c]], [1, [0x8a, 0x3b, 0x12]]];
export function loadColor(t) {
  const x = Math.max(0, Math.min(1, t));
  for (let i = 1; i < STOPS.length; i++) {
    if (x <= STOPS[i][0]) { const [a, ca] = STOPS[i - 1], [b, cb] = STOPS[i]; const f = (x - a) / (b - a); return ca.map((v, k) => Math.round(v + (cb[k] - v) * f)); }
  }
  return STOPS.at(-1)[1];
}
export const NO_DATA_RGB = [0xc9, 0xcf, 0xcc];
export const rgbCss = ([r, g, b]) => `rgb(${r},${g},${b})`;
export const SKIN_TONES = [
  ['porcelain', [0xec, 0xc6, 0xae]], ['light', [0xe0, 0xac, 0x8a]], ['medium', [0xc6, 0x8c, 0x66]],
  ['tan', [0xa8, 0x6e, 0x48]], ['brown', [0x7e, 0x4c, 0x30]], ['deep', [0x4e, 0x2f, 0x20]],
];
const TINT = [0xb4, 0x45, 0x10]; // load tint blended over skin
// Colour for a region given its relative load (0..1, or 0 = none) and mode.
// Silhouette ("glow") palette: a dark warm body; load glows as a heat map.
// Zamor (2026-12-15, owner decision, docs/DESIGN.md 16.6): green (nothing) through yellow-green
// and amber to red (the most loaded region this week). Red is "most of this week's load", not a
// warning. Stops: #1F6B49 (none), #2FA36B, #C9CF4A (45%), #F0B03C (70%), #E5533D; the same as
// `--load-*` and `.app-heat-scale` in src/app/app.css.
const GLOW_STOPS = [[0, [0x1f, 0x6b, 0x49]], [0.01, [0x2f, 0xa3, 0x6b]], [0.45, [0xc9, 0xcf, 0x4a]], [0.7, [0xf0, 0xb0, 0x3c]], [1, [0xe5, 0x53, 0x3d]]];
export const GLOW_BASE = GLOW_STOPS[0][1];
export function glowColor(t) {
  const x = Math.max(0, Math.min(1, t));
  for (let i = 1; i < GLOW_STOPS.length; i++) if (x <= GLOW_STOPS[i][0]) { const [a, ca] = GLOW_STOPS[i - 1], [b, cb] = GLOW_STOPS[i]; const f = (x - a) / (b - a); return ca.map((v, k) => Math.round(v + (cb[k] - v) * f)); }
  return GLOW_STOPS.at(-1)[1];
}
export function regionRgb(rel, { mode = 'skin', skin = SKIN_TONES[1][1] } = {}) {
  if (mode === 'glow') return rel > 0 ? glowColor(rel) : GLOW_BASE;
  if (mode === 'data') return rel > 0 ? loadColor(rel) : NO_DATA_RGB;
  if (!(rel > 0)) return skin;
  const a = 0.28 + 0.62 * rel;
  return skin.map((c, i) => Math.round(c + (TINT[i] - c) * a));
}

const MODEL_VERSION = 4; // bump when the model is rebuilt so phones don't keep a cached copy
const cache = new Map();
export async function loadHuman(variant) {
  if (cache.has(variant)) return cache.get(variant);
  const r = await fetch(`/models/human-${variant}.bin?v=${MODEL_VERSION}`);
  if (!r.ok) throw new Error('Avatar model missing — run "npm run build:avatar"');
  const buf = await r.arrayBuffer();
  const hl = new DataView(buf).getUint32(0, true);
  const meta = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl)).replace(/\0+$/, '').trim());
  let o = 4 + hl;
  const V = meta.vertices, Tn = meta.triangles;
  const H = { meta };
  H.position = new Float32Array(buf, o, V * 3); o += V * 12;
  H.index = new Uint32Array(buf, o, Tn * 3); o += Tn * 12;
  H.normal = new Int8Array(buf, o, V * 3); o += V * 3;
  H.region = new Uint8Array(buf, o, V); o += V;
  H.part = new Uint16Array(buf.slice(o, o + V * 2)); o += V * 2;
  H.kind = new Uint8Array(buf, o, V); o += V;
  H.region2 = new Uint8Array(buf, o, V); o += V;
  H.blend = new Uint8Array(buf, o, V); o += V;
  H.ao = meta.ao ? new Uint8Array(buf, o, V) : null; // baked ambient occlusion (255 = open)
  cache.set(variant, H);
  return H;
}

// Studio lighting environment (port of three/examples RoomEnvironment, MIT).
export function roomEnvironment(T) {
  const scene = new T.Scene();
  const geo = new T.BoxGeometry(); geo.deleteAttribute('uv');
  const roomMat = new T.MeshStandardMaterial({ side: T.BackSide }), boxMat = new T.MeshStandardMaterial();
  const main = new T.PointLight(0xffffff, 900, 28, 2); main.position.set(0.418, 16.199, 0.3); scene.add(main);
  const room = new T.Mesh(geo, roomMat); room.position.set(-0.757, 13.219, 0.717); room.scale.set(31.713, 28.305, 28.591); scene.add(room);
  for (const [p, ry, s] of [[[-10.906, 2.009, 1.846], -0.195, [2.328, 7.905, 4.651]], [[-5.607, -0.754, -0.758], 0.994, [1.97, 1.534, 3.955]], [[6.167, 0.857, 7.803], 0.561, [3.927, 6.285, 3.687]], [[-2.017, 0.018, 6.124], 0.333, [2.002, 4.566, 2.064]], [[2.291, -0.756, -2.621], -0.286, [1.546, 1.552, 1.496]], [[-2.193, -0.369, -5.547], 0.516, [3.875, 3.487, 2.986]]]) {
    const b = new T.Mesh(geo, boxMat); b.position.set(...p); b.rotation.set(0, ry, 0); b.scale.set(...s); scene.add(b);
  }
  const area = (i) => { const m = new T.MeshBasicMaterial(); m.color.setScalar(i); return m; };
  for (const [i, p, s] of [[50, [-16.116, 14.37, 8.208], [0.1, 2.428, 2.739]], [50, [-16.109, 18.021, -8.207], [0.1, 2.425, 2.751]], [17, [14.904, 12.198, -1.832], [0.15, 4.265, 6.331]], [43, [-0.462, 8.89, 14.52], [4.38, 5.441, 0.088]], [20, [3.235, 11.486, -12.541], [2.5, 2.0, 0.1]], [100, [0, 20, 0], [1, 0.1, 1]]]) {
    const l = new T.Mesh(geo, area(i)); l.position.set(...p); l.scale.set(...s); scene.add(l);
  }
  return scene;
}

const sRGBtoLinear = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };

// Short hair and eyebrows, painted on the scalp from head-relative geometry (no extra mesh):
// the hairline sits ~6.5 cm above the eyes at the front, at the ear tops at the sides and at the
// nape behind, with a soft edge. Returns 0..1 per vertex. Shared with the home companion.
export function hairMask(H) {
  const NV = H.meta.vertices, REG = H.meta.regions, PARTS = H.meta.parts;
  const hairAmt = new Float32Array(NV);
  const eyeC = { l: [0, 0, 0, 0], r: [0, 0, 0, 0] };
  for (let i = 0; i < NV; i++) if (H.kind[i]) { const c = H.position[i * 3] >= 0 ? eyeC.l : eyeC.r; c[0] += H.position[i * 3]; c[1] += H.position[i * 3 + 1]; c[2] += H.position[i * 3 + 2]; c[3]++; }
  for (const k of ['l', 'r']) eyeC[k] = eyeC[k][3] ? eyeC[k].slice(0, 3).map((v) => v / eyeC[k][3]) : [0, 1.6, 0.08];
  const eyeY = (eyeC.l[1] + eyeC.r[1]) / 2, eyeZ = (eyeC.l[2] + eyeC.r[2]) / 2, eyeX = Math.abs(eyeC.l[0] - eyeC.r[0]) / 2;
  const hz = eyeZ - 0.075, headRi = REG.indexOf('head');
  // Ear centres: below the hairline, the outermost 15 % of ear-labelled vertices are the ear itself
  // (higher up, the widest point is the skull).
  const ears = [];
  for (const sx of [1, -1]) {
    const ev = [];
    for (let i = 0; i < NV; i++) if (!H.kind[i] && PARTS[H.part[i]]?.endsWith(' ear') && Math.sign(H.position[i * 3]) === sx && H.position[i * 3 + 1] < eyeY + 0.012) ev.push(i);
    if (!ev.length) continue;
    ev.sort((a, b) => Math.abs(H.position[b * 3]) - Math.abs(H.position[a * 3]));
    const top = ev.slice(0, Math.max(1, Math.round(ev.length * 0.15)));
    ears.push({ sx, y: top.reduce((a, i) => a + H.position[i * 3 + 1], 0) / top.length, z: top.reduce((a, i) => a + H.position[i * 3 + 2], 0) / top.length });
  }
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  for (let i = 0; i < NV; i++) {
    if (H.kind[i] || H.region[i] !== headRi) continue;
    const x = H.position[i * 3], y = H.position[i * 3 + 1], z = H.position[i * 3 + 2], dy = y - eyeY;
    const f = (z - hz) / (Math.hypot(x, z - hz) || 1); // 1 front · 0 side · −1 back
    const line = f > 0 ? 0.004 + 0.061 * smooth(0.3, 0.85, f) : 0.004 - 0.074 * smooth(-0.1, -0.9, f);
    let h = smooth(line, line + 0.014, dy);
    for (const e of ears) { // keep ears bare (soft ellipse around each ear)
      if (Math.sign(x) !== e.sx) continue;
      const q = Math.hypot((y - e.y) / 0.03, (z - e.z) / 0.022);
      h *= smooth(0.85, 1.15, q);
    }
    // Eyebrows: a soft band above each eye.
    const bx = Math.abs(x) - eyeX * 1.05, brow = f > 0.55 ? smooth(0.026, 0.012, Math.abs(bx)) * smooth(0.019, 0.025, dy + bx * 0.12) * smooth(0.036, 0.029, dy + bx * 0.12) : 0;
    hairAmt[i] = Math.max(h, brow * 0.6);
  }
  return hairAmt;
}

export async function mountAvatar(host, { onSelect = () => {}, onHover = () => {}, variant = 'male', skin = 1, mode = 'skin' } = {}) {
  const T = await three();
  const H = await loadHuman(variant);
  host.innerHTML = '';
  if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
  const canvas = document.createElement('canvas');
  canvas.className = 'avatar-canvas';
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', '3D human body coloured by share of training load. Arrow keys rotate, plus and minus zoom. A region list follows for keyboard and screen-reader selection.');
  canvas.style.cssText = 'width:100%;height:100%;display:block;touch-action:none;cursor:grab;border-radius:12px';
  host.append(canvas);
  const tip = document.createElement('div');
  tip.className = 'avatar-tip';
  tip.style.cssText = 'position:absolute;pointer-events:none;background:rgba(16,24,20,.92);color:#F2EFE9;border:1px solid rgba(255,255,255,.14);padding:6px 10px;border-radius:10px;font:400 11px/1.2 var(--vt-mono, monospace);letter-spacing:.04em;display:none;white-space:nowrap;z-index:2';
  host.append(tip);

  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.82;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const scene = new T.Scene();
  const pmrem = new T.PMREMGenerator(renderer);
  const envScene = roomEnvironment(T);
  const envRT = pmrem.fromScene(envScene, 0.04);
  scene.environment = envRT.texture;
  envScene.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
  const camera = new T.PerspectiveCamera(30, 1, 0.05, 50);
  const key = new T.DirectionalLight(0xfff4ea, 1.4);
  key.position.set(1.6, 3.2, 2.4); key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048); key.shadow.radius = 6; key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02;
  Object.assign(key.shadow.camera, { left: -1.2, right: 1.2, top: 2.2, bottom: -0.2, near: 0.5, far: 8 });
  scene.add(key);
  const fill = new T.DirectionalLight(0xdfe8ff, 0.35); fill.position.set(-2.5, 1.5, -1.5); scene.add(fill);
  const floor = new T.Mesh(new T.CircleGeometry(1.4, 64), new T.ShadowMaterial({ opacity: 0.22 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

  const REG = H.meta.regions, PARTS = H.meta.parts, NV = H.meta.vertices;
  const stature = H.meta.stature_m;
  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.BufferAttribute(H.position, 3));
  geo.setAttribute('normal', new T.BufferAttribute(H.normal, 3, true));
  const colors = new Float32Array(NV * 3);
  const colorAttr = new T.BufferAttribute(colors, 3); colorAttr.setUsage(T.DynamicDrawUsage);
  geo.setAttribute('color', colorAttr);
  const ids = new Float32Array(NV * 2);
  for (let i = 0; i < NV; i++) { ids[i * 2] = H.region[i] + 1; ids[i * 2 + 1] = H.part[i] + 1; }
  geo.setAttribute('pickId', new T.BufferAttribute(ids, 2));
  geo.setIndex(new T.BufferAttribute(H.index, 1));
  geo.computeBoundingSphere();
  const skinMat = new T.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.52, metalness: 0, sheen: 0.35, sheenRoughness: 0.7, sheenColor: new T.Color(0xffd6c4), clearcoat: 0.06, clearcoatRoughness: 0.55, envMapIntensity: 0.75 });
  // Hair (painted further down) is matte: no skin sheen or clear-coat, rougher, weaker highlights.
  skinMat.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float hair;\nvarying float vHair;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvHair = hair;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vHair;')
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.78, vHair);')
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
#ifdef USE_SHEEN
material.sheenColor *= 1.0 - vHair;
#endif
#ifdef USE_CLEARCOAT
material.clearcoat *= 1.0 - vHair;
#endif
material.specularColor *= 1.0 - 0.6 * vHair;`);
  };
  // Silhouette look: the same shading as the home figure — a dark body with a peach rim — where each
  // region's colour (vertex colour) is its load glow. The surface is smoothed into one calm shape.
  const glowMat = new T.ShaderMaterial({
    vertexColors: true,
    uniforms: { uBase: { value: new T.Vector3(...GLOW_BASE.map((c) => sRGBtoLinear(c))) }, uRim: { value: new T.Vector3(...[0xd8, 0xf0, 0xdc].map((c) => sRGBtoLinear(c))) }, uLight: { value: new T.Vector3(0.35, 0.5, 0.8).normalize() } },
    vertexShader: `varying vec3 vN; varying vec3 vV; varying vec3 vC;
      void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = -mv.xyz; vC = color; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uBase; uniform vec3 uRim; uniform vec3 uLight; varying vec3 vN; varying vec3 vV; varying vec3 vC;
      void main() {
        vec3 n = normalize(vN), v = normalize(vV);
        float ndv = max(dot(n, v), 0.0), fres = pow(1.0 - ndv, 2.6), lit = max(dot(n, uLight), 0.0);
        // Dark warm body with a peach outline (as on the home page); load glows from within in the
        // region's colour, strongest facing you, and brightens the outline over that region.
        vec3 col = uBase * (0.3 + 0.12 * lit) + uRim * fres * (0.22 + 0.3 * lit * lit);
        col += vC * (0.3 + 0.62 * ndv) + vC * fres * 0.35;
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }`,
  });
  // Smoothed positions for the silhouette (Taubin smoothing — no shrinking; eyes untouched).
  const posReal = H.position;
  let posSmooth = null;
  const smoothPositions = () => {
    const pos = new Float32Array(H.position), nb = Array.from({ length: NV }, () => []);
    for (let t = 0; t < H.index.length; t += 3) { const a = H.index[t], b = H.index[t + 1], c = H.index[t + 2]; nb[a].push(b, c); nb[b].push(a, c); nb[c].push(a, b); }
    const headRi = REG.indexOf('head'), fine = new Set(['hand', 'wrist', 'foot', 'ankle'].map((r) => REG.indexOf(r)));
    const iters = Array.from({ length: NV }, (_, i) => (H.kind[i] ? 0 : H.region[i] === headRi ? 8 : fine.has(H.region[i]) ? 1 : 4));
    const tmp = new Float32Array(NV * 3);
    for (let it = 0; it < 8; it++) for (const f of [0.5, -0.53]) {
      for (let i = 0; i < NV; i++) {
        if (iters[i] <= it || !nb[i].length) { tmp[i * 3] = pos[i * 3]; tmp[i * 3 + 1] = pos[i * 3 + 1]; tmp[i * 3 + 2] = pos[i * 3 + 2]; continue; }
        let x = 0, y = 0, z = 0; for (const j of nb[i]) { x += pos[j * 3]; y += pos[j * 3 + 1]; z += pos[j * 3 + 2]; }
        const n = nb[i].length;
        tmp[i * 3] = pos[i * 3] + f * (x / n - pos[i * 3]); tmp[i * 3 + 1] = pos[i * 3 + 1] + f * (y / n - pos[i * 3 + 1]); tmp[i * 3 + 2] = pos[i * 3 + 2] + f * (z / n - pos[i * 3 + 2]);
      }
      pos.set(tmp);
    }
    return pos;
  };
  const realNormals = geo.attributes.normal;
  let smoothNormals = null;
  function applyLookGeometry(glow) {
    if (glow) {
      if (!posSmooth) { posSmooth = smoothPositions(); const g2 = new T.BufferGeometry(); g2.setAttribute('position', new T.BufferAttribute(posSmooth, 3)); g2.setIndex(geo.index); g2.computeVertexNormals(); smoothNormals = g2.attributes.normal; }
      geo.setAttribute('position', new T.BufferAttribute(posSmooth, 3)); geo.setAttribute('normal', smoothNormals);
    } else { geo.setAttribute('position', new T.BufferAttribute(posReal, 3)); geo.setAttribute('normal', realNormals); }
    geo.computeBoundingSphere();
  }
  const mesh = new T.Mesh(geo, skinMat);
  mesh.castShadow = true; mesh.receiveShadow = true;
  scene.add(mesh);

  // Region membership (skin only): primary + secondary region with blend weight, so
  // borders fade instead of stepping. Centroids per region and side for camera focus.
  const eyeVerts = [];
  const skinVerts = [];
  const touches = REG.map(() => []); // vertices whose colour depends on region r
  const cent = REG.map(() => ({ l: [0, 0, 0, 0], r: [0, 0, 0, 0] }));
  for (let i = 0; i < NV; i++) {
    if (H.kind[i]) { eyeVerts.push(i); continue; }
    skinVerts.push(i);
    touches[H.region[i]].push(i);
    if (H.region2[i] !== H.region[i]) touches[H.region2[i]].push(i);
    const c = cent[H.region[i]][H.position[i * 3] >= 0 ? 'l' : 'r'];
    c[0] += H.position[i * 3]; c[1] += H.position[i * 3 + 1]; c[2] += H.position[i * 3 + 2]; c[3]++;
  }
  const touchVerts = touches.map((a) => Uint32Array.from(a));
  const centroid = (ri, side) => {
    const g = cent[ri], c = side === 'right' ? (g.r[3] ? g.r : g.l) : (g.l[3] ? g.l : g.r);
    if (g.l[3] && g.r[3] && !['hand', 'wrist', 'foot', 'ankle', 'achilles', 'elbow', 'knee'].includes(REG[ri])) {
      const n = g.l[3] + g.r[3]; return [(g.l[0] + g.r[0]) / n, (g.l[1] + g.r[1]) / n, (g.l[2] + g.r[2]) / n];
    }
    return c[3] ? [c[0] / c[3], c[1] / c[3], c[2] / c[3]] : [0, stature / 2, 0];
  };
  function paintEyes() {
    const centers = { l: [0, 0, 0, 0], r: [0, 0, 0, 0] };
    for (const i of eyeVerts) { const c = H.position[i * 3] >= 0 ? centers.l : centers.r; c[0] += H.position[i * 3]; c[1] += H.position[i * 3 + 1]; c[2] += H.position[i * 3 + 2]; c[3]++; }
    const lin = (rgb) => rgb.map(sRGBtoLinear);
    const sclera = lin([0xe6, 0xdd, 0xd2]), iris = lin([0x4f, 0x3b, 0x29]), pupil = lin([0x10, 0x0c, 0x0a]);
    for (const i of eyeVerts) {
      const c = H.position[i * 3] >= 0 ? centers.l : centers.r;
      const dx = H.position[i * 3] - c[0] / c[3], dy = H.position[i * 3 + 1] - c[1] / c[3], dz = H.position[i * 3 + 2] - c[2] / c[3];
      const f = dz / (Math.hypot(dx, dy, dz) || 1);
      colors.set(f > 0.95 ? pupil : f > 0.82 ? iris : sclera, i * 3);
    }
  }
  paintEyes();

  // GPU picking: region/part ids rendered with flat interpolation into a 1×1 target.
  const pickTarget = new T.WebGLRenderTarget(1, 1);
  const pickMat = new T.ShaderMaterial({
    glslVersion: T.GLSL3,
    vertexShader: 'in vec2 pickId; flat out vec2 vId; void main(){ vId = pickId; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: 'flat in vec2 vId; out vec4 outColor; void main(){ outColor = vec4(vId.x/255.0, mod(vId.y,256.0)/255.0, floor(vId.y/256.0)/255.0, 1.0); }',
  });
  const pickScene = new T.Scene(); pickScene.add(new T.Mesh(geo, pickMat));
  const pixel = new Uint8Array(4);
  function pick(clientX, clientY) {
    try {
      const r = canvas.getBoundingClientRect(), dpr = renderer.getPixelRatio();
      camera.setViewOffset(r.width * dpr, r.height * dpr, (clientX - r.left) * dpr, (clientY - r.top) * dpr, 1, 1);
      const tm = renderer.toneMapping; renderer.toneMapping = T.NoToneMapping;
      renderer.setRenderTarget(pickTarget); renderer.setClearColor(0x000000, 0); renderer.clear();
      renderer.render(pickScene, camera);
      renderer.setRenderTarget(null); camera.clearViewOffset(); renderer.toneMapping = tm;
      renderer.readRenderTargetPixels(pickTarget, 0, 0, 1, 1, pixel);
      if (!pixel[0]) return null;
      return { region: REG[pixel[0] - 1], part: PARTS[pixel[1] + pixel[2] * 256 - 1] };
    } catch { return null; }
  }

  // ---- Orbit camera ----------------------------------------------------------------------
  // Phones: a closer camera so the figure fills the narrower stage instead of floating in it.
  const home = { yaw: 0.35, pitch: 0.06, dist: (host.clientWidth && host.clientWidth < 560 ? 3.3 : 3.5) * (stature / 1.75), ty: stature * 0.52 };
  const target = new T.Vector3(0, home.ty, 0);
  const st = { yaw: home.yaw, pitch: home.pitch, dist: home.dist, auto: false, selected: null, hovered: null };
  const goal = { active: false };
  const clampPitch = (p) => Math.max(-0.5, Math.min(1.25, p));
  const clampDist = (d) => Math.max(0.55, Math.min(7, d));
  function placeCamera() {
    const cp = Math.cos(st.pitch);
    camera.position.set(target.x + st.dist * Math.sin(st.yaw) * cp, target.y + st.dist * Math.sin(st.pitch), target.z + st.dist * Math.cos(st.yaw) * cp);
    camera.lookAt(target);
  }
  let needsRender = true, raf = 0, alive = true;
  // The loop sleeps when nothing moves and wakes on demand, so an idle body map costs nothing.
  const kick = () => { if (!raf && alive) raf = requestAnimationFrame(loop); };
  const requestRender = () => { needsRender = true; kick(); };
  function resize() {
    const w = host.clientWidth || 300, h = host.clientHeight || 400;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); requestRender();
  }
  function loop() {
    raf = 0;
    if (!alive) return;
    if (!canvas.isConnected) { destroy(); return; }
    if (st.auto) { st.yaw += 0.005; needsRender = true; }
    if (goal.active) {
      const k = 0.14;
      let dy = goal.yaw - st.yaw; dy = Math.atan2(Math.sin(dy), Math.cos(dy));
      st.yaw += dy * k; st.pitch += (goal.pitch - st.pitch) * k; st.dist += (goal.dist - st.dist) * k; target.y += (goal.ty - target.y) * k; target.x += ((goal.tx ?? 0) - target.x) * k; target.z += ((goal.tz ?? 0) - target.z) * k;
      if (Math.abs(dy) < 0.002 && Math.abs(goal.pitch - st.pitch) < 0.002 && Math.abs(goal.dist - st.dist) < 0.003 && Math.abs(goal.ty - target.y) < 0.002 && Math.abs((goal.tx ?? 0) - target.x) < 0.002) goal.active = false;
      needsRender = true;
    }
    if (st.selected) { // pulse toward blue so selection never reads as a load colour
      const ri = REG.indexOf(st.selected), k = 0.22 + 0.18 * Math.sin(performance.now() / 260);
      const b = baseColor(st.selected), blue = [0x8f, 0xe3, 0xb9];
      setRegionColor(ri, b.map((c, i) => Math.round(c + (blue[i] - c) * k)));
      colorAttr.needsUpdate = true; needsRender = true;
    }
    if (needsRender) { placeCamera(); renderer.render(scene, camera); needsRender = false; }
    if (st.auto || goal.active || st.selected) kick();
  }

  // ---- Pointer & keyboard --------------------------------------------------------------------
  const pointers = new Map();
  let drag = null, moved = 0, pinch0 = null, lastHover = 0;
  canvas.addEventListener('pointerdown', (e) => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    goal.active = false; st.auto = false;
    if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch0 = { d: Math.hypot(a.x - b.x, a.y - b.y), dist: st.dist, my: (a.y + b.y) / 2 }; }
    drag = { x: e.clientX, y: e.clientY, pan: e.shiftKey || e.button === 2 };
    moved = 0; canvas.style.cursor = 'grabbing';
  });
  canvas.addEventListener('pointermove', (e) => {
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 2 && pinch0) {
      const [a, b] = [...pointers.values()];
      st.dist = clampDist(pinch0.dist * (pinch0.d / Math.max(1, Math.hypot(a.x - b.x, a.y - b.y))));
      const my = (a.y + b.y) / 2; target.y = Math.max(0.05, Math.min(stature, target.y + (my - pinch0.my) * 0.003)); pinch0.my = my;
      moved += 10; requestRender(); return;
    }
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      moved += Math.abs(dx) + Math.abs(dy);
      if (drag.pan) target.y = Math.max(0.05, Math.min(stature, target.y + dy * 0.003 * st.dist / 3));
      else { st.yaw -= dx * 0.008; st.pitch = clampPitch(st.pitch + dy * 0.006); }
      drag.x = e.clientX; drag.y = e.clientY; requestRender(); return;
    }
    const now = performance.now();
    if (now - lastHover > 40) { lastHover = now; hover(pick(e.clientX, e.clientY), e); }
  });
  const end = (e) => {
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch0 = null;
    if (drag && moved < 6 && e.type === 'pointerup') { const m = pick(e.clientX, e.clientY); select(m ? m.region : null, true, /^right /.test(m?.part || '') ? 'right' : 'left'); }
    if (!pointers.size) { drag = null; canvas.style.cursor = 'grab'; }
  };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('pointerleave', () => hover(null));
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  canvas.addEventListener('wheel', (e) => { e.preventDefault(); goal.active = false; st.dist = clampDist(st.dist * (1 + Math.sign(e.deltaY) * 0.1)); requestRender(); }, { passive: false });
  canvas.addEventListener('keydown', (e) => {
    const k = e.key;
    if (k === 'ArrowLeft') st.yaw += 0.15; else if (k === 'ArrowRight') st.yaw -= 0.15;
    else if (k === 'ArrowUp') st.pitch = clampPitch(st.pitch + 0.1); else if (k === 'ArrowDown') st.pitch = clampPitch(st.pitch - 0.1);
    else if (k === '+' || k === '=') st.dist = clampDist(st.dist * 0.9); else if (k === '-' || k === '_') st.dist = clampDist(st.dist * 1.1);
    else if (k === 'Escape') select(null, true);
    else return;
    e.preventDefault(); goal.active = false; st.auto = false; requestRender();
  });

  // ---- Colouring ---------------------------------------------------------------------------------
  let values = {}, labels = {};
  const look = { mode, skin: SKIN_TONES[skin]?.[1] || SKIN_TONES[1][1] };
  const setMaterial = () => { const glow = look.mode === 'glow'; mesh.material = glow ? glowMat : skinMat; applyLookGeometry(glow); };
  setMaterial();
  const baseColor = (region) => regionRgb(values[region] || 0, look);
  const regionLin = REG.map(() => [0, 0, 0]);
  const toLin = (rgb, lift = 0) => rgb.map((c) => sRGBtoLinear(c + (255 - c) * lift));
  // Baked occlusion darkens creases; skin in shadow turns slightly warmer (light scattered through it).
  const occl = new Float32Array(NV * 3).fill(1);
  if (H.ao) for (let i = 0; i < NV; i++) {
    const m = 0.42 + 0.58 * Math.pow(H.ao[i] / 255, 1.3);
    occl[i * 3] = Math.pow(m, 0.82); occl[i * 3 + 1] = m; occl[i * 3 + 2] = Math.pow(m, 1.12);
  }
  // Short hair and eyebrows, painted on the scalp from head-relative geometry (no extra mesh):
  // the hairline sits ~6.5 cm above the eyes at the front, above the ears at the sides and at the
  // nape behind, with a soft edge. Hair keeps its colour whatever the load tint.
  const hairAmt = hairMask(H);
  geo.setAttribute('hair', new T.BufferAttribute(hairAmt, 1));
  const HAIR = [0x3d, 0x2c, 0x21].map(sRGBtoLinear);
  function writeVerts(list) {
    for (const i of list) {
      const a = regionLin[H.region[i]], b = regionLin[H.region2[i]], t = H.blend[i] / 255;
      if (look.mode === 'glow') { for (let k = 0; k < 3; k++) colors[i * 3 + k] = a[k] + (b[k] - a[k]) * t; continue; }
      const h = hairAmt[i];
      for (let k = 0; k < 3; k++) colors[i * 3 + k] = ((a[k] + (b[k] - a[k]) * t) * (1 - h) + HAIR[k] * h) * occl[i * 3 + k];
    }
  }
  function setRegionColor(ri, rgb, lift = 0) { regionLin[ri] = toLin(rgb, lift); writeVerts(touchVerts[ri]); }
  function paint() {
    REG.forEach((name, ri) => { regionLin[ri] = toLin(baseColor(name), st.hovered === name && st.selected !== name ? (look.mode === 'glow' ? 0.22 : 0.16) : 0); });
    if (look.mode === 'glow') for (const i of eyeVerts) colors.set(toLin(GLOW_BASE), i * 3); else paintEyes();
    writeVerts(skinVerts);
    colorAttr.needsUpdate = true; requestRender();
  }
  function hover(hit, e) {
    const r = hit ? hit.region : null;
    if (r !== st.hovered) { st.hovered = r; paint(); onHover(r); }
    if (hit && e) {
      const box = host.getBoundingClientRect();
      const part = hit.part ? hit.part[0].toUpperCase() + hit.part.slice(1) : r;
      tip.textContent = `${part} — ${labels[r] || r}`;
      tip.style.left = `${Math.min(box.width - 240, e.clientX - box.left + 12)}px`; tip.style.top = `${e.clientY - box.top + 12}px`; tip.style.display = 'block';
    } else tip.style.display = 'none';
  }
  function select(region, user = false, side = 'left') {
    st.selected = region && st.selected === region && user ? null : region;
    paint();
    if (user) onSelect(st.selected);
    if (st.selected) focusRegion(st.selected, side);
  }
  function focusRegion(region, side = 'left') {
    const ri = REG.indexOf(region); if (ri < 0) return;
    const [cx, cy, cz] = centroid(ri, side);
    const backish = ['upper back', 'lower back', 'glute', 'hamstring', 'calf', 'achilles'].includes(region);
    const lateral = Math.abs(cx) > 0.25 ? Math.sign(cx) * 0.6 : 0;
    const wantYaw = (backish ? Math.PI : 0) + (lateral || 0.3) * (backish ? -1 : 1);
    let yaw = st.yaw; if (Math.abs(Math.atan2(Math.sin(wantYaw - yaw), Math.cos(wantYaw - yaw))) > Math.PI / 2.5) yaw = wantYaw;
    const small = ['hand', 'wrist', 'foot', 'ankle', 'achilles', 'elbow', 'head', 'neck', 'knee'].includes(region);
    Object.assign(goal, { yaw, pitch: region === 'foot' ? 0.35 : 0.05, dist: small ? 1.1 : Math.min(st.dist, 2.4), ty: Math.max(0.08, Math.min(stature - 0.08, cy)), tx: cx, tz: cz, active: true });
    kick();
  }

  const ro = new ResizeObserver(resize); ro.observe(host);
  resize(); paint(); kick();

  function destroy() {
    alive = false; cancelAnimationFrame(raf); ro.disconnect();
    geo.dispose(); skinMat.dispose(); glowMat.dispose(); pickMat.dispose(); pickTarget.dispose(); envRT.dispose(); pmrem.dispose(); renderer.dispose();
  }

  return {
    setValues(vals, labs = {}) { values = vals; labels = labs; paint(); },
    setLook({ mode: m, skin: s }) { if (m) { look.mode = m; setMaterial(); } if (s != null) look.skin = SKIN_TONES[s]?.[1] || look.skin; paint(); },
    select: (r) => select(r, false),
    view(name) {
      const map = { front: [0, 0.06], back: [Math.PI, 0.06], left: [Math.PI / 2, 0.06], right: [-Math.PI / 2, 0.06], top: [0.3, 1.1] };
      const [yaw, pitch] = map[name] || map.front;
      Object.assign(goal, { yaw, pitch, dist: home.dist, ty: home.ty, tx: 0, tz: 0, active: true }); st.auto = false; kick();
    },
    zoom(f) { goal.active = false; st.dist = clampDist(st.dist * f); requestRender(); },
    reset() { Object.assign(goal, { yaw: home.yaw, pitch: home.pitch, dist: home.dist, ty: home.ty, tx: 0, tz: 0, active: true }); st.auto = false; kick(); },
    autoRotate(on) { st.auto = on ?? !st.auto; goal.active = false; requestRender(); return st.auto; },
    snapshot() { renderer.render(scene, camera); return canvas.toDataURL('image/png'); },
    destroy,
  };
}
