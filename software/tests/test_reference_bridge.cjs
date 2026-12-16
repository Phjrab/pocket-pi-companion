// Exercise the shipped bridge with a controllable clock and local IPC fixture.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync('software/pocket_pi/three_d_web/reference_bridge.js', 'utf8');
global.window = new EventTarget();
global.document = Object.assign(new EventTarget(), {hidden:false});
let now = 0;
Object.defineProperty(global, 'performance', {value:{now:()=>now}, configurable:true});
const requests = [];
let state = {character:'chiikawa', presentation:'companion', mood:'idle',
  active:true, animation:true, generation:'current', inputEpoch:1};
global.fetch = async (url, options) => {
  requests.push({url, body:options.body ? JSON.parse(options.body) : null});
  return {ok:true, json:async()=>({...state})};
};
const canvas = Object.assign(new EventTarget(), {
  width:1080, height:1920, captured:null,
  setPointerCapture(id){this.captured=id},
  releasePointerCapture(){this.captured=null},
  hasPointerCapture(id){return id===this.captured},
  getBoundingClientRect(){return {left:10,top:20,width:400,height:200}},
});
function emit(target, type, fields) {
  target.dispatchEvent(Object.assign(new Event(type,{cancelable:true}), fields));
}
async function settle() { await new Promise(resolve=>setImmediate(resolve)); }

(async () => {
  const {createReferenceBridge} = await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
  const received = [];
  const bridge = createReferenceBridge(canvas, {character:'chiikawa',onState:s=>received.push(s)});
  try {
    assert.equal(bridge.start(),bridge.start());
    await bridge.start();
    assert.equal(requests.filter(r=>r.url==='./state').length,1);
    assert.deepEqual(requests.find(r=>r.url==='./status').body,{status:'ready',generation:'current'});
    assert.equal(received[0].presentation,'companion');
    emit(canvas,'pointerdown',{pointerId:3,isPrimary:true,button:0,clientX:11,clientY:120});
    assert.equal(canvas.captured,null);
    emit(canvas,'pointerdown',{pointerId:1,isPrimary:true,button:0,clientX:210,clientY:120});
    emit(canvas,'pointermove',{pointerId:1,clientX:900,clientY:-100});
    emit(canvas,'pointerup',{pointerId:1,clientX:210,clientY:120});
    emit(window,'keydown',{key:'Escape'});
    await settle();
    assert.deepEqual(requests.filter(r=>r.url==='./event').map(r=>r.body),[
      {type:'pointer_down',generation:'current',epoch:1,x:160,y:120}, {type:'pointer_move',generation:'current',epoch:1,x:319,y:0},
      {type:'pointer_up',generation:'current',epoch:1,x:160,y:120}, {type:'escape',generation:'current',epoch:1},
    ]);
    bridge.rendered({animationTime:0});
    now=500;bridge.rendered({animationTime:.5});
    now=1100;bridge.rendered({animationTime:1.1});
    await settle();
    assert.deepEqual(requests.at(-1).body.diagnostics.frameTiming,{count:2,p50Ms:500,p95Ms:600,maxMs:600});
    assert.deepEqual(requests.at(-1).body.diagnostics.renderSize,[1080,1920]);
    document.hidden=true;emit(document,'visibilitychange',{});
    bridge.rendered({animationTime:1.2});
    assert.equal(window.pocketPiReference.frames,3);
    assert.equal(window.pocketPiReference.frameTiming,null);
    state={...state, inputEpoch:2, active:false, presentation:'demo'};
    document.hidden=false;emit(document,'visibilitychange',{});
    await settle();
    const before=requests.length;
    emit(window,'keydown',{key:'Escape'});
    assert.equal(requests.length,before);
    assert.equal(received.at(-1).presentation,'demo');
    assert.equal(received.at(-1).active,false);
  } finally {
    bridge.close();
  }
  assert.equal(window.pocketPiReference.ready,false);
  console.log('PASS original ASCII bridge state, input, draw timing, pause and cleanup');
})().catch(error=>{console.error(error);process.exitCode=1});
