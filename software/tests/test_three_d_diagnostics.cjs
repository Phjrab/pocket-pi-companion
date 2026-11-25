// Exercise the real render loop's diagnostic timing and payload with mocks.
const assert = require('assert');
const fs = require('fs');
const source = fs.readFileSync('software/pocket_pi/three_d_web/app.js','utf8');
const frame = source.slice(source.indexOf('function frame(now)'), source.indexOf('\ntry {\n renderer='));
const run = new Function('assert', `
let snapshot={active:true,cleaning:false,animation:true,mood:'idle',character:'usagi'};
let stopped=false,lastFrame=0,lastFps=0,frames=0,lastDiagnostic=0,model=null;
let currentAction={time:0};function advanceAnimation(dt){currentAction.time+=dt}
let window={pocketPi3D:{ready:false,character:null,clip:null,fps:0,frames:0}};
let renderer={domElement:{width:800,height:600},render(){},setSize(){}};
let camera={updateProjectionMatrix(){}},scene={},innerWidth=800,innerHeight=600;
let document={visibilityState:'visible'}, sent=[];
function report(status,message,diagnostics){sent.push({status,diagnostics})}
function updateState(){};function requestAnimationFrame(){};function fail(e){throw e}
${frame}
frame(1200);assert.equal(sent.length,0);
model={};window.pocketPi3D.ready=true;window.pocketPi3D.character='usagi';window.pocketPi3D.clip='Idle';
updateState.loading='chiikawa';frame(1300);assert.equal(sent.length,0);
updateState.loading=null;frame(1400);assert.equal(sent.length,1);assert.deepEqual(Object.keys(sent[0].diagnostics).sort(),['animation','animationTime','character','clip','fps','frames','renderSize','visible'].sort());
assert.equal(sent[0].diagnostics.animation,true);assert.equal(sent[0].diagnostics.visible,true);assert.deepEqual(sent[0].diagnostics.renderSize,[800,600]);
frame(1900);assert.equal(sent.length,1);frame(2500);assert.equal(sent.length,2);assert.equal(sent[1].diagnostics.frames,3);
snapshot.animation=false;currentAction.time=0;frame(3600);assert.equal(sent[2].diagnostics.animationTime,0);assert.equal(sent[2].diagnostics.animation,false);
snapshot.active=false;frame(4700);assert.equal(sent.length,3);assert.equal(window.pocketPi3D.visible,false);
`);
run(assert);console.log('PASS diagnostics: loading omitted, one-second rate, bounded fields, static pose, inactive visibility');
