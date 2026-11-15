// Exercise the actual clip-selection function with a minimal animation mixer.
const assert = require('assert');
const fs = require('fs');
const source = fs.readFileSync('software/pocket_pi/three_d_web/app.js','utf8');
const choose = source.slice(source.indexOf('function chooseClip()'), source.indexOf('function postEvent('));
const run = new Function('assert', `
let snapshot={animation:true,mood:'idle',emotion:'neutral'}, active=null, currentAction=null, staticPose=false;
let model={userData:{pocketPiClips:['Idle','Talk'].map(name=>({name}))}};
let time=7, resets=0;
let mixer={stopAllAction(){},clipAction(){return {reset(){return this},play(){return this}}},setTime(n){time=n;resets++}};
let window={pocketPi3D:{}};let THREE={LoopOnce:1};function fail(e){throw Error(e)};
${choose}
chooseClip(); assert.equal(time,7); assert.equal(window.pocketPi3D.clip,'Idle');
snapshot.animation=false;chooseClip();assert.equal(time,0);assert.equal(resets,1);
chooseClip();assert.equal(resets,1);
snapshot.animation=true;chooseClip();time=2;assert.equal(resets,1);
snapshot.animation=false;chooseClip();assert.equal(time,0);assert.equal(resets,2);
snapshot.animation=true;snapshot.mood='speak';chooseClip();assert.equal(window.pocketPi3D.clip,'Talk');
snapshot.animation=false;chooseClip();assert.equal(window.pocketPi3D.clip,'Idle');assert.equal(time,0);assert.equal(resets,3);
`);
run(assert);console.log('PASS animation off resets Idle to time zero; on resumes and later off resets again');
