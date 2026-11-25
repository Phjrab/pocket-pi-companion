import * as THREE from 'three';
import {GLTFLoader} from './vendor/GLTFLoader.js';
const report = (status, message='', diagnostics=null) => fetch('./status', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(diagnostics ? {status,diagnostics} : {status,message})}).catch(()=>{});
window.pocketPi3D = {ready:false,character:null,requestedClip:null,clip:null,fps:0,frames:0,animationTime:0,animation:false,visible:false,renderSize:[0,0],frameTiming:null,error:null};
let renderer, scene, camera, model, mixer, currentAction, token=0, snapshot={}, stopped=false, staticPose=false;
const FADE_SECONDS = 0.18;
const ONE_SHOTS = new Set(['Wave', 'Hop']);
let blend = null, currentClip = null, playedAction = null, playingAction = null;
let pendingEvent=Promise.resolve(), lastFrame=0, lastFps=0, frames=0, lastState=0, lastDiagnostic=0;
function fail(error) {if(stopped)return; stopped=true; window.pocketPi3D.ready=false; window.pocketPi3D.error=String(error); report('error',String(error));}
function dispose(root, mx) {
  if (!root) return;
  mx?.stopAllAction(); mx?.uncacheRoot(root); scene.remove(root.userData.pocketPiGroup || root);
  const gs=new Set(), ms=new Set(), ts=new Set();
  root.traverse(o=>{if(o.geometry)gs.add(o.geometry);for(const m of [].concat(o.material||[])){ms.add(m);for(const v of Object.values(m))if(v?.isTexture)ts.add(v);}});
  ts.forEach(t=>{t.dispose();if(t.image?.close)t.image.close();});ms.forEach(m=>m.dispose());gs.forEach(g=>g.dispose());renderer.renderLists.dispose();
}
async function load(name) {
  const generation=++token;
  try {
    const g=await new GLTFLoader().loadAsync('./models/'+name+'.glb');
    const mx=new THREE.AnimationMixer(g.scene);
    if(generation!==token || stopped){dispose(g.scene,mx);return;}
    resetFrameTiming();
    dispose(model,mixer); model=g.scene; mixer=mx; scene.add(model);
    const bounds=new THREE.Box3().setFromObject(model), size=bounds.getSize(new THREE.Vector3()), center=bounds.getCenter(new THREE.Vector3());
    // Translate a parent, preserving tracks that animate the GLB root.
    scene.remove(model); const group=new THREE.Group();group.position.copy(center).multiplyScalar(-1);group.add(model);scene.add(group);
    // Dispose the entire previous group with the model on next replacement.
    model.userData.pocketPiGroup=group;
    camera.position.set(0,0,Math.max(size.x,size.y)*2.4);camera.lookAt(0,0,0);
    model.userData.pocketPiClips = new Map(g.animations.map(clip => [clip.name, clip]));
    currentClip = currentAction = blend = playedAction = playingAction = null;
    staticPose = false;
    window.pocketPi3D.character = name;
    mx.addEventListener('finished', event => {
      if (mixer === mx && event.action === currentAction) playingAction = null;
    });
    chooseClip();
    if (!stopped && !window.pocketPi3D.ready) {window.pocketPi3D.ready=true;report('ready');}
  } catch(e){if(generation===token)fail(e);}
}
function startClip(name, clip, immediate) {
  const action = mixer.clipAction(clip);
  // Preserve current weights when a new state interrupts an unfinished fade.
  const previous = blend ? [...blend.from.keys(), currentAction] : [currentAction];
  const from = new Map();
  for (const old of previous) {
    if (!old || old === action) continue;
    const weight = old.getEffectiveWeight();
    if (!immediate && weight > 0) from.set(old, weight);
    else old.stop();
  }
  const weight = !immediate && previous.includes(action) ? action.getEffectiveWeight() : 0;
  const once = ONE_SHOTS.has(name);
  // Returning to a loop that is still fading out keeps its sampled pose.
  if (once || immediate || weight <= 0) action.reset();
  action.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, once ? 1 : Infinity);
  action.clampWhenFinished = once;
  action.setEffectiveWeight(from.size ? weight : 1).play();
  blend = from.size ? {from, weight, elapsed: 0} : null;
  currentAction = action;
  currentClip = name;
  window.pocketPi3D.clip = name;
}
function chooseClip() {
  if (!model) return;
  const clips = model.userData.pocketPiClips;
  const idle = clips.get('Idle');
  if (!idle) { fail('Missing required clip: Idle'); return; }

  const requested = snapshot.animation ? snapshot.requestedClip || 'Idle' : 'Idle';
  window.pocketPi3D.requestedClip = requested;
  const actionKey = ONE_SHOTS.has(requested) && snapshot.actionId != null && clips.has(requested)
    ? JSON.stringify([requested, snapshot.actionId]) : null;
  let name = clips.has(requested) ? requested : 'Idle';
  let restart = false;
  if (!snapshot.animation) {
    if (!staticPose) {
      mixer.stopAllAction();
      startClip('Idle', idle, true);
      mixer.setTime(0);
      staticPose = true;
    }
    playingAction = null;
    return;
  }
  staticPose = false;
  if (ONE_SHOTS.has(name)) {
    if (actionKey === null || (actionKey === playedAction && actionKey !== playingAction)) {
      name = 'Idle';
    } else if (actionKey !== playedAction) {
      playedAction = playingAction = actionKey;
      restart = true;
    }
  }
  if (!ONE_SHOTS.has(name)) playingAction = null;
  if (name !== currentClip || restart) startClip(name, clips.get(name), false);
}
function advanceAnimation(dt) {
  if (blend) {
    blend.elapsed += dt;
    const amount = Math.min(1, blend.elapsed / FADE_SECONDS);
    for (const [old, weight] of blend.from) {
      if (amount === 1) old.stop();
      else old.setEffectiveWeight(weight * (1 - amount));
    }
    currentAction.setEffectiveWeight(blend.weight + (1 - blend.weight) * amount);
    if (amount === 1) blend = null;
  }
  mixer?.update(dt);
  if (ONE_SHOTS.has(currentClip) && playingAction === null) chooseClip();
}
function postEvent(type,e) {
  let payload={type};
  if(type.startsWith('pointer_')) {const b=renderer.domElement.getBoundingClientRect();payload.x=Math.max(0,Math.min(319,Math.floor((e.clientX-b.left)*320/b.width)));payload.y=Math.max(0,Math.min(239,Math.floor((e.clientY-b.top)*240/b.height)));}
  pendingEvent=pendingEvent.then(()=>fetch('./event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).catch(()=>{});
}
async function updateState(now) {
  if(now-lastState<200 || updateState.pending)return;lastState=now;updateState.pending=true;
  try {const r=await fetch('./state',{cache:'no-store'});if(!r.ok)throw Error('State '+r.status);const s=await r.json();snapshot=s;
    if(s.character && s.character!==window.pocketPi3D.character && s.character!==updateState.loading){updateState.loading=s.character;await load(s.character);updateState.loading=null;}
    chooseClip();
  } catch(e){fail(e);} finally {updateState.pending=false;}
}
// A report drains at most 120 completion gaps. Keep the last completion as
// the anchor for the next report, except across a suspension or model change.
const completionGaps = new Float64Array(120);
let previousCompletion = null, gapCount = 0, gapCursor = 0;

function resetFrameTiming() {
  previousCompletion = null;
  gapCount = gapCursor = 0;
  window.pocketPi3D.frameTiming = null;
}
function recordCompletion(at) {
  if (previousCompletion !== null) {
    const gap = at - previousCompletion;
    if (Number.isFinite(gap) && gap >= 0 && gap <= 86400000) {
      completionGaps[gapCursor] = gap;
      gapCursor = (gapCursor + 1) % completionGaps.length;
      gapCount = Math.min(gapCount + 1, completionGaps.length);
    }
  }
  previousCompletion = at;
}
function reportFrameTiming() {
  if (!gapCount) return null;
  const sorted = completionGaps.slice(0, gapCount).sort();
  const rank = fraction => sorted[Math.ceil(gapCount * fraction) - 1];
  const timing = {count:gapCount,p50Ms:rank(.5),p95Ms:rank(.95),maxMs:sorted[gapCount-1]};
  gapCount = gapCursor = 0;
  return timing;
}
function frame(now) {
  requestAnimationFrame(frame);
  if (stopped) return;
  updateState(now);
  if (!snapshot.active || snapshot.cleaning || document.visibilityState !== 'visible') {
    window.pocketPi3D.visible = false;
    resetFrameTiming();
    return;
  }
  const interval = snapshot.mood === 'think' ? 1000/15 : 1000/30;
  if (now - lastFrame < interval) return;
  const dt = lastFrame ? Math.min((now-lastFrame)/1000,.1) : 0;
  lastFrame = now;
  try {
    const w = innerWidth, h = innerHeight;
    if (w < 1 || h < 1) { resetFrameTiming(); return; }
    if (renderer.domElement.width !== w || renderer.domElement.height !== h) {
      resetFrameTiming();
      renderer.setSize(w,h); camera.aspect=w/h; camera.updateProjectionMatrix();
    }
    const d = window.pocketPi3D;
    const measure = model && d.ready && !updateState.loading &&
                    snapshot.character === d.character && currentAction;
    if (!measure) resetFrameTiming();
    if (snapshot.animation) advanceAnimation(dt);
    renderer.render(scene,camera);
    const completedAt = performance.now();
    frames++;
    if (now-lastFps >= 1000) { d.fps=frames*1000/(now-lastFps); frames=0; lastFps=now; }
    if (measure) {
      recordCompletion(completedAt);
      d.frames++; d.animationTime=currentAction.time; d.animation=!!snapshot.animation;
      d.visible=true; d.renderSize=[renderer.domElement.width,renderer.domElement.height];
      if (completedAt-lastDiagnostic >= 1000) {
        lastDiagnostic = completedAt;
        d.frameTiming = reportFrameTiming();
        const {character,clip,fps,frames,animationTime,animation,visible,renderSize,frameTiming} = d;
        report('ready','',{character,clip,fps,frames,animationTime,animation,visible,renderSize,frameTiming});
      }
    }
  } catch (e) { fail(e); }
}

try {
 renderer=new THREE.WebGLRenderer({antialias:false,powerPreference:'low-power'});renderer.setPixelRatio(1);renderer.outputColorSpace=THREE.SRGBColorSpace;document.body.appendChild(renderer.domElement);
 scene=new THREE.Scene();scene.background=new THREE.Color('#e1e8eb');scene.add(new THREE.HemisphereLight(0xffffff,0x788590,2.5));const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(3,5,4);scene.add(light);
 camera=new THREE.PerspectiveCamera(32,1,.01,100);camera.position.set(0,0,6);camera.lookAt(0,0,0);
 renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();fail('WebGL context lost');});
 renderer.domElement.onpointerdown=e=>{renderer.domElement.setPointerCapture(e.pointerId);postEvent('pointer_down',e)};
 renderer.domElement.onpointermove=e=>{if(e.buttons)postEvent('pointer_move',e)};
 renderer.domElement.onpointerup=e=>postEvent('pointer_up',e);
 renderer.domElement.onpointercancel=()=>postEvent('cancel');
 document.addEventListener('visibilitychange',()=>{if(document.hidden){window.pocketPi3D.visible=false;resetFrameTiming();}});
 window.addEventListener('keydown',e=>{
   const type=e.ctrlKey&&e.key.toLowerCase()==='q'?'quit_app':
     e.shiftKey&&e.key==='Enter'?'animation_request':
     ({Escape:'escape',F11:'fullscreen',Enter:'chat',Tab:'next',' ':'listen',m:'menu',f:'favorite',c:'clean',t:'tilt_demo',d:'dark_demo',l:'light_demo'})[e.key];
   if(type){e.preventDefault();if(!e.repeat)postEvent(type);}
 });
 window.addEventListener('pagehide',()=>{stopped=true;token++;dispose(model,mixer);renderer.dispose();});
 requestAnimationFrame(frame);
}catch(e){fail(e);}
