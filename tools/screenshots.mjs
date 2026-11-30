// Retake the README screenshots from a running app: headless Chrome via the DevTools protocol, fresh profile, English.
// Usage: node tools/screenshots.mjs docs/screenshots /tmp/shot-profile < tools/screenshots.json
// Needs Google Chrome (macOS path below) and Node ≥ 22. Setup shot: python3 tools/mock_setup_server.py 8767 first.
import {spawn} from 'node:child_process'; import fs from 'node:fs';
const [,, out, prof] = process.argv;
const C='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const ch=spawn(C,['--headless=new','--remote-debugging-port=9333',`--user-data-dir=${prof}`,'--lang=en-US','--accept-lang=en-US','--hide-scrollbars','--use-angle=swiftshader','--enable-unsafe-swiftshader','about:blank'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let tabs; for(let i=0;i<50;i++){try{tabs=await (await fetch('http://127.0.0.1:9333/json')).json();break}catch{await sleep(200)}}
const ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl); await new Promise(r=>ws.onopen=r);
let id=0; const wait=new Map(); ws.onmessage=e=>{const m=JSON.parse(e.data); if(wait.has(m.id)){wait.get(m.id)(m);wait.delete(m.id)}};
const cmd=(method,params={})=>new Promise(r=>{wait.set(++id,r);ws.send(JSON.stringify({id,method,params}))});
const js=async expr=>(await cmd('Runtime.evaluate',{expression:expr,awaitPromise:true,returnByValue:true})).result?.result?.value;
const shots=JSON.parse(fs.readFileSync(0,'utf8'));
for(const s of shots){
  await cmd('Emulation.setDeviceMetricsOverride',{width:s.w||1400,height:s.h||900,deviceScaleFactor:s.dpr||1,mobile:!!s.mobile});
  await cmd('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:s.scheme||'dark'}]});
  await cmd('Page.navigate',{url:s.url||'http://localhost:8765/'+s.hash}); await sleep(1500);
  await js('location.reload()'); await sleep(s.load||3000);
  for(const a of s.actions||[]){ if(typeof a==='number') await sleep(a); else console.log(s.name, await js(a)); }
  const r=await cmd('Page.captureScreenshot',{format:'png'}); fs.writeFileSync(`${out}/${s.name}.png`,Buffer.from(r.result.data,'base64')); console.log('saved',s.name);
}
ch.kill(); process.exit(0);
