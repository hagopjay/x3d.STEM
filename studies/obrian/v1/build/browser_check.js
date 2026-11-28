// Headless check of the OBrian page: for each event, load it, step the month slider, read the witnesses. Writes receipts/browser.json.
// Usage: NODE_PATH=$(npm root -g) node build/browser_check.js http://127.0.0.1:8765/ OUTDIR   (needs playwright; software GL via SwiftShader)
const {chromium}=require('playwright'),fs=require('fs');
(async()=>{const [,,base,out]=process.argv;fs.mkdirSync(out,{recursive:true});
const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
const res={chromium:b.version(),xite:null,when:new Date().toISOString(),events:{}};
const p=await b.newPage({viewport:{width:1280,height:900}});let errs=[],http=[];
p.on('console',m=>{if(m.type()=='error'&&!/Failed to load resource/.test(m.text()))errs.push(m.text().slice(0,200))});p.on('pageerror',e=>errs.push(String(e).slice(0,200)));p.on('response',r=>{if(r.status()>=400)http.push(r.status()+' '+r.url().replace(base,''))});
const t0=Date.now();await p.goto(base+'index.html');
const ready=()=>p.waitForFunction(()=>/drag to orbit|Error/.test(document.getElementById('st').textContent),null,{timeout:240000});
await ready();res.load_ms_first=Date.now()-t0;res.xite=await p.evaluate(()=>X3D.X3D_ITE?.VERSION||(window.X3D&&X3D.getBrowser?'?':'?'));
for(const ev of ['2026','1997-98','2015-16','2010-11']){const t=Date.now();
 if(ev!='2026'){await p.evaluate(e=>document.querySelector(`#tabs button[data-e="${e}"]`).click(),ev);await p.waitForTimeout(500);await p.waitForFunction(()=>/drag to orbit|Error/.test(document.getElementById('st').textContent)&&!/fetching|parsing/.test(document.getElementById('st').textContent),null,{timeout:240000})}
 const ms=Date.now()-t;await p.waitForTimeout(3500);const n=await p.evaluate(()=>+document.getElementById('slider').max);
 const steps=[];for(const k of [0,Math.floor(n/2),n]){await p.evaluate(k=>{const s=document.getElementById('slider');s.value=k;s.dispatchEvent(new Event('input'))},k);await p.waitForTimeout(2500);steps.push(await p.evaluate(()=>document.getElementById('mlab').textContent))}
 await p.evaluate(()=>document.getElementById('v').scrollIntoView());await p.waitForTimeout(1500);await (await p.$('#v')).screenshot({path:`${out}/page-${ev}.png`});
 const w=await p.evaluate(()=>[...document.querySelectorAll('#w .c')].map(c=>({t:c.querySelector('span').innerText,v:c.querySelector('b').innerText.replace(/\n/g,' ')})));
 res.events[ev]={load_ms:ms,frames:n+1,months_stepped:steps,witnesses:w,pass:w.filter(x=>/PASS$/.test(x.v)).length,fail:w.filter(x=>/FAIL$/.test(x.v)).length,na:w.filter(x=>/N\/A$/.test(x.v)).length};console.log(ev,ms,'ms',res.events[ev].pass,'pass',res.events[ev].fail,'fail',steps.join(','))}
await p.evaluate(()=>window.scrollTo(0,0));await p.screenshot({path:`${out}/page-full.png`,fullPage:true});
res.console_errors=errs;res.http_errors=http;fs.writeFileSync(`${out}/browser.json`,JSON.stringify(res,null,1));console.log('errors',errs.length,'http',http.length);await b.close()})()
