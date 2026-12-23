import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { appendFile } from 'node:fs/promises'
const require = createRequire(new URL('../../../../frontend/package.json', import.meta.url))
const { chromium } = require('playwright')
const work = resolve(process.argv[2])
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: {width: 1600, height: 1050} })
page.setDefaultTimeout(5000)
page.on('pageerror', e=>console.log(e.message))
page.on('response', async r=>{if(r.url().includes('astrophoto/v1/')&&r.status()>=400)console.log(r.url(),(await r.text()).slice(0,350))})
async function inspect(){
 console.log((await page.locator('body').innerText()).slice(-680))
 console.log(await page.locator('button:visible').evaluateAll(els=>els.map(b=>b.title||b.getAttribute('aria-label')||b.innerText||b.className).map(x=>x.slice(0,35)).slice(-35)))
}
import {readFile} from 'node:fs/promises'
const graph=JSON.parse(await readFile(resolve(work,'graph.jsonl'),'utf8'))
let runtime
let prompts=0
page.on('request',r=>{
 runtime=r.headers()['x-astrophoto-runtime-id']||runtime
 if(r.url().endsWith('/api/prompt')&&r.method()==='POST')prompts++
})
async function automatic(value){
console.log('automatic',value,await page.evaluate(async({runtime,value})=>{
 const headers={'X-AstroPhoto-Local':'1','X-AstroPhoto-Runtime-ID':runtime,'Content-Type':'application/json'}
 const path='/api/astrophoto/v1/settings/environment'
 const info=await(await fetch(path,{headers})).json()
 const res=await fetch(path,{headers,method:'PATCH',body:JSON.stringify({expected_revision:info.revision,changes:{node_auto_preview:value}})})
 const result=await res.json()
 if(!res.ok)throw Error(JSON.stringify(result))
 return result.values.node_auto_preview
},{runtime,value}))
}
async function load(){
await page.goto('http://127.0.0.1:18189/')
await page.waitForFunction(()=>window.app?.graph&&window.LiteGraph?.registered_node_types.AstroPhotoImageSource,undefined,{timeout:30000})
await page.locator('.pi-globe').first().waitFor({timeout:20000})
await page.waitForTimeout(900)
await page.keyboard.press('Escape')
await page.locator('.pi-globe').first().click()
await page.waitForTimeout(400)
await page.getByText('Later',{exact:true}).last().click({timeout:1000}).catch(()=>{})
}
try{
await load()
await automatic(false)
await page.reload()
await page.waitForFunction(()=>window.app?.graph&&window.LiteGraph?.registered_node_types.AstroPhotoImageSource,undefined,{timeout:25000})
await page.waitForTimeout(1500)
await page.keyboard.press('Escape')
await page.evaluate(graph=>app.loadGraphData(graph),graph)
await page.waitForTimeout(900)
const view=page.locator('.ap-node-view:has(.reset-parameters)').first()
const source=page.locator('.ap-node-view:not(:has(.reset-parameters))').first()
for (const node of [source,view]){
 const started=Date.now()
 const toggle=node.locator('.preview-toggle')
 if(await toggle.getAttribute('aria-expanded')==='false')await toggle.click()
 await page.waitForTimeout(300)
 if(!await node.locator('.picture canvas').count())await node.locator('button[title="Refresh preview"]').click()
 await node.locator('.picture canvas').first().waitFor({timeout:15000})
 await node.getByText('6652×5008',{exact:true}).first().waitFor({timeout:15000})
 await appendFile(resolve(work,'reopen-ui.jsonl'),JSON.stringify([Date.now(),node===source?'source':'result',Date.now()-started,prompts])+'\n')
}
const before=prompts
await page.evaluate(()=>{
 const n=app.graph._nodes.find(n=>n.type.includes('Siril'))
 const w=n.widgets.find(w=>w.name==='targetbg')
 w.value=.35
 w.callback(.35,app.canvas,n,n.pos)
})
await page.waitForTimeout(900)
if(prompts!==before)throw Error('Unexpected automatic trial')
const result=page.waitForResponse(r=>r.url().endsWith('nodes/render'))
await view.locator('button[title="Refresh preview"]').click()
if(!(await result).ok()||prompts!==before+1)throw Error('Manual trial failed')
await view.getByText(/Loading/).first().waitFor({state:'hidden'})
await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true)))))
console.log('manual ok',prompts)
await page.screenshot({path:resolve(work,'reopen.png')})
await page.evaluate(()=>{
 const n=app.graph._nodes.find(n=>n.type.includes('Siril'))
 const w=n.widgets.find(w=>w.name==='targetbg')
 w.value=.25
 w.callback(.25,app.canvas,n,n.pos)
})
await page.waitForTimeout(500)
const {execFileSync}=await import('node:child_process')
execFileSync(resolve(process.env.USERPROFILE,'.local/bin/uv.exe'),['run','--no-sync','python','src/astrophoto_software/siril/tests/performance/image_client.py',work,'1','2','--refresh'],{stdio:'inherit',env:{...process.env,UV_CACHE_DIR:resolve('.artifact/image-uv')}})
await automatic(true)
} catch(e){await inspect();throw e} finally{await browser.close()}
