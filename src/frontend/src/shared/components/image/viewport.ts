import type { Picture, Rect } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'


const TILE = 256

/** Snap the visible source rectangle outwards in level space, including partial edge tiles. */
export function tileWindow(frame: Picture, scale: number, area: Rect, dpr: number) {
  const level = Math.min(6, Math.max(0, Math.floor(-Math.log2(scale * dpr))))
  const step = 2 ** level
  const [w, h] = frame.original
  const width = Math.ceil(w / step)
  const height = Math.ceil(h / step)
  const [x, y, dx, dy] = area
  const unit = width <= TILE && height <= TILE ? 1 : TILE
  const left = Math.floor(x * width / w / unit) * unit
  const top = Math.floor(y * height / h / unit) * unit
  const right = Math.min(width, Math.ceil((x + dx) * width / w / unit) * unit)
  const bottom = Math.min(height, Math.ceil((y + dy) * height / h / unit) * unit)
  const rect: Rect = [left, top, right - left, bottom - top]
  const placement: Rect = [left * w / width, top * h / height, rect[2] * w / width, rect[3] * h / height]
  return { level, rect, placement }
}

/** Batch adjacent visible tiles into one canvas. Reuse shared tiles without new HTTP requests. */
export class TileWindows {
  private entries = new Map<string, { level: number; rect: Rect; view: PixelFrame }>()
  private bytes = 0

  async get(load: NonNullable<Picture['loadView']>, signal: AbortSignal, level: number, rect: Rect) {
    const key = level + '/' + rect.join(',')
    const hit = this.entries.get(key)
    if (hit) {
      this.entries.delete(key)
      this.entries.set(key, hit)
      return hit.view
    }
    const previous = Array.from(this.entries.values()).reverse().find(entry => entry.level === level)
    const fetch: typeof load = (box, abort) => load(box, abort, level)
    const view = previous ? await moveViewport(fetch, signal, rect, previous.rect, previous.view) : await fetch(rect, signal)
    signal.throwIfAborted()
    const limit = 32 << 20
    if (view.data.byteLength <= limit) {
      for (const [id, entry] of this.entries) {
        if (this.bytes + view.data.byteLength <= limit) break
        this.entries.delete(id)
        this.bytes -= entry.view.data.byteLength
      }
      this.bytes += view.data.byteLength
      this.entries.set(key, { level, rect, view })
    }
    return view
  }
}
/** Only the last completed crop of this exact picture may supply overlap. */
export async function moveViewport(load: NonNullable<Picture['loadView']>, signal: AbortSignal,
  area: Rect, previous: Rect, pixels: PixelFrame): Promise<PixelFrame> {
  const [x, y, width, height] = area
  const [px, py, pw, ph] = previous
  const left = Math.max(x, px)
  const top = Math.max(y, py)
  const right = Math.min(x + width, px + pw)
  const bottom = Math.min(y + height, py + ph)
  if (right <= left || bottom <= top) return load(area, signal)
  const { channels } = pixels
  const data = new Uint8Array(width * height * channels)
  function copy(frame: PixelFrame, ox: number, oy: number, l: number, t: number, r: number, b: number) {
    for (let row = t; row < b; row++) {
      const start = ((row - oy) * frame.width + l - ox) * channels
      data.set(frame.data.subarray(start, start + (r - l) * channels), ((row - y) * width + l - x) * channels)
    }
  }
  copy(pixels, px, py, left, top, right, bottom)
  const edges: Rect[] = [
    [x, y, width, top - y], [x, bottom, width, y + height - bottom],
    [x, top, left - x, bottom - top], [right, top, x + width - right, bottom - top],
  ]
  for (const [l, t, w, h] of edges) {
    if (!w || !h) continue
    signal.throwIfAborted()
    const edge = await load([l, t, w, h], signal)
    copy(edge, l, t, l, t, l + w, t + h)
  }
  return { data, width, height, channels }
}
