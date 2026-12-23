
import { createRequire } from 'node:module'
import { resolve, parse } from 'node:path'
import { writeFile } from 'node:fs/promises'
const { chromium } = createRequire(new URL('../../../../frontend/package.json', import.meta.url))('playwright')
const [work, source, mode] = process.argv.slice(2)
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1600, height: 1050 } })
page.setDefaultTimeout(20000)
const click = text => page.getByText(text, { exact: true }).last().click()
const mark = name => page.evaluate(name => { window.measure.marks[name] = performance.now() }, name)
try {
  await page.goto('http://127.0.0.1:18193/')
  await page.waitForFunction(() => window.app?.graph && window.LiteGraph?.registered_node_types.AstroPhotoImageSource, undefined, { timeout: 30000 })
  await page.locator('.pi-globe').first().waitFor()
  await page.waitForTimeout(700)
  await page.keyboard.press('Escape')
  await page.locator('.pi-globe').first().click()
  await page.waitForTimeout(400)
  await page.getByText('Later', { exact: true }).last().click({ timeout: 1000 }).catch(() => {})
  await click('Assets')
  await page.getByText('No assets match these conditions.', { exact: true }).waitFor()
  await page.locator('button[title="Add assets"],button[aria-label="Add assets"]').first().click()
  await click('Import media')
  await click('Single images')
  await page.evaluate(() => {
    window.measure = {
      marks: {}, calls: [], clicks: [], readiness: {}, timeOrigin: performance.timeOrigin,
      conditions: { browser: navigator.userAgent, width: innerWidth, height: innerHeight, timing: 'readiness-v1' }
    }
    const observe = () => {
      const scan = performance.now()
      for (const button of document.querySelectorAll('button')) {
        if (button.textContent.trim() === 'Enter details' && !button.disabled && button.getClientRects().length && window.measure.readiness.details == null) {
          window.measure.marks.detailsScan = scan
          window.measure.readiness.details = performance.now()
        }
      }
      if (/Images\s+1\b/.test(document.body.innerText) && window.measure.readiness.count == null)
        window.measure.readiness.count = performance.now()
      for (const button of document.querySelectorAll('button')) {
        if (button.textContent.trim() === 'Import images (1)' && !button.disabled && button.getClientRects().length && window.measure.readiness.confirm == null)
          window.measure.readiness.confirm = performance.now()
      }
      if (window.measure.readiness.count != null && document.body.innerText.includes('NA Nebula DSW -') && window.measure.readiness.row == null) {
        window.measure.marks.rowScan = scan
        window.measure.readiness.row = performance.now()
      }
    }
    new MutationObserver(observe).observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true })
    observe()
    document.addEventListener('click', e => {
      const button = e.target.closest('button')
      if (button) window.measure.clicks.push({ text: button.textContent.trim(), at: performance.now() })
      if (window.measure.readiness.count != null) window.measure.marks.expand_click = performance.now()
    }, true)
    for (const type of ['pointerdown', 'pointerup']) document.addEventListener(type, e => {
      const text = e.target.closest('button')?.textContent.trim()
      if (text === 'Enter details' || text === 'Import images (1)')
        window.measure.clicks.push({ text, type, at: performance.now() })
    }, true)
    const original = window.fetch.bind(window)
    window.fetch = async (...args) => {
      const url = new URL(args[0].url || args[0], location.href)
      const call = { path: url.pathname, mediaType: url.searchParams.getAll('media_type'), start: performance.now() }
      try { const response = await original(...args); call.end = performance.now(); call.status = response.status; return response }
      finally { window.measure.calls.push(call) }
    }
  })
  const file = page.locator('input[type=file][multiple][aria-label]').last()
  await file.waitFor({ state: 'attached' })
  await mark('selection')
  if (mode === 'direct') {
    await click('Import directly by path')
    await page.getByPlaceholder(/^One file per line/).fill('"' + source + '"')
  } else {
    await file.setInputFiles(source)
  }
  await mark('selected')
  const previewRequest = page.waitForRequest(request => request.url().endsWith('/asset-imports/preview'))
  await click('Check files')
  const kind = (await previewRequest).postDataJSON().source.kind
  await page.evaluate(value => { window.measure.sourceKind = value }, kind)
  await mark('details_click_requested')
  await click('Enter details')
  await mark('details_click_returned')
  await page.getByText('Import images (1)', { exact: true }).waitFor()
  await mark('confirm_ready_observed')
  await click('Import images (1)')
  await page.waitForFunction(() => /Images\s+1\b/.test(document.body.innerText))
  await mark('count_observed')
  await mark('category_click_requested')
  await click('Images')
  await mark('category_click_returned')
  await page.getByText(parse(source).name.slice(0, 16)).first().waitFor({ state: 'visible' })
  await mark('row_observed')
  await page.screenshot({ path: resolve(work, 'listed.png') })
} finally {
  const result = await page.evaluate(() => {
    if (!window.measure) return null
    window.measure.resources = performance.getEntriesByType('resource').filter(x => x.name.includes('/asset-uploads/')).map(x => ({
      start: x.startTime, request: x.requestStart, response: x.responseStart, end: x.responseEnd,
    }))
    return window.measure
  }).catch(() => null)
  await writeFile(resolve(work, 'browser.json'), JSON.stringify(result, null, 2))
  await browser.close()
}
