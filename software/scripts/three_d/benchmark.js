import * as THREE from 'three';
import { GLTFLoader } from '/vendor/GLTFLoader.js';

const $ = id => document.getElementById(id);
const characters = ['chiikawa', 'usagi', 'speaki', 'hachiware', 'kurimanju'];
const renderer = new THREE.WebGLRenderer({antialias: false, powerPreference: 'low-power'});
renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
$('view').appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color('#e1e8eb');
scene.add(new THREE.HemisphereLight(0xffffff, 0x788590, 2.5));
const light = new THREE.DirectionalLight(0xffffff, 3);
light.position.set(3, 5, 4); scene.add(light);
const camera = new THREE.PerspectiveCamera(32, 1, .01, 100);
camera.position.set(0, 0, 6); camera.lookAt(0, 0, 0);
const loader = new GLTFLoader();
let current, loadToken = 0, batch = null, phase = null, previous = null;
let contextLost = false;
const manifest = await fetch('/manifest.json').then(r => {if (!r.ok) throw Error('Manifest unavailable'); return r.json();});
window.benchmarkResults = {schemaVersion: 1, status: 'ready', results: []};
window.benchmarkReady = false;
function publish() { $('results').textContent = JSON.stringify(window.benchmarkResults, null, 2); }
function status(text) { $('status').textContent = text; }
function release(model) {
  if (!model) return;
  model.mixer.stopAllAction(); model.mixer.uncacheRoot(model.root);
  scene.remove(model.pivot);
  const geometries = new Set(), materials = new Set(), textures = new Set();
  model.root.traverse(o => {
    if (o.geometry) geometries.add(o.geometry);
    for (const m of [].concat(o.material || [])) {
      materials.add(m);
      for (const value of Object.values(m)) if (value?.isTexture) textures.add(value);
    }
  });
  textures.forEach(t => {t.dispose(); if (t.image?.close) t.image.close();});
  materials.forEach(m => m.dispose()); geometries.forEach(g => g.dispose());
  renderer.renderLists.dispose();
}
function controls(disabled) {
  for (const el of [$('character'), $('clip'), $('start'), ...document.querySelectorAll('[data-morph]')]) el.disabled = disabled;
}
function invalidate(reason) {
  if (!batch) return;
  batch.cancelled = true;
  if (phase) { const p = phase; phase = null; p.reject(Error(reason)); }
  window.benchmarkResults.status = 'invalid'; window.benchmarkResults.invalidReason = reason;
  publish(); status('측정 무효: ' + reason);
}
async function loadCharacter(name) {
  const token = ++loadToken;
  status(name + ' 로딩');
  const gltf = await loader.loadAsync('/models/' + name + '.glb');
  const root = gltf.scene, pivot = new THREE.Group(), offset = new THREE.Group();
  const mixer = new THREE.AnimationMixer(root);
  const model = {root, pivot, mixer, clips: gltf.animations, name};
  if (token !== loadToken) { release(model); throw Error('Stale model load'); }
  const box = new THREE.Box3().setFromObject(root), size = box.getSize(new THREE.Vector3());
  offset.position.copy(box.getCenter(new THREE.Vector3())).multiplyScalar(-1);
  offset.add(root); pivot.add(offset);
  release(current); current = model; scene.add(pivot);
  camera.position.set(0, 0, Math.max(size.x, size.y) * 2.4); camera.lookAt(0, 0, 0);
  $('clip').replaceChildren(...gltf.animations.map(c => new Option(c.name, c.name)));
  if (!gltf.animations.some(c => c.name === 'Idle')) throw Error('Missing Idle clip');
  $('clip').value = 'Idle'; playClip('Idle');
  status(name + ' · Idle 재생');
}
function playClip(name) {
  if (!current) return;
  const clip = current.clips.find(c => c.name === name);
  if (!clip) throw Error('Missing clip: ' + name);
  current.mixer.stopAllAction();
  current.root.traverse(o => o.morphTargetInfluences?.fill(0));
  document.querySelectorAll('[data-morph]').forEach(el => el.value = 0);
  current.mixer.clipAction(clip).reset().play();
}
function resize() {
  invalidate('viewport resized');
  const width = $('view').clientWidth, height = $('view').clientHeight;
  renderer.setSize(width, height); camera.aspect = width / height; camera.updateProjectionMatrix();
}
window.addEventListener('resize', resize); resize();
new ResizeObserver(() => {
  if (renderer.domElement.width !== $('view').clientWidth || renderer.domElement.height !== $('view').clientHeight) resize();
}).observe($('view'));
document.addEventListener('visibilitychange', () => {if (document.hidden) invalidate('document hidden');});
renderer.domElement.addEventListener('webglcontextlost', e => {e.preventDefault(); contextLost = true; invalidate('WebGL context lost'); status('WebGL context lost; reload required');});
function gpuInfo() {
  const gl = renderer.getContext(), ext = gl.getExtension('WEBGL_debug_renderer_info');
  return {vendor: gl.getParameter(gl.VENDOR), renderer: gl.getParameter(gl.RENDERER),
    unmaskedVendor: ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : null,
    unmaskedRenderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : null,
    version: gl.getParameter(gl.VERSION)};
}
function environment() {
  return {userAgent: navigator.userAgent, gpu: gpuInfo(), viewport: [innerWidth, innerHeight],
    renderSize: [renderer.domElement.width, renderer.domElement.height], devicePixelRatio,
    renderPixelRatio: renderer.getPixelRatio(), visibility: document.visibilityState,
    antialias: false, shadows: false, powerPreference: 'low-power'};
}
function collect(duration, measured) {
  return new Promise((resolve, reject) => {phase = {duration, measured, start: null, previous: null,
    intervals: [], maxCalls: 0, maxTriangles: 0, resolve, reject};});
}
function percentile(sorted, p) { return sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * p) - 1)]; }
window.startBenchmark = async () => {
  if (batch) throw Error('Benchmark already running');
  if (!window.benchmarkReady || document.hidden || contextLost) throw Error('Visible ready WebGL page required');
  const run = batch = {cancelled: false}; controls(true);
  window.benchmarkResults = {schemaVersion: 1, label: 'Independent viewer; no dialogue API', status: 'running',
    startedAt: new Date().toISOString(), warmupMs: 3000, measurementMs: 15000,
    environment: environment(), manifest, results: []}; publish();
  try {
    for (const name of characters) {
      if (run.cancelled) throw Error('Cancelled');
      $('character').value = name; await loadCharacter(name);
      if (run.cancelled) throw Error('Cancelled');
      status(name + ' warm-up 3초'); await collect(3000, false);
      status(name + ' 측정 15초'); const sample = await collect(15000, true);
      const sorted = sample.intervals.slice().sort((a,b) => a-b);
      const elapsedMs = sample.intervals.reduce((a,b) => a+b, 0);
      if (!sorted.length) throw Error('No frame intervals');
      window.benchmarkResults.results.push({character: name, clip: 'Idle', valid: true,
        assetSha256: manifest.assetSha256[name], intervals: sorted.length, elapsedMs,
        averageFps: sorted.length * 1000 / elapsedMs,
        frameMs: {p50: percentile(sorted, .50), p95: percentile(sorted, .95), p99: percentile(sorted, .99)},
        longFrames: {over33_333ms: sorted.filter(t => t > 1000/30).length, over50ms: sorted.filter(t => t > 50).length},
        rendererInfo: {render: {...renderer.info.render}, maxCalls: sample.maxCalls, maxTriangles: sample.maxTriangles,
          memory: {...renderer.info.memory}, programs: renderer.info.programs?.length}, environment: environment()});
      publish();
    }
    if (!run.cancelled) {window.benchmarkResults.status = 'complete'; status('5종 측정 완료');}
  } catch (e) {
    window.benchmarkResults.status = 'invalid';
    window.benchmarkResults.invalidReason ||= e.message;
    status('측정 무효: ' + window.benchmarkResults.invalidReason);
  } finally {
    window.benchmarkResults.finishedAt = new Date().toISOString();
    batch = null; phase = null; controls(false); publish();
  }
  return window.benchmarkResults;
};
$('start').onclick = () => window.startBenchmark().catch(e => status(e.message));
$('cancel').onclick = () => invalidate('operator cancelled');
$('character').onchange = () => {invalidate('character changed'); loadCharacter($('character').value).catch(e => status(e.message));};
$('clip').onchange = () => {invalidate('clip changed'); playClip($('clip').value);};
for (const el of document.querySelectorAll('[data-morph]')) el.oninput = () => {
  invalidate('morph changed'); if (!current) return; current.mixer.stopAllAction();
  current.root.traverse(o => {const index = o.morphTargetDictionary?.[el.dataset.morph]; if (index !== undefined) o.morphTargetInfluences[index] = Number(el.value);});
  status('수동 모프 QA · 클립 정지');
};
$('download').onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(window.benchmarkResults, null, 2)], {type:'application/json'}));
  const a = document.createElement('a'); a.href = url; a.download = 'three-d-benchmark.json'; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
let pointerX;
renderer.domElement.onpointerdown = e => {invalidate('view rotated'); pointerX = e.clientX; renderer.domElement.setPointerCapture(e.pointerId);};
renderer.domElement.onpointermove = e => {if (pointerX !== undefined && current) {current.pivot.rotation.y += (e.clientX-pointerX)*.008; pointerX = e.clientX;}};
renderer.domElement.onpointerup = renderer.domElement.onpointercancel = () => pointerX = undefined;
function animate(now) {
  requestAnimationFrame(animate);
  const dt = previous === null ? 0 : Math.min((now-previous)/1000, .1); previous = now;
  if (document.hidden || contextLost) return;
  try {current?.mixer.update(dt); renderer.render(scene, camera);}
  catch (e) {contextLost = true; invalidate('render failed: ' + e.message); status('Render failed; reload required: ' + e.message); return;}
  const p = phase;
  if (!p) return;
  if (p.start === null) p.start = now;
  if (p.measured && p.previous !== null) {
    p.intervals.push(now-p.previous); p.maxCalls = Math.max(p.maxCalls, renderer.info.render.calls);
    p.maxTriangles = Math.max(p.maxTriangles, renderer.info.render.triangles);
  }
  p.previous = now;
  if (now-p.start >= p.duration) {phase = null; p.resolve(p);}
}
requestAnimationFrame(animate);
try {await loadCharacter($('character').value); window.benchmarkReady = true; status('준비 완료 · 자동 측정 약 90초');}
catch (e) {status('초기화 실패: ' + e.message);}
publish();

window.addEventListener('pagehide', () => {invalidate('page closed'); ++loadToken; release(current); current = null; renderer.dispose();});
