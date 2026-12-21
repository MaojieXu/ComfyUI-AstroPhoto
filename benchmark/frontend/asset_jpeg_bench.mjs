import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { chromium } from '../../src/frontend/node_modules/playwright/index.mjs'

const SIZES = [512, 1024, 4096]
const WARMUP_ROUNDS = 1
const FORMAL_ROUNDS = 5
const RAF_COUNT = 2
const CANVAS_ID = 'astrophoto-fits-preview-benchmark'
const VIEWPORT = { width: 800, height: 600 }

function prepareCanvasInPage({ size, canvasId }) {
  let canvas = document.getElementById(canvasId)
  if (!canvas) {
    canvas = document.createElement('canvas')
    canvas.id = canvasId
    document.body.replaceChildren(canvas)
  }
  Object.assign(document.documentElement.style, {
    margin: '0',
    width: '100%',
    height: '100%',
    overflow: 'hidden',
  })
  Object.assign(document.body.style, {
    margin: '0',
    width: '100vw',
    height: '100vh',
    overflow: 'hidden',
    display: 'grid',
    placeItems: 'center',
    background: '#000',
  })
  canvas.style.cssText = 'display:block;width:min(100vw,100vh);height:min(100vw,100vh)'
  canvas.width = size
  canvas.height = size
  window.__fitsPreviewStoredPixels = null
  if (!canvas.getContext('2d')) throw new Error('Canvas 2D context unavailable')
  return { width: canvas.width, height: canvas.height }
}

async function measurePathInPage({ size, kind, url, canvasId, rafCount }) {
  const canvas = document.getElementById(canvasId)
  if (!canvas || canvas.width !== size || canvas.height !== size) {
    throw new Error(`Canvas not prepared for ${size}x${size}`)
  }
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas 2D context unavailable')

  const waitFrames = async count => {
    for (let index = 0; index < count; index += 1) {
      await new Promise(resolveFrame => requestAnimationFrame(resolveFrame))
    }
  }

  const started = performance.now()
  const response = await fetch(url, { cache: 'no-store' })
  if (!response.ok) throw new Error(`${kind} ${size}: HTTP ${response.status}`)
  const serverMs = Number(response.headers.get('X-Server-Ms'))

  if (kind === 'png' || kind === 'cached') {
    const contentType = (response.headers.get('content-type') ?? '').split(';', 1)[0].trim().toLowerCase()
    if (contentType !== 'image/jpeg') {
      throw new Error(`jpeg ${size}: expected image/jpeg, got ${contentType || 'none'}`)
    }
    let blob = await response.blob()
    const received = performance.now()
    const transferBytes = blob.size
    let bitmap
    try {
      bitmap = await createImageBitmap(blob)
      blob = null
      if (bitmap.width !== size || bitmap.height !== size) {
        throw new Error(`png ${size}: got ${bitmap.width}x${bitmap.height}`)
      }
      context.drawImage(bitmap, 0, 0)
    } finally {
      bitmap?.close()
      blob = null
    }
    await waitFrames(rafCount)
    const finished = performance.now()
    return {
      network_receive_ms: received - started,
      server_ms: serverMs,
      decode_compute_draw_ms: finished - received,
      total_ms: finished - started,
      transfer_bytes: transferBytes,
    }
  }

  if (kind !== 'matrix') throw new Error(`Unknown path: ${kind}`)

  let buffer = await response.arrayBuffer()
  const received = performance.now()
  const transferBytes = buffer.byteLength
  const expectedBytes = size * size
  if (buffer.byteLength !== expectedBytes) {
    throw new Error(`matrix ${size}: expected ${expectedBytes} bytes, got ${buffer.byteLength}`)
  }

  let values = new Uint8Array(buffer)
  let rgba = new Uint8ClampedArray(size * size * 4)
  for (let index = 0; index < values.length; index += 1) {
      const channel = values[index]
      const offset = index * 4
      rgba[offset] = channel
      rgba[offset + 1] = channel
      rgba[offset + 2] = channel
      rgba[offset + 3] = 255
  }
  let imageData = new ImageData(rgba, size, size)
  context.putImageData(imageData, 0, 0)
  imageData = null
  rgba = null
  values = null
  buffer = null
  await waitFrames(rafCount)
  const finished = performance.now()
  return {
    network_receive_ms: received - started,
    server_ms: serverMs,
    decode_compute_draw_ms: finished - received,
    total_ms: finished - started,
    transfer_bytes: transferBytes,
  }
}

function storeCanvasPixelsInPage({ size, canvasId }) {
  const canvas = document.getElementById(canvasId)
  if (!canvas || canvas.width !== size || canvas.height !== size) {
    throw new Error(`Canvas not prepared for ${size}x${size}`)
  }
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas 2D context unavailable')
  window.__fitsPreviewStoredPixels = context.getImageData(0, 0, size, size).data
  return true
}

function compareCanvasPixelsInPage({ size, canvasId }) {
  const canvas = document.getElementById(canvasId)
  if (!canvas || canvas.width !== size || canvas.height !== size) {
    throw new Error(`Canvas not prepared for ${size}x${size}`)
  }
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas 2D context unavailable')
  const stored = window.__fitsPreviewStoredPixels
  const totalPixels = size * size
  if (!(stored instanceof Uint8ClampedArray) || stored.length !== totalPixels * 4) {
    throw new Error(`Stored pixels missing for ${size}x${size}`)
  }

  const maxStripBytes = 4 * 1024 * 1024
  const stripRows = Math.max(1, Math.min(size, Math.floor(maxStripBytes / (size * 4))))
  let maxError = 0
  let unequalPixels = 0
  let absoluteError = 0
  for (let y = 0; y < size; y += stripRows) {
    const rows = Math.min(stripRows, size - y)
    const current = context.getImageData(0, y, size, rows).data
    const rowPixels = size * rows
    for (let index = 0; index < rowPixels; index += 1) {
      const storedOffset = (y * size + index) * 4
      const currentOffset = index * 4
      if (
        stored[storedOffset] === current[currentOffset] &&
        stored[storedOffset + 1] === current[currentOffset + 1] &&
        stored[storedOffset + 2] === current[currentOffset + 2] &&
        stored[storedOffset + 3] === current[currentOffset + 3]
      ) {
        continue
      }
      unequalPixels += 1
      const error0 = Math.abs(stored[storedOffset] - current[currentOffset])
      absoluteError += error0
      const error1 = Math.abs(stored[storedOffset + 1] - current[currentOffset + 1])
      const error2 = Math.abs(stored[storedOffset + 2] - current[currentOffset + 2])
      const error3 = Math.abs(stored[storedOffset + 3] - current[currentOffset + 3])
      const pixelError = Math.max(error0, error1, error2, error3)
      if (pixelError > maxError) maxError = pixelError
    }
  }
  window.__fitsPreviewStoredPixels = null
  const comparable = maxError === 0 && unequalPixels === 0
  return {
    comparable,
    max_error: maxError,
    unequal_pixels: unequalPixels,
    mean_absolute_error: absoluteError / totalPixels,
    total_pixels: totalPixels,
    reason: comparable ? null : 'pixel outputs differ',
  }
}

function releaseCanvasInPage({ canvasId }) {
  window.__fitsPreviewStoredPixels = null
  const canvas = document.getElementById(canvasId)
  if (!canvas) return
  canvas.width = 1
  canvas.height = 1
  canvas.remove()
}

async function runRound(page, size, round, order, urls) {
  const paths = {}
  let comparison
  for (let index = 0; index < order.length; index += 1) {
    const kind = order[index]
    paths[kind] = await page.evaluate(measurePathInPage, {
      size,
      kind,
      url: urls[kind],
      canvasId: CANVAS_ID,
      rafCount: RAF_COUNT,
    })
    if (index === 0) {
      await page.evaluate(storeCanvasPixelsInPage, { size, canvasId: CANVAS_ID })
    } else {
      comparison = await page.evaluate(compareCanvasPixelsInPage, { size, canvasId: CANVAS_ID })
    }
  }
  paths.cached = await page.evaluate(measurePathInPage, {
    size, kind: 'cached', url: urls.cached, canvasId: CANVAS_ID, rafCount: RAF_COUNT,
  })
  const warmup = round < WARMUP_ROUNDS
  return {
    round,
    phase: warmup ? 'warmup' : 'formal',
    warmup,
    path_order: order,
    paths,
    pixel_comparison: comparison,
  }
}

function summarizeResolution(size, rounds) {
  const badRounds = rounds.filter(round => !round.pixel_comparison.comparable)
  const comparable = badRounds.length === 0
  return {
    size,
    width: size,
    height: size,
    pixels: size * size,
    rounds,
    pixel_comparison: {
      comparable,
      max_error: Math.max(...rounds.map(round => round.pixel_comparison.max_error)),
      max_unequal_pixels: Math.max(...rounds.map(round => round.pixel_comparison.unequal_pixels)),
      compared_rounds: rounds.length,
      incomparable_rounds: badRounds.map(round => round.round),
      reason: comparable ? null : 'pixel outputs differ',
    },
  }
}

async function main() {
  const argv = process.argv.slice(2)
  if (argv.length !== 2) {
    throw new Error('Usage: node benchmark/frontend/fits_preview_bench.mjs <base-url> <report-path>')
  }
  const baseUrl = new URL(argv[0])
  if (baseUrl.protocol !== 'http:' && baseUrl.protocol !== 'https:') {
    throw new Error(`Unsupported base URL protocol: ${baseUrl.protocol}`)
  }
  const outputPath = resolve(argv[1])

  const browser = await chromium.launch({ headless: true })
  const browserVersion = browser.version()
  let context
  try {
    context = await browser.newContext({
      viewport: VIEWPORT,
      deviceScaleFactor: 1,
      serviceWorkers: 'block',
    })
    const page = await context.newPage()
    const navigation = await page.goto(baseUrl.href, { waitUntil: 'load' })
    if (!navigation?.ok()) {
      throw new Error(`Base URL returned HTTP ${navigation?.status() ?? 'no response'}`)
    }

    const results = []
    for (let sizeIndex = 0; sizeIndex < SIZES.length; sizeIndex += 1) {
      const size = SIZES[sizeIndex]
      await page.evaluate(prepareCanvasInPage, { size, canvasId: CANVAS_ID })
      const urls = {
        png: new URL(`/png?size=${size}`, baseUrl).href,
        matrix: new URL(`/matrix?size=${size}`, baseUrl).href,
        cached: new URL(`/cached?size=${size}`, baseUrl).href,
      }
      const rounds = []
      const totalRounds = WARMUP_ROUNDS + FORMAL_ROUNDS
      for (let round = 0; round < totalRounds; round += 1) {
        // Alternate within a resolution and swap the starting path across resolutions.
        const pngFirst = (sizeIndex + round) % 2 === 0
        const order = pngFirst ? ['png', 'matrix'] : ['matrix', 'png']
        rounds.push(await runRound(page, size, round, order, urls))
      }
      results.push(summarizeResolution(size, rounds))
      await page.evaluate(releaseCanvasInPage, { canvasId: CANVAS_ID })
    }

    const report = {
      schema_version: 1,
      generated_at: new Date().toISOString(),
      base_url: baseUrl.href,
      browser: { name: 'chromium', version: browserVersion, headless: true },
      viewport: VIEWPORT,
      sizes: SIZES,
      warmup_rounds: WARMUP_ROUNDS,
      formal_rounds: FORMAL_ROUNDS,
      request_animation_frames: RAF_COUNT,
      comparable: results.every(result => result.pixel_comparison.comparable),
      results,
    }
    await mkdir(dirname(outputPath), { recursive: true })
    await writeFile(outputPath, `${JSON.stringify(report, null, 2)}\n`, 'utf8')
  } finally {
    await context?.close()
    await browser.close()
  }
}

main().catch(error => {
  console.error(error instanceof Error ? error.message : error)
  process.exitCode = 1
})
