/** Run against trace_host.py with a fresh browser, no user workflows. */
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { appendFile } from 'node:fs/promises'
import assert from 'node:assert/strict'
const require = createRequire(new URL('../../../../frontend/package.json', import.meta.url))
const { chromium } = require('playwright')
const work = resolve(process.argv[2])
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: {width: 1500, height: 950} })
try {
  await page.goto('http://127.0.0.1:' + (process.env.TEST_PORT || 18189) + '/')
  await page.waitForFunction(() => window.app?.graph && window.LiteGraph?.registered_node_types.AstroPhotoSirilAutoStretch)
  await page.locator('.pi-globe').first().waitFor()
  await page.waitForTimeout(500)
  await page.keyboard.press('Escape')
  await page.evaluate(() => {
    const graph = app.graph
    graph.clear()
    app.canvas.ds.scale = 1
    app.canvas.ds.offset[0] = app.canvas.ds.offset[1] = 0
    const add = (type, x) => {
      const node = LiteGraph.createNode('AstroPhoto'+type)
      node.pos = [x, 150]
      graph.add(node)
      return node
    }
    window.inputNode = add('FileSource', 120)
    window.outputNode = add('SirilAutoStretch', 600)
    inputNode.connect(0,outputNode,0)
    window.setField = (node, name, value) => {
      const w = node.widgets.find(w => w.name === name)
      w.value = value
      w.callback?.(value,app.canvas,node,node.pos)
    }
    const fetch = window.fetch.bind(window)
    window.events = []
    window.mark = (name, extra) => events.push([performance.timeOrigin + performance.now(),name,extra])
    window.fetch = async (...args) => {
      const url = new URL(args[0].url || args[0],location.href).pathname
      if (!/prompt|history|cache|render|preview/.test(url)) return fetch(...args)
      mark('send '+url)
      const r = await fetch(...args)
      mark('receive '+url,[r.status,r.headers.get('x-astrophoto-width'),r.headers.get('x-astrophoto-height')])
      return r
    }
    const timer = window.setTimeout
    window.setTimeout = (cb,ms,...args) => {
      if ((ms !== 50 && ms !== 0) || !window.watchTimer) return timer(cb,ms,...args)
      window.watchTimer = false
      mark('timer',ms)
      return timer(() => {mark('timer fired',ms); cb(...args)},ms)
    }
    const prompt = app.graphToPrompt.bind(app)
    app.graphToPrompt = async (...args) => {
      mark('serialize')
      const p = await prompt(...args)
      mark('serialized',p.output[outputNode.id]?.inputs.targetbg)
      return p
    }
    const put = CanvasRenderingContext2D.prototype.putImageData
    window.draws = 0
    CanvasRenderingContext2D.prototype.putImageData = function (...args) {
      put.apply(this,args)
      if (!this.canvas.matches('.ap-node-view:has(.reset-parameters) .picture canvas')) return
      if (args[2] + (args[6] ?? args[0].height) < this.canvas.height) return
      window.draws++
      mark('drawn',[this.canvas.width,this.canvas.height])
    }
  })
  const view = page.locator('.ap-node-view:has(.reset-parameters)').first()
  const toggle = view.locator('.preview-toggle')
  await toggle.waitFor({timeout:8000})
  await page.evaluate(path => setField(inputNode,'source',path),resolve(work,'frames','0.fits'))
  if (await toggle.getAttribute('aria-expanded') === 'false') await toggle.click()
  await page.waitForFunction(() => window.draws > 0, null, {timeout:12000})
  for(let i=Number(process.argv[3]||0); i<Number(process.argv[4]||13); i++){
    const path = resolve(work,'frames',i+'.fits')
    if (i) {
      const previous = await page.evaluate(() => window.draws)
      await page.evaluate(path => setField(inputNode,'source',path), path)
      await page.waitForFunction(old => window.draws > old, previous, {timeout:12000})
    }
    const result = await page.evaluate(async i=>{
      const current = window.draws
      window.events=[]
      window.watchTimer = true
      mark('parameter')
      setField(outputNode,'targetbg',i%2 ? 0.29 : 0.36)
      if (window.watchTimer) {
        window.watchTimer = false
        mark('timer fired',-1)
      }
      while (window.draws === current) {
        if (performance.timeOrigin + performance.now() - events[0][0] > 15000) throw Error(JSON.stringify(events))
        await new Promise(requestAnimationFrame)
      }
      await new Promise(requestAnimationFrame)
      mark('paint bound')
      const el = document.querySelector('.ap-node-view:has(.reset-parameters) .picture canvas')
      if (!el?.getBoundingClientRect().width) throw Error('not visible')
      return events
    },i)
    assert.ok(result.some(([,name,value])=>name==='serialized' && value===(i%2?0.29:0.36)))
    console.log(i, result.at(-1)[0]-result[0][0])
    await appendFile(resolve(work,'browser.jsonl'),JSON.stringify({i,result})+'\n')
  }
} catch(e) {
  console.log(await page.evaluate(()=>[document.querySelector('.ap-node-view:has(.reset-parameters)')?.innerText, window.events?.slice(-15)]))
  throw e
} finally { await browser.close() }
