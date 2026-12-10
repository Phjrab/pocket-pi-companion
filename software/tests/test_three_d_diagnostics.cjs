// Test the real render diagnostic loop with separate rAF and completion clocks.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync('software/pocket_pi/three_d_web/app.js','utf8').replaceAll('\r\n', '\n');
const frame = source.slice(source.indexOf('const completionGaps'), source.indexOf('\ntry {\n renderer=new THREE.WebGLRenderer'));
const run = new Function('assert', `
let snapshot={active:true,cleaning:false,animation:true,mood:'idle',character:'usagi'};
let stopped=false,lastFrame=0,lastFps=0,frames=0,lastDiagnostic=0,model=null;
let currentAction={time:0};
function advanceAnimation(dt){currentAction.time+=dt}
let window={pocketPi3D:{ready:false,character:null,clip:null,fps:0,frames:0}};
let clock=0, renderCost=0;
const performance={now:()=>clock};
let renderer={domElement:{width:800,height:600},render(){clock+=renderCost},setSize(){}};
let camera={updateProjectionMatrix(){}},scene={},innerWidth=800,innerHeight=600;
let document={visibilityState:'visible'}, sent=[];
function report(status,message,diagnostics){sent.push({status,diagnostics})}
function updateState(){};function requestAnimationFrame(){};function fail(e){throw e}
function restoreFace(){};function applyEmotion(){};function updateTree(){};function fitBackground(){}
${frame}
function tick(now,cost=0){clock=now;renderCost=cost;frame(now)}
tick(1200);assert.equal(sent.length,0);
model={};window.pocketPi3D.ready=true;window.pocketPi3D.character='usagi';window.pocketPi3D.clip='Idle';
updateState.loading='chiikawa';tick(1300);assert.equal(sent.length,0);
updateState.loading=null;tick(1400,5);assert.equal(sent.length,1);
assert.deepEqual(Object.keys(sent[0].diagnostics).sort(),['animation','animationTime','character','clip','fps','frameTiming','frames','renderSize','visible'].sort());
assert.equal(sent[0].diagnostics.frameTiming,null);
assert.equal(sent[0].diagnostics.animation,true);assert.equal(sent[0].diagnostics.visible,true);
assert.deepEqual(sent[0].diagnostics.renderSize,[800,600]);
tick(1800,15);assert.equal(sent.length,1);
tick(1820,500); // A throttled callback must not count as a render.
tick(2500,25);assert.equal(sent.length,2);assert.equal(sent[1].diagnostics.frames,3);
assert.deepEqual(sent[1].diagnostics.frameTiming,{count:2,p50Ms:410,p95Ms:710,maxMs:710});
snapshot.animation=false;currentAction.time=0;tick(3600);
assert.equal(sent[2].diagnostics.animationTime,0);assert.equal(sent[2].diagnostics.animation,false);
document.visibilityState='hidden';tick(4700);assert.equal(sent.length,3);assert.equal(window.pocketPi3D.visible,false);
document.visibilityState='visible';tick(5800);assert.equal(sent[3].diagnostics.frameTiming,null);
resetFrameTiming();
let at=0;
recordCompletion(at);
for(let i=1;i<=130;i++)recordCompletion(at+=i);
assert.deepEqual(reportFrameTiming(),{count:120,p50Ms:70,p95Ms:124,maxMs:130});
assert.equal(reportFrameTiming(),null);
recordCompletion(at+41);assert.deepEqual(reportFrameTiming(),{count:1,p50Ms:41,p95Ms:41,maxMs:41});
`);
run(assert);
console.log('PASS diagnostics: completed-render gaps, bounded windows, reset boundaries, static pose and optional timing');
