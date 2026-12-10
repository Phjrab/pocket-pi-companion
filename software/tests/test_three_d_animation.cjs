// Run the production state transitions with a controllable animation mixer.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync('software/pocket_pi/three_d_web/app.js', 'utf8');
const transitions = source.slice(source.indexOf('function restoreFace('), source.indexOf('function postEvent('));
const run = new Function('assert', `
const FADE_SECONDS = 0.18, ONE_SHOTS = new Set(['Wave','Hop']);
const THREE = {LoopOnce:1, LoopRepeat:2};
const window = {pocketPi3D:{}};
let snapshot = {animation:true,requestedClip:'Idle',actionId:null};
let currentAction, currentClip, blend, playedAction, playingAction, staticPose;
const clips = new Map(['Idle','Listen','Talk','Sleep','Wave','Hop'].map(name => [name,{name}]));
const model = {userData:{pocketPiClips:clips}};
const actions = new Map();
const mixer = {
  clipAction(clip) {
    if (!actions.has(clip.name)) actions.set(clip.name, {
      name:clip.name,time:0,weight:1,running:false,restarts:0,
      reset(){this.time=0;this.restarts++;return this},
      setLoop(loop){this.loop=loop;return this},
      setEffectiveWeight(weight){this.weight=weight;return this},
      getEffectiveWeight(){return this.weight},
      stop(){this.running=false;return this},
      play(){this.running=true;return this},
    });
    return actions.get(clip.name);
  },
  stopAllAction(){for (const action of actions.values()) action.stop()},
  setTime(time){for (const action of actions.values()) action.time=time},
  update(dt){for (const action of actions.values()) if(action.running) action.time+=dt},
};
function fail(e){throw Error(e)}
${transitions}
function request(clip, actionId=null, animation=true) {
  snapshot = {requestedClip:clip,actionId,animation};
  chooseClip();
}
const weights = () => [...actions.values()].filter(a=>a.running).reduce((sum,a)=>sum+a.weight,0);
request('Idle');
advanceAnimation(0.5);
assert.equal(currentAction.time,0.5);
assert.equal(currentAction.loop,THREE.LoopRepeat);
request('Listen');advanceAnimation(0.09);
assert.equal(actions.get('Idle').weight,0.5);
assert.equal(actions.get('Listen').weight,0.5);
request('Talk');advanceAnimation(0.09);
assert.equal(weights(),1);
assert.equal(actions.get('Listen').weight,0.25);
advanceAnimation(0.09);
assert.equal(currentAction.name,'Talk');
assert(!actions.get('Idle').running && !actions.get('Listen').running);
request('Sleep');advanceAnimation(0.18);
assert.equal(currentAction.loop,THREE.LoopRepeat);
advanceAnimation(0.42);
request('Idle');advanceAnimation(0.09);
const interruptedSleepTime = actions.get('Sleep').time;
request('Sleep');assert.equal(currentAction.time,interruptedSleepTime);
advanceAnimation(0.18);
request('Idle');advanceAnimation(0.18);
request('Wave',1);assert.equal(currentAction.loop,THREE.LoopOnce);
request('Wave',1);assert.equal(currentAction.restarts,1);
// The finished event clears playingAction after the sample completes.
playingAction=null;advanceAnimation(0.18);
assert.equal(currentAction.name,'Idle');
assert.equal(window.pocketPi3D.requestedClip,'Wave');
request('Wave',1);assert.equal(currentAction.name,'Idle');
request('Wave',2);assert.equal(currentAction.name,'Wave');
request('Idle');request('Wave',2);assert.equal(currentAction.name,'Idle');
request('Hop',3);assert.equal(currentAction.name,'Hop');
request('Hop',3,false);
assert.equal(currentAction.name,'Idle');
assert.equal(currentAction.time,0);
assert.deepEqual([...actions.values()].filter(a=>a.running).map(a=>a.name),['Idle']);
request('Hop',3,true);advanceAnimation(0.18);assert.equal(currentAction.name,'Idle');
assert.equal(currentAction.time,0.18);
clips.delete('Talk');request('Talk');assert.equal(currentAction.name,'Idle');
assert.equal(window.pocketPi3D.requestedClip,'Talk');
clips.delete('Idle');assert.throws(()=>request('Idle'),/Missing required clip/);
`);
run(assert);
console.log('PASS 3D transitions: looping, interrupted fades, one-shot completion, cancellation, static pose and missing clips');
