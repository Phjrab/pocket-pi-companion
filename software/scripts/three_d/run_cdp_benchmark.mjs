// Node 22+; connect only to the dedicated, credential-free Pi test browser
// through an existing SSH loopback tunnel. Does not launch/close a browser.
import fs from 'node:fs/promises';
const output = process.argv[2];
if (!output) throw Error('Usage: node run_cdp_benchmark.mjs NEW_OUTPUT_DIRECTORY');
await fs.mkdir(output);
const tabs = await fetch('http://127.0.0.1:19222/json/list').then(r => r.json());
const tab = tabs.find(t => t.type === 'page' && t.url === 'http://127.0.0.1:18082/');
if (!tab) throw Error('Dedicated local benchmark tab missing');
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
let id = 0;
const pending = new Map(), exceptions = [], requests = [];
ws.onmessage = e => {
  const event = JSON.parse(e.data);
  if (event.id) {
    const item = pending.get(event.id);
    if (!item) return;
    pending.delete(event.id); clearTimeout(item.timer);
    event.error ? item.reject(Error(JSON.stringify(event.error))) : item.resolve(event.result);
  } else if (event.method === 'Runtime.exceptionThrown') exceptions.push(event.params);
  else if (event.method === 'Network.requestWillBeSent') requests.push(event.params.request.url);
};
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const requestId = ++id;
  const timer = setTimeout(() => { pending.delete(requestId); reject(Error('CDP deadline: '+method)); }, 180000);
  pending.set(requestId, {resolve, reject, timer});
  ws.send(JSON.stringify({id: requestId, method, params}));
});
const evaluate = async expression => {
  const response = await send('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
  if (response.exceptionDetails) throw Error(JSON.stringify(response.exceptionDetails));
  return response.result.value;
};
try {
  await send('Runtime.enable'); await send('Network.enable');
  await send('Page.bringToFront');
  const previousOrigin = await evaluate('performance.timeOrigin');
  await send('Page.reload', {ignoreCache: true});
  let ready;
  for (let n=0; n<150; n++) {
    ready = await evaluate('({origin:performance.timeOrigin,ready:window.benchmarkReady,focused:document.hasFocus(),size:[innerWidth,innerHeight],visible:document.visibilityState})');
    if (ready.origin !== previousOrigin && ready.ready && ready.focused && ready.visible === 'visible') break;
    await new Promise(r => setTimeout(r, 200));
  }
  if (ready.origin === previousOrigin || !ready.ready || !ready.focused || ready.visible !== 'visible' || ready.size[0] !== 1280 || ready.size[1] !== 800) throw Error('Physical viewer not ready at 1280x800: '+JSON.stringify(ready));
  await fs.writeFile(output+'/browser.json', JSON.stringify(await send('Browser.getVersion'), null, 2)+'\n');
  await fs.writeFile(output+'/initial.png', Buffer.from((await send('Page.captureScreenshot', {format:'png'})).data, 'base64'));
  const result = await evaluate('window.startBenchmark()');
  await fs.writeFile(output+'/result.json', JSON.stringify(result, null, 2)+'\n');
  await fs.writeFile(output+'/exceptions.json', JSON.stringify(exceptions, null, 2)+'\n');
  await fs.writeFile(output+'/page-requests.json', JSON.stringify([...new Set(requests)], null, 2)+'\n');
  await fs.writeFile(output+'/final.png', Buffer.from((await send('Page.captureScreenshot', {format:'png'})).data, 'base64'));
  console.log(JSON.stringify({status:result.status,renderSize:result.environment.renderSize,
    results:result.results.map(r => ({character:r.character,fps:r.averageFps,p95:r.frameMs.p95}))}));
  if (result.status !== 'complete' || result.results.map(r => r.character).join(',') !== 'chiikawa,hachiware,usagi' || exceptions.length) process.exitCode = 1;
} catch (error) {
  await fs.writeFile(output+'/driver-error.json', JSON.stringify({error:String(error),exceptions}, null, 2)+'\n');
  throw error;
} finally {
  for (const item of pending.values()) clearTimeout(item.timer);
  ws.close();
}
