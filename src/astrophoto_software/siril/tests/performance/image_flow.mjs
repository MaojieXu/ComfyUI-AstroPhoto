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
try {
await page.goto('http://127.0.0.1:18189/')
await page.waitForFunction(()=>window.app?.graph&&window.LiteGraph?.registered_node_types.AstroPhotoImageSource,undefined,{timeout:30000})
await page.locator('.pi-globe').first().waitFor({timeout:20000})
await page.waitForTimeout(700)
await page.keyboard.press('Escape')
await page.locator('.pi-globe').first().click()
await page.waitForTimeout(400)
await page.getByText('Later',{exact:true}).last().click({timeout:1000}).catch(()=>{})
await page.evaluate(()=>app.graph.clear())
await page.getByText('Assets',{exact:true}).last().click()
await page.waitForTimeout(500)
const click = text=>page.getByText(text,{exact:true}).last().click()
const mark = name=>appendFile(resolve(work,'steps.jsonl'),JSON.stringify([Date.now(),name])+'\n')
if (await page.getByText('No assets match these conditions.',{exact:true}).count()) {
await page.locator('button[title="Add assets"],button[aria-label="Add assets"]').first().click()
await click('Import media')
await click('Single images')
await mark('selection')
await page.locator('input[type=file][multiple][aria-label]').last().setInputFiles(String.raw`C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit`)
await click('Check files')
await click('Enter details')
await mark('details')
await page.getByText('Import images (1)',{exact:true}).waitFor()
await mark('confirm')
await click('Import images (1)')
await page.getByText('Images',{exact:true}).last().waitFor()
await mark('returned')
}
await page.waitForFunction(()=>/Images\s+1\b/.test(document.body.innerText))
await mark('count')
await click('Images')
const row=page.getByText(/NA Nebula DSW/).first()
await row.waitFor()
await mark('listed')
await row.hover()
await mark('hover')
await page.waitForTimeout(700)
await page.evaluate(()=>{app.canvas.ds.scale=1;app.canvas.ds.offset[0]=0;app.canvas.ds.offset[1]=0})
await mark('drag')
await row.dragTo(page.locator('#graph-canvas'),{targetPosition:{x:500,y:220}})
await page.waitForFunction(()=>app.graph._nodes.some(n=>n.type==='AstroPhotoImageSource'))
await mark('dropped')
console.log(await page.evaluate(()=>{
const n=window.inputNode=app.graph._nodes.find(n=>n.type==='AstroPhotoImageSource')
const out=window.outputNode=LiteGraph.createNode('AstroPhotoSirilImageAutoStretch')
out.pos=[970,210]
app.graph.add(out)
n.connect(0,out,0)
return [n.pos,n.widgets.map(w=>[w.name,w.value]),out.widgets.map(w=>w.name)]
}))
await mark('linked')
await page.waitForTimeout(900)
await appendFile(resolve(work,'graph.jsonl'),JSON.stringify(await page.evaluate(()=>app.graph.serialize()))+'\n')
const view=page.locator('.ap-node-view:has(.reset-parameters)').first()
const toggle=view.locator('.preview-toggle')
page.on('response',async r=>{if(/prompt$|nodes\/render/.test(r.url())) console.log(r.status(),r.url(),r.headers()['x-astrophoto-pixel-format'],r.status()>=400?(await r.text()).slice(0,500):'')})
console.log(await page.evaluate(()=>[inputNode.widgets.map(w=>[w.name,w.value]),outputNode.inputs[0].link,document.querySelectorAll('.ap-node-view').length]))
await page.evaluate(()=>{
const put=CanvasRenderingContext2D.prototype.putImageData
window.events=[]
CanvasRenderingContext2D.prototype.putImageData=function(...args){
put.apply(this,args)
if(this.canvas.matches('.ap-node-view:has(.reset-parameters) .picture canvas')&&args[2]+(args[6]??args[0].height)>=this.canvas.height){
events.push([Date.now(),this.canvas.width,this.canvas.height])
requestAnimationFrame(()=>requestAnimationFrame(()=>events.at(-1).push(Date.now())))
}
}
})
await page.evaluate(()=>{
window.timings=[]
const mark=(name,data)=>timings.push([performance.timeOrigin+performance.now(),name,data])
const fetch=window.fetch.bind(window)
window.fetch=async(...args)=>{
 const url=new URL(args[0].url||args[0],location.href).pathname
 if(!/history|prompt|nodes\/render/.test(url))return fetch(...args)
 mark('send',url)
 const res=await fetch(...args)
 mark('headers',[url,res.status,res.headers.get('x-astrophoto-pixel-format')])
 if(url.endsWith('nodes/render')){
 const read=res.arrayBuffer.bind(res)
 res.arrayBuffer=async()=>{const buf=await read();mark('pixels',buf.byteLength);return buf}
 }
 return res
}
const serialize=app.graphToPrompt.bind(app)
app.graphToPrompt=async(...args)=>{mark('serialize');const p=await serialize(...args);mark('serialized');return p}
})
await mark('trigger')
if(await toggle.getAttribute('aria-expanded')==='false')await toggle.click()
else console.log(await view.locator('button').evaluateAll(bs=>bs.map(b=>[b.title,b.className.slice(0,22)])))
await page.waitForFunction(()=>events.at(-1)?.length===4,null,{timeout:20000})
await mark('first')
for(const bg of [.29,.31,.33,.37]){
 const prev=await page.evaluate(()=>events.length)
 await mark('target '+bg)
 await page.evaluate(bg=>{
 const w=outputNode.widgets.find(w=>w.name==='targetbg')
 w.value=bg
 w.callback?.(bg,app.canvas,outputNode,outputNode.pos)
 },bg)
 await page.waitForFunction(prev=>events.length>prev&&events.at(-1)?.length===4,prev,{timeout:12000})
}
await appendFile(resolve(work,'draws.jsonl'),JSON.stringify(await page.evaluate(()=>events))+'\n')
console.log(await page.evaluate(()=>events))
const center=await view.locator('.picture canvas').first().evaluate(el=>{
const ctx=el.getContext('2d')
const pixels=ctx.getImageData(3070,2248,512,512).data
return {width:el.width,height:el.height,kind:pixels.constructor.name,values:Array.from(pixels.filter((_,i)=>i%4===0))}
})
if(center.width!==6652||center.height!==5008||center.kind!=='Uint8ClampedArray')throw Error('Invalid canvas')
await appendFile(resolve(work,'center.bin'),Buffer.from(center.values))
await view.locator('button[title="Display settings"]').click()
for(const mode of ['Normal','Strong','None','Normal','Strong']){
const prev=await page.evaluate(()=>events.length)
await mark('display '+mode)
await page.locator('.mode-toggle').getByText(mode,{exact:true}).click()
await page.waitForFunction(prev=>events.length>prev&&events.at(-1)?.length===4,prev)
}
await page.keyboard.press('Escape')
await appendFile(resolve(work,'display.jsonl'),JSON.stringify(await page.evaluate(()=>[events,timings]))+'\n')
await page.screenshot({path:resolve(work,'display.png')})
const {execFileSync}=await import('node:child_process')
const ids=await page.evaluate(()=>[inputNode.id,outputNode.id])
execFileSync(resolve(process.env.USERPROFILE,'.local/bin/uv.exe'),['run','--no-sync','python','src/astrophoto_software/siril/tests/performance/image_client.py',work,...ids.map(String)],{stdio:'inherit',env:{...process.env,UV_CACHE_DIR:resolve('.artifact/image-uv')}})
console.log(await view.locator('button').evaluateAll(bs=>bs.map(b=>[b.title,b.getAttribute('aria-label')])))
await mark('formal')
const submitted=page.waitForResponse(r=>r.url().endsWith('/api/prompt')&&r.request().method()==='POST')
await page.evaluate(()=>app.queuePrompt(0,1))
const id=(await (await submitted).json()).prompt_id
let formal
for(let i=0;i<150;i++){
 const response=await page.request.get('http://127.0.0.1:18189/api/history/'+id)
 formal=(await response.json())[id]
 if(formal)break
 await page.waitForTimeout(100)
}
if(!formal?.status.completed || formal.outputs[ids[1]].astrophoto_result[0].kind!=='output')throw Error('Formal result missing')
await appendFile(resolve(work,'formal.jsonl'),JSON.stringify(formal)+'\n')
await mark('formal done')
} catch(e){await inspect(); throw e} finally{await browser.close()}
