// Fixed-fixture visual QA of the isolated local Pi viewer, never an app session.
import fs from 'node:fs/promises';
const output=process.argv[2];
if(!output) throw Error('Usage: node check_cdp_models.mjs NEW_OUTPUT_DIRECTORY');
await fs.mkdir(output);
const tabs=await fetch('http://127.0.0.1:19222/json/list').then(r=>r.json());
const tab=tabs.find(t=>t.type==='page'&&t.url==='http://127.0.0.1:18082/');
if(!tab)throw Error('Isolated benchmark tab missing');
const ws=new WebSocket(tab.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
let id=0;const pending=new Map(),errors=[];
ws.onmessage=e=>{const v=JSON.parse(e.data);if(v.id){const p=pending.get(v.id);if(p){pending.delete(v.id);clearTimeout(p.timer);v.error?p.reject(Error(JSON.stringify(v.error))):p.resolve(v.result)}}else if(v.method==='Runtime.exceptionThrown')errors.push(v.params)};
const send=(method,params={})=>new Promise((resolve,reject)=>{const key=++id;const timer=setTimeout(()=>{pending.delete(key);reject(Error('CDP deadline'))},15000);pending.set(key,{resolve,reject,timer});ws.send(JSON.stringify({id:key,method,params}))});
const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const records=[];
try{
  await send('Runtime.enable');await send('Page.bringToFront');
  if(!await evaluate('window.benchmarkReady && !document.hidden && document.hasFocus() && window.benchmarkResults.status !== "running"'))throw Error('Viewer is not available for QA');
  const capture=async name=>{
    const clip=await evaluate('(()=>{const r=document.querySelector("canvas").getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,scale:1}})()');
    const shot=await send('Page.captureScreenshot',{format:'png',clip,captureBeyondViewport:false});
    await fs.writeFile(output+'/'+name+'.png',Buffer.from(shot.data,'base64'));
  };
  for(const character of ['chiikawa','usagi','speaki','hachiware','kurimanju']){
    await evaluate(`(()=>{const s=document.getElementById('character');s.value=${JSON.stringify(character)};s.dispatchEvent(new Event('change'))})()`);
    let loaded=false;
    for(let i=0;i<100;i++){
      loaded=await evaluate(`document.getElementById('status').textContent === ${JSON.stringify(character+' · Idle 재생')}`);
      if(loaded)break;await wait(100);
    }
    if(!loaded)throw Error('Model did not load: '+character);
    const clips=await evaluate('Array.from(document.getElementById("clip").options,o=>o.value)');
    for(const clip of ['Idle','Wave','Hop','Listen','Talk','Sleep']){
      if(!clips.includes(clip))throw Error('Missing clip '+character+' '+clip);
      await evaluate(`(()=>{const s=document.getElementById('clip');s.value=${JSON.stringify(clip)};s.dispatchEvent(new Event('change'))})()`);
      await wait(350);await capture(character+'-'+clip+'-a');await wait(500);await capture(character+'-'+clip+'-b');
      records.push({character,clip,samples:[character+'-'+clip+'-a.png',character+'-'+clip+'-b.png']});
    }
    for(const morph of ['Blink','Talk','Smile']){
      await evaluate('document.querySelectorAll("[data-morph]").forEach(e=>{e.value=0;e.dispatchEvent(new Event("input"))})');
      await wait(150);await capture(character+'-morph-'+morph+'-0');
      await evaluate(`(()=>{const e=document.querySelector('[data-morph="${morph}"]');e.value=1;e.dispatchEvent(new Event('input'))})()`);
      await wait(150);await capture(character+'-morph-'+morph+'-1');
      records.push({character,morph,samples:[character+'-morph-'+morph+'-0.png',character+'-morph-'+morph+'-1.png']});
    }
  }
  await fs.writeFile(output+'/result.json',JSON.stringify({status:errors.length?'failed':'captured',scope:'30 clip pairs + 15 morph pairs; pixel/visual interpretation required',records,exceptions:errors},null,2)+'\n');
  console.log(JSON.stringify({pairs:records.length,exceptions:errors.length}));
  if(errors.length)process.exitCode=1;
}finally{for(const p of pending.values())clearTimeout(p.timer);ws.close()}
