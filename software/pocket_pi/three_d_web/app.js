import * as THREE from 'three';
import {loadTreeAtlas, treeRect, treeFrame} from './scene-tree.js';
import {GLTFLoader} from './vendor/GLTFLoader.js';
const report = (status, message='', diagnostics=null) => fetch('./status', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(diagnostics ? {status,diagnostics} : {status,message})}).catch(()=>{});
window.pocketPi3D = {ready:false,character:null,requestedClip:null,clip:null,fps:0,frames:0,animationTime:0,animation:false,visible:false,renderSize:[0,0],frameTiming:null,error:null};
let renderer, scene, camera, model, mixer, currentAction, token=0, snapshot={}, stopped=false, staticPose=false;
const FADE_SECONDS = 0.18;
const ONE_SHOTS = new Set(['Wave', 'Hop']);
let blend = null, currentClip = null, playedAction = null, playingAction = null;
let pendingEvent=Promise.resolve(), lastFrame=0, lastFps=0, frames=0, lastState=0, lastDiagnostic=0;
const themeNames = new Set(['attic', 'christmas', 'garden', 'seaside']);
const classicBackground = new THREE.Color('#e1e8eb');
const themeTextures = new Map();
let requestedTheme = 'classic';

function fitBackground(width, height) {
  const texture = scene.background;
  if (!texture?.isTexture || !width || !height) return;
  const aspect = texture.image.width / texture.image.height;
  const viewAspect = width / height;
  const x = Math.min(1, viewAspect / aspect);
  const y = Math.min(1, aspect / viewAspect);
  texture.repeat.set(x, y);
  texture.offset.set((1-x)/2, (1-y)/2);
}

async function chooseTheme(key) {
  const theme = themeNames.has(key) ? key : 'classic';
  if (theme === requestedTheme) return;
  requestedTheme = theme;
  if (theme === 'classic') {
    scene.background = classicBackground;
    return;
  }
  if (!themeTextures.has(theme)) {
    const loading = new THREE.TextureLoader().loadAsync('./themes/' + theme + '.webp')
      .then(texture => {
        texture.colorSpace = THREE.SRGBColorSpace;
        texture.name = theme;
        return texture;
      });
    themeTextures.set(theme, loading);
  }
  try {
    const texture = await themeTextures.get(theme);
    if (stopped || theme !== requestedTheme) return;
    scene.background = texture;
    fitBackground(innerWidth, innerHeight);
  } catch {
    themeTextures.delete(theme);
    if (theme === requestedTheme) scene.background = classicBackground;
  }
}

function fail(error) {if(stopped)return; stopped=true; window.pocketPi3D.ready=false; window.pocketPi3D.error=String(error); report('error',String(error));}
// Share the transparent atlas across all 96 poses. Changing a frame only
// updates UV coordinates; the fixed room and character keep their own textures.
let treeSprite = null, treeAtlasPending = false, treeAtlasFailed = false;

async function prepareTreeSprite() {
  treeAtlasPending = true;
  try {
    const atlas = await loadTreeAtlas();
    if (stopped) return;
    const texture = new THREE.Texture(atlas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.generateMipmaps = false;
    texture.minFilter = THREE.LinearFilter;
    texture.repeat.set(1/12, 1/8);
    texture.needsUpdate = true;
    treeSprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map:texture, transparent:true, depthWrite:false, toneMapped:false,
    }));
    treeSprite.renderOrder = -1;
    treeSprite.visible = false;
    scene.add(treeSprite);
  } catch {
    treeAtlasFailed = true;
  } finally {
    treeAtlasPending = false;
  }
}

function updateTree(theme, seconds, width, height) {
  if (theme !== 'christmas' || scene.background.name !== 'christmas') {
    if (treeSprite) treeSprite.visible = false;
    if (theme !== 'christmas') treeAtlasFailed = false;
    return;
  }
  if (!treeSprite) {
    if (!treeAtlasPending && !treeAtlasFailed) prepareTreeSprite();
    return;
  }
  const frameIndex = treeFrame(seconds);
  treeSprite.material.map.offset.set((frameIndex % 12)/12, (7-Math.floor(frameIndex/12))/8);
  const rect = treeRect(width, height);
  // Project the shared screen rectangle onto a plane beyond the character.
  // Opaque character pixels occlude it; translucent model parts draw over it.
  const depth = camera.far*.9;
  const worldPerPixel = 2*depth*Math.tan(camera.fov*Math.PI/360)/height;
  treeSprite.position.set((rect.x + rect.width/2 - width/2)*worldPerPixel,
                          (height/2 - rect.y - rect.height/2)*worldPerPixel,
                          camera.position.z - depth);
  treeSprite.scale.set(rect.width*worldPerPixel, rect.height*worldPerPixel, 1);
  treeSprite.visible = true;
}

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
    dispose(model,mixer); model=g.scene; mixer=mx;
    const bounds=new THREE.Box3().setFromObject(model), size=bounds.getSize(new THREE.Vector3()), center=bounds.getCenter(new THREE.Vector3());
    // Center first so the expression pivots around the body. The mixer still
    // owns the entire GLB subtree, including authored root and face tracks.
    const centerGroup = new THREE.Group();
    centerGroup.position.copy(center).multiplyScalar(-1);
    centerGroup.add(model);
    const poseGroup = new THREE.Group();
    poseGroup.add(centerGroup);
    scene.add(poseGroup);
    model.userData.pocketPiGroup = poseGroup;
    model.userData.bodyHeight = size.y;
    model.userData.faceChannels = [];
    model.traverse(mesh => {
      for (const [name, field] of [['Smile','smile'], ['Blink','blink'], ['Talk','mouth']]) {
        const index = mesh.morphTargetDictionary?.[name];
        if (index !== undefined) {
          model.userData.faceChannels.push({field, index, weights:mesh.morphTargetInfluences, original:0});
        }
      }
    });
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
// Add a body pose and the model's existing facial blend shapes over its clip.
const emotionPoses = {
  happy:        {smile:.85, bounce:.022, rate:1.2},
  excited:      {smile:1, mouth:.35, bounce:.065, sway:.07, rate:2},
  proud:        {smile:.62, pitch:-.15, yaw:.12},
  grateful:     {smile:.72, blink:.24, nod:.19, rate:.85},
  affectionate: {smile:.97, roll:.14, sway:.05, rate:.6},
  curious:      {roll:-.17, yaw:.24, mouth:.16, sway:.035, rate:.65},
  playful:      {smile:.9, yaw:-.22, sway:.15, bounce:.031, rate:1.4},
  shy:          {smile:.32, blink:.42, pitch:.15, yaw:-.29, roll:.09},
  surprised:    {mouth:.83, pitch:-.12, bounce:.054, rate:1.55},
  worried:      {mouth:.18, pitch:.09, roll:-.08, sway:.055, rate:1.8},
  sad:          {blink:.33, pitch:.22, roll:-.045},
  disappointed: {blink:.5, pitch:.16, yaw:.17, nod:.065, rate:.55},
  frustrated:   {mouth:.38, pitch:-.06, yaw:-.12, sway:.085, rate:2.65},
  relieved:     {smile:.46, blink:.58, pitch:-.055, nod:.06, rate:.47},
  calm:         {smile:.18, blink:.16, sway:.022, rate:.36},
  sleepy:       {blink:.86, pitch:.19, roll:.13, nod:.085, rate:.31},
};

const conversationPoses = {
  think: {yaw:.14, roll:-.09, blink:.19, nod:.055, rate:.41},
  error: {pitch:.09, roll:.055, mouth:.18, sway:.027, rate:.82},
  reply: {smile:.76, mouth:.16, nod:.105, rate:.92},
};

function restoreFace() {
  for (const channel of model?.userData.faceChannels || []) {
    if (channel.applied) {
      channel.weights[channel.index] = channel.original;
      channel.applied = false;
    }
  }
}

function applyEmotion(mood, seconds) {
  if (!model) return;
  const data = model.userData;
  const group = data.pocketPiGroup;
  const pose = emotionPoses[mood] || conversationPoses[mood];
  if (!pose) {
    group.rotation.set(0, 0, 0);
    group.position.y = 0;
    return;
  }
  const wave = Math.sin(seconds * Math.PI * 2 * (pose.rate || 1));
  group.rotation.set((pose.pitch || 0) + (pose.nod || 0) * (.5 + .5 * wave),
                     pose.yaw || 0, (pose.roll || 0) + (pose.sway || 0) * wave);
  group.position.y = data.bodyHeight * (pose.bounce || 0) * Math.abs(wave);
  for (const channel of data.faceChannels) {
    const amount = pose[channel.field];
    if (!amount) continue;
    channel.original = channel.weights[channel.index];
    channel.weights[channel.index] = channel.original + (1 - channel.original) * amount;
    channel.applied = true;
  }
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
  // A newly activated mixer track must capture the GLB's underlying weight.
  restoreFace();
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
    chooseTheme(s.theme);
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
let treeSeconds = 0, lastTreeTick = null;
function treeTime(now, playing) {
  if (!playing) treeSeconds = 0;
  else if (lastTreeTick !== null) treeSeconds += (now-lastTreeTick)/1000;
  lastTreeTick = playing ? now : null;
  return treeSeconds;
}

function frame(now) {
  requestAnimationFrame(frame);
  if (stopped) return;
  updateState(now);
  if (!snapshot.active || snapshot.cleaning || document.visibilityState !== 'visible') {
    window.pocketPi3D.visible = false;
    lastTreeTick = null;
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
      fitBackground(w,h);
    }
    const d = window.pocketPi3D;
    const measure = model && d.ready && !updateState.loading &&
                    snapshot.character === d.character && currentAction;
    if (!measure) resetFrameTiming();
    restoreFace();
    if (snapshot.animation) advanceAnimation(dt);
    applyEmotion(snapshot.animation ? snapshot.mood : null, now / 1000);
    updateTree(snapshot.theme, treeTime(now, snapshot.animation && snapshot.theme === 'christmas'), w, h);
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
 scene=new THREE.Scene();scene.background=classicBackground;scene.add(new THREE.HemisphereLight(0xffffff,0x788590,2.5));const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(3,5,4);scene.add(light);
 camera=new THREE.PerspectiveCamera(32,1,.01,100);camera.position.set(0,0,6);camera.lookAt(0,0,0);
 renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();fail('WebGL context lost');});
 renderer.domElement.onpointerdown=e=>{renderer.domElement.setPointerCapture(e.pointerId);postEvent('pointer_down',e)};
 renderer.domElement.onpointermove=e=>{if(e.buttons)postEvent('pointer_move',e)};
 renderer.domElement.onpointerup=e=>postEvent('pointer_up',e);
 renderer.domElement.onpointercancel=()=>postEvent('cancel');
 document.addEventListener('visibilitychange',()=>{if(document.hidden){window.pocketPi3D.visible=false;lastTreeTick=null;resetFrameTiming();}});
 window.addEventListener('keydown',e=>{
   const type=e.ctrlKey&&e.key.toLowerCase()==='q'?'quit_app':
     e.shiftKey&&e.key==='Enter'?'animation_request':
     ({Escape:'escape',F11:'fullscreen',Enter:'chat',Tab:'next',' ':'listen',m:'menu',f:'favorite',c:'clean',t:'tilt_demo',d:'dark_demo',l:'light_demo'})[e.key];
   if(type){e.preventDefault();if(!e.repeat)postEvent(type);}
 });
 window.addEventListener('pagehide',()=>{
   stopped=true;token++;dispose(model,mixer);
   for (const loading of themeTextures.values()) loading.then(texture=>texture.dispose(),()=>{});
   themeTextures.clear();
   if (treeSprite) {
     treeSprite.material.map.dispose();
     treeSprite.material.dispose();
     scene.remove(treeSprite);
   }
   renderer.dispose();
 });
 requestAnimationFrame(frame);
}catch(e){fail(e);}
