import { expect, it } from 'vitest'
import type { Rect, Size } from '@/contracts/nodeEditor'
import { moveViewport, tileWindow, TileWindows } from './viewport'

it.each([1, 3] as const)('reuses exactly the intersection for %i channels', async channels => {
  const previous: Rect = [3, 2, 8, 6]
  const frame = ([x, y, width, height]: Rect) => ({
    width, height, channels,
    data: Uint8Array.from({ length: width * height * channels }, (_, index) =>
      (y + Math.floor(index / (width * channels))) * 31 + x * channels + index % (width * channels)),
  })
  let bytes = 0
  const load = async (rect: Size | Rect) => {
    if (rect.length !== 4) throw new Error('Unexpected overview')
    const part = frame(rect)
    bytes += part.data.length
    return part
  }
  const targets: Rect[] = [[1, 0, 8, 6], [5, 4, 9, 8], [0, 0, 14, 13], [4, 3, 4, 2], [11, 1, 5, 3]]
  for (const area of targets) {
    bytes = 0
    const actual = await moveViewport(load, new AbortController().signal, area, previous, frame(previous))
    expect(actual).toEqual(frame(area))
    const [x, y, w, h] = area
    const overlap = Math.max(0, Math.min(11, x + w) - Math.max(3, x)) * Math.max(0, Math.min(8, y + h) - Math.max(2, y))
    expect(bytes).toBe((w * h - overlap) * channels)
  }
})

it('aligns odd edges at the correct device scale and reuses a previously visited tile window', async () => {
  const frame = { original: [6653, 5009] as Size, width: 1, height: 1, data: new Uint8Array(1),
    channels: 1 as const, generation: 1, formal: false, independent: false }
  const area: Rect = [6000, 4100, 653, 909]
  const reduced = tileWindow(frame, 0.25, area, 1)
  expect(reduced.level).toBe(2)
  expect(reduced.rect[0] + reduced.rect[2]).toBe(1664)
  expect(reduced.rect[1] + reduced.rect[3]).toBe(1253)
  expect(tileWindow(frame, 0.25, area, 2).level).toBe(1)
  expect(tileWindow(frame, 64, area, 1).level).toBe(0)
  const tiles = new TileWindows()
  let requests = 0
  const fetch = async () => { requests++; return frame }
  for (const x of [0, 256, 0]) await tiles.get(fetch, new AbortController().signal, 0, [x, 0, 1, 1])
  expect(requests).toBe(2)
})
