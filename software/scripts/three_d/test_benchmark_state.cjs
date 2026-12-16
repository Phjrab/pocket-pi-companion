// Mocked scheduling/state checks only; no browser, vendor code or GPU measurement. Run from repository root.
const fs = require('fs');
const assert = require('assert');
const handlers = {}, raf = [], elements = {};
const morphs = ['Blink','Talk','Smile'].map(name => ({dataset:{morph:name},value:0}));
function el(id) { return elements[id] ||= {value:id==='character'?'chiikawa':'',textContent:'',clientWidth:1280,clientHeight:595,replaceChildren(){},appendChild(){},click(){}}; }
const document = {hidden:false,visibilityState:'visible',getElementById:el,querySelectorAll:()=>morphs,
 addEventListener:(k,f)=>handlers[k]=f,createElement:()=>({click(){}})};
const window = {addEventListener:(k,f)=>handlers[k]=f};
class Vector3 {copy(){return this} multiplyScalar(){return this}}
class Group {constructor(){this.position=new Vector3();this.rotation={y:0}}add(){}remove(){} traverse(f){f({geometry:{dispose(){}},material:{dispose(){}},morphTargetDictionary:{Blink:0,Talk:1,Smile:2},morphTargetInfluences:[0,0,0]})}}
class WebGLRenderer {constructor(){this.domElement={width:0,height:0,addEventListener(){},setPointerCapture(){}};this.info={render:{calls:5,triangles:9000},memory:{geometries:1,textures:0},programs:[]};this.renderLists={dispose(){}}}setPixelRatio(){}getPixelRatio(){return 1}setSize(w,h){this.domElement.width=w;this.domElement.height=h}render(){}dispose(){} getContext(){return {getExtension:()=>null,getParameter:()=> 'mock GPU'}}}
class AnimationMixer {stopAllAction(){}uncacheRoot(){}update(){}clipAction(){return {reset(){return this},play(){return this}}}}
class GLTFLoader {async loadAsync(){return {scene:new Group(),animations:['Idle','Wave','Hop','Listen','Talk','Sleep'].map(name=>({name}))}}}
const THREE = {WebGLRenderer,Scene:Group,Color:class{},HemisphereLight:class{},DirectionalLight:class{constructor(){this.position={set(){}}}},
 PerspectiveCamera:class{constructor(){this.position={set(){}}}lookAt(){}updateProjectionMatrix(){}},Group,AnimationMixer,Vector3,
 Box3:class{setFromObject(){return this}getSize(){return {x:2,y:2}}getCenter(){return new Vector3()}}};
const source=fs.readFileSync('software/scripts/three_d/benchmark.js','utf8').replace(/^import .*;\n/gm,'');
const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
(async()=>{
 await new AsyncFunction('THREE','GLTFLoader','document','window','fetch','requestAnimationFrame','ResizeObserver','Option','innerWidth','innerHeight','devicePixelRatio','navigator',source)(THREE,GLTFLoader,document,window,async()=>({ok:true,json:async()=>({assetSha256:{}})}),f=>raf.push(f),class{observe(){}},class{},1280,800,2,{userAgent:'state test'});
 assert(window.benchmarkReady);
 let now=0;
 async function pump(n){for(let i=0;i<n;i++){await Promise.resolve();await Promise.resolve();raf.shift()(now+=100);}}
 const run=window.startBenchmark();await pump(1000);await run;
 assert.equal(window.benchmarkResults.status,'complete');assert.deepEqual(window.benchmarkResults.results.map(r=>r.character),['chiikawa','hachiware','usagi']);
 for(const r of window.benchmarkResults.results){assert.equal(r.intervals,150);assert.equal(r.averageFps,10);assert.equal(r.frameMs.p95,100);assert.equal(r.elapsedMs,15000);}
 for(const reason of ['hidden','resize','clip','morph']) {
  document.hidden=false;
  const pending=window.startBenchmark();await pump(10);
  if(reason==='hidden'){document.hidden=true;handlers.visibilitychange()}
  if(reason==='resize')handlers.resize();
  if(reason==='clip'){el('clip').value='Talk';el('clip').onchange()}
  if(reason==='morph')morphs[0].oninput();
  await pending;assert.equal(window.benchmarkResults.status,'invalid',reason);
 }
 console.log('PASS mocked rAF state checks: 3-model batch, first interval exclusion, statistics, hidden/resize/clip/morph invalidation. No GPU performance measured.');
})().catch(e=>{console.error(e);process.exit(1)});
