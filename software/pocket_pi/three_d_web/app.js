import * as THREE from 'three';
import {GLTFLoader} from './vendor/GLTFLoader.js';
const report = (status, message='', diagnostics=null) => fetch('./status', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(diagnostics ? {status,diagnostics} : {status,message})}).catch(()=>{});
window.pocketPi3D = {ready:false,character:null,clip:null,fps:0,frames:0,animationTime:0,animation:false,visible:false,renderSize:[0,0],error:null};
let renderer, scene, camera, model, mixer, active, currentAction, token=0, snapshot={}, stopped=false, staticPose=false;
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
    dispose(model,mixer); model=g.scene; mixer=mx; scene.add(model);
    const bounds=new THREE.Box3().setFromObject(model), size=bounds.getSize(new THREE.Vector3()), center=bounds.getCenter(new THREE.Vector3());
    // Translate a parent, preserving tracks that animate the GLB root.
    scene.remove(model); const group=new THREE.Group();group.position.copy(center).multiplyScalar(-1);group.add(model);scene.add(group);
    // Dispose the entire previous group with the model on next replacement.
    model.userData.pocketPiGroup=group;
    camera.position.set(0,0,Math.max(size.x,size.y)*2.4);camera.lookAt(0,0,0);
    model.userData.pocketPiClips=g.animations; active=null; currentAction=null; staticPose=false; window.pocketPi3D.character=name;
    chooseClip();
    if (!stopped && !window.pocketPi3D.ready) {window.pocketPi3D.ready=true;report('ready');}
  } catch(e){if(generation===token)fail(e);}
}
function chooseClip() {
  if(!model)return;
  let name=snapshot.sleeping?'Sleep':snapshot.mood==='listen'?'Listen':snapshot.mood==='speak'?'Talk':snapshot.emotion==='wave'?'Wave':snapshot.emotion==='hop'?'Hop':'Idle';
  if(!snapshot.animation)name='Idle';
  if(active!==name) {
    const clip=model.userData.pocketPiClips.find(c=>c.name===name);
    if(!clip){fail('Missing clip: '+name);return;}
    mixer.stopAllAction();const action=mixer.clipAction(clip).reset();
    if(name==='Wave'||name==='Hop'){action.setLoop(THREE.LoopOnce,1);action.clampWhenFinished=true;}
    action.play(); currentAction=action;active=name;window.pocketPi3D.clip=name;
  }
  if (!snapshot.animation && !staticPose) {mixer.setTime(0);staticPose=true;}
  else if (snapshot.animation) staticPose=false;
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
function frame(now){requestAnimationFrame(frame);if(stopped)return;
  updateState(now);const interval=snapshot.mood==='think'?1000/15:1000/30;
  if(now-lastFrame<interval)return;const dt=lastFrame?Math.min((now-lastFrame)/1000,.1):0;lastFrame=now;
  if(!snapshot.active||snapshot.cleaning){window.pocketPi3D.visible=false;return;}
  try {const w=innerWidth,h=innerHeight;if(w<1||h<1)return;
    if(renderer.domElement.width!==w||renderer.domElement.height!==h){renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}
    if(snapshot.animation)mixer?.update(dt);renderer.render(scene,camera);
    frames++;if(now-lastFps>=1000){window.pocketPi3D.fps=frames*1000/(now-lastFps);frames=0;lastFps=now;}
    if (model && window.pocketPi3D.ready && !updateState.loading && snapshot.character === window.pocketPi3D.character && currentAction) {
      const d=window.pocketPi3D;
      d.frames++;d.animationTime=currentAction.time;d.animation=!!snapshot.animation;
      d.visible=document.visibilityState==='visible';d.renderSize=[renderer.domElement.width,renderer.domElement.height];
      if(now-lastDiagnostic>=1000){lastDiagnostic=now;const {character,clip,fps,frames,animationTime,animation,visible,renderSize}=d;
        report('ready','',{character,clip,fps,frames,animationTime,animation,visible,renderSize});}
    }
  }catch(e){fail(e);}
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
 document.addEventListener('visibilitychange',()=>{if(document.hidden)window.pocketPi3D.visible=false;});
 window.addEventListener('keydown',e=>{
   const type=e.ctrlKey&&e.key.toLowerCase()==='q'?'quit_app':
     e.shiftKey&&e.key==='Enter'?'animation_request':
     ({Escape:'escape',F11:'fullscreen',Enter:'chat',Tab:'next',' ':'listen',m:'menu',f:'favorite',c:'clean',t:'tilt_demo',d:'dark_demo',l:'light_demo'})[e.key];
   if(type){e.preventDefault();if(!e.repeat)postEvent(type);}
 });
 window.addEventListener('pagehide',()=>{stopped=true;token++;dispose(model,mixer);renderer.dispose();});
 requestAnimationFrame(frame);
}catch(e){fail(e);}
