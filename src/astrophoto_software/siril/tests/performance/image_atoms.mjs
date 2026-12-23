import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { writeFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'

const require = createRequire(new URL('../../../../frontend/package.json', import.meta.url))
const { chromium } = require('playwright')
const work = resolve(process.argv[2])
const agent = process.argv[3] === '--agent'
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1600, height: 1050 } })
page.setDefaultTimeout(12000)
const steps = {}
const errors = []
const tune = process.argv[4] === 'tune'
const source = tune ? process.argv[3] : String.raw`C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit`
const mark = key => { steps[key] = performance.timeOrigin + performance.now() }
const click = text => page.getByText(text, { exact: true }).last().click()
const view = page.locator('.ap-node-view:has(.reset-parameters)').first()
page.on('pageerror', err => errors.push(err.message))
page.on('response', res => {
  if (res.status() >= 400 && res.url().includes('astrophoto/v1/')) errors.push([res.url(), res.status()])
})
try {
  await page.goto('http://127.0.0.1:18193/')
  await page.waitForFunction(() => window.app?.graph && window.LiteGraph?.registered_node_types.AstroPhotoImageSource,
    undefined, { timeout: 30000 })
  await page.locator('.pi-globe').first().waitFor({ timeout: 20000 })
  await page.waitForTimeout(700)
  await page.keyboard.press('Escape')
  await page.locator('.pi-globe').first().click()
  await page.waitForTimeout(400)
  await page.getByText('Later', { exact: true }).last().click({ timeout: 1000 }).catch(() => {})
  await page.evaluate(() => app.graph.clear())
  await click('Assets')
  await page.getByText('No assets match these conditions.', { exact: true }).waitFor()
  await page.locator('button[title="Add assets"],button[aria-label="Add assets"]').first().click()
  await click('Import media')
  await click('Single images')
  await page.evaluate(() => {
    const now = () => performance.timeOrigin + performance.now()
    const timings = window.timings = { calls: [], frames: [], graphs: [], clicks: [], tasks: [] }
    performance.clearResourceTimings()
    performance.setResourceTimingBufferSize(2000)
    document.addEventListener('click', e => timings.clicks.push([now(), e.target.textContent.slice(0,45)]), true)
    new PerformanceObserver(list => {
      for (const t of list.getEntries()) timings.tasks.push([performance.timeOrigin+t.startTime,t.duration])
    }).observe({ type: 'longtask' })
    const fetch = window.fetch.bind(window)
    window.fetch = async (...args) => {
      const path = new URL(args[0].url || args[0], location.href).pathname
      const row = { path, start: now() }
      timings.calls.push(row)
      const response = await fetch(...args)
      row.headers = now()
      row.status = response.status
      if (path.endsWith('nodes/render')) {
        row.format = response.headers.get('x-astrophoto-pixel-format')
          row.original = ['height','width'].map(key => Number(response.headers.get('x-astrophoto-original-' + key)))
        const read = response.arrayBuffer.bind(response)
        response.arrayBuffer = async () => {
          row.read = now()
          const value = await read()
          row.end = now()
          row.bytes = value.byteLength
          if (timings.edit) window.editedRgb = new Uint8Array(value)
          return value
        }
      }
      return response
    }
    const serialize = app.graphToPrompt.bind(app)
    app.graphToPrompt = async (...args) => {
      const at = now()
      const prompt = await serialize(...args)
      timings.graphs.push([at,now()])
      return prompt
    }
    const ctx = CanvasRenderingContext2D.prototype
    const make = ctx.createImageData
    const put = ctx.putImageData
    const active = new WeakMap()
    ctx.createImageData = function (...args) {
      const at = now()
      const value = make.apply(this,args)
      const made = now()
      if (this.canvas.matches('.ap-node-view:has(.reset-parameters) .picture canvas')) {
        const f = { start: at, made, strips: [], width: this.canvas.width, height: this.canvas.height }
        timings.frames.push(f)
        active.set(this,f)
      }
      return value
    }
    ctx.putImageData = function (...args) {
      const f = active.get(this)
      const at = now()
      put.apply(this,args)
      if (!f) return
      f.strips.push([at,now()])
      if (args[2]+(args[6] ?? args[0].height) >= this.canvas.height) {
        f.drawn = now()
        requestAnimationFrame(() => {
          f.raf = now()
          requestAnimationFrame(() => { f.end = now() })
        })
      }
    }
  })
  const file = page.locator('input[type=file][multiple][aria-label]').last()
  await file.waitFor({ state: 'attached' })
  mark('selection')
  await file.setInputFiles(source)
  mark('selected')
  await click('Check files')
  mark('checked')
  await click('Enter details')
  mark('details')
  await page.getByText('Import images (1)', { exact: true }).waitFor()
  mark('confirm')
  await click('Import images (1)')
  await page.getByText('Images', { exact: true }).last().waitFor()
  mark('returned')
  await page.waitForFunction(() => /Images\s+1\b/.test(document.body.innerText))
  mark('count')
  await click('Images')
  const row = page.getByText(tune ? /^result(?:\.fits)?$/i : /NA Nebula DSW/).first()
  await row.waitFor()
  mark('listed')
  await page.evaluate(() => {
    app.canvas.ds.scale = 1
    app.canvas.ds.offset[0] = app.canvas.ds.offset[1] = 0
  })
  if (agent) {
    execFileSync(resolve(process.env.USERPROFILE, '.local/bin/uv.exe'),
      ['run', '--no-sync', 'python', 'src/astrophoto_software/siril/tests/performance/image_agent.py', work],
      { stdio: 'inherit', env: { ...process.env, UV_CACHE_DIR: resolve('.artifact/image-uv') } })
  } else {
    // Let any independent thumbnail request finish before the canvas interaction.
    await row.hover()
    await page.waitForTimeout(700)
    mark('drag')
    await row.dragTo(page.locator('#graph-canvas'), { targetPosition: { x: 500, y: 220 } })
    await page.waitForFunction(() => app.graph._nodes.some(n => n.type === 'AstroPhotoImageSource'))
    mark('dropped')
    steps.link = await page.evaluate(() => {
      const node = app.graph._nodes.find(n => n.type === 'AstroPhotoImageSource')
      const out = window.resultNode = LiteGraph.createNode('AstroPhotoSirilImageAutoStretch')
      const made = performance.now()
      out.pos = [970, 210]
      app.graph.add(out)
      const added = performance.now()
      node.connect(0, out, 0)
      if (out.inputs[0].link == null) throw Error('Missing link')
      return [made,added,performance.now()]
    })
    mark('linked')
    const toggle = view.locator('.preview-toggle')
    await toggle.waitFor()
    mark('trigger')
    if (await toggle.getAttribute('aria-expanded') === 'false') await toggle.click()
    const wait = n => page.waitForFunction(i => window.timings.frames[i]?.end, n, { timeout: 20000 })
    await wait(0)
    for (const [index, bg] of (tune ? [.29] : [.29, .31, .33, .37]).entries()) {
      mark('p'+index)
      await page.evaluate(value => {
        const w = resultNode.widgets.find(w => w.name === 'targetbg')
        window.timings.previous = w.value
        window.timings.edit = performance.timeOrigin + performance.now()
        w.value = value
        w.callback(value,app.canvas,resultNode,resultNode.pos)
        window.timings.changed = performance.timeOrigin + performance.now()
      },bg)
      await wait(index+1)
    }
    steps.centervalue = await view.locator('.picture canvas').first().evaluate(el =>
      el.getContext('2d').getImageData(Math.floor(el.width/2),Math.floor(el.height/2),1,1).data[0])
    if (tune) steps.canvas = await view.locator('.picture canvas').first().evaluate(el => {
      const rgb = window.editedRgb
      const ctx = el.getContext('2d')
      if (rgb.length !== el.width * el.height * 3) throw Error('Wrong RGB length')
      let different = 0, alpha = 0, max = 0, src = 0
      for (let y = 0; y < el.height; y += 64) {
        const { data } = ctx.getImageData(0, y, el.width, Math.min(64, el.height - y))
        for (let i = 0; i < data.length; i += 4) {
          for (let c = 0; c < 3; c++) {
            const error = Math.abs(data[i+c] - rgb[src++])
            if (error) different++
            max = Math.max(max, error)
          }
          if (data[i+3] !== 255) alpha++
        }
      }
      return { components: src, different, alpha, max }
    })
  }
  await page.screenshot({ path: resolve(work, 'last.png') })
} finally {
  const timing = await page.evaluate(() => ({
    ...window.timings,
    resources: performance.getEntriesByType('resource').map(r =>
      [new URL(r.name).pathname, performance.timeOrigin+r.startTime, performance.timeOrigin+r.responseStart,
        performance.timeOrigin+r.responseEnd, r.encodedBodySize])
  }))
  await writeFile(resolve(work, 'browser.json'), JSON.stringify({ steps, timing, errors, version: browser.version() }))
  await page.goto('about:blank')
  await page.waitForTimeout(200)
  await browser.close()
  console.log('Captured', steps, errors)
}
