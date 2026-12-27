import { expect, it, vi } from 'vitest'
import type { Picture, Rect } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'
import { InspectorTiles, selectVisibleTiles } from './viewport'

function createGrayFrame(width: number, height: number, sample = 30): PixelFrame {
  return { width, height, channels: 1, pixelBytes: new Uint8Array(width * height).fill(sample) }
}

function createPicture(loadView: NonNullable<Picture['loadView']>): Picture {
  return { ...createGrayFrame(2, 1), original: [6653, 5009], generation: 1, formal: false, independent: false, loadView }
}

it('aligns the outer edge to the full-image grid and prioritizes the cursor at native scale', () => {
  const image = createPicture(vi.fn())
  const area: Rect = [6000, 4100, 653, 909]
  const reduced = selectVisibleTiles(image, 0.25, area, 1)
  expect(reduced[0].level).toBe(2)
  expect(Math.max(...reduced.map(({ rect }) => rect[0] + rect[2]))).toBe(1664)
  expect(Math.max(...reduced.map(({ rect }) => rect[1] + rect[3]))).toBe(1253)
  expect(selectVisibleTiles(image, 0.25, area, 2)[0].level).toBe(1)
  const focused = selectVisibleTiles(image, 2, area, 1, [6652, 5008])
  expect(focused[0].level).toBe(0)
  expect(focused[0].rect).toEqual([6400, 4864, 253, 145])
})

it('splits a merged RGB strip at the correct byte offset including its partial bottom tile', async () => {
  const inspectorTiles = new InspectorTiles()
  const pixelBytes = new Uint8Array(16 * 270 * 3)
  pixelBytes.set([18, 54, 92], 16 * 256 * 3)
  const load = vi.fn().mockResolvedValue({ pixelBytes, width: 16, height: 270, channels: 3 })
  const frame: Picture = { ...createPicture(load), original: [16, 270], channels: 3 }
  const area: Rect = [0, 0, 16, 270]
  inspectorTiles.update(Symbol(), frame, area, selectVisibleTiles(frame, 1, area, 1, [1, 264]), vi.fn(), vi.fn())
  await vi.waitFor(() => expect(inspectorTiles.readPixel(frame, 0, 256)).toBe('Uint8 18 / 54 / 92'))
  expect(load).toHaveBeenCalledExactlyOnceWith(area, expect.any(AbortSignal), 0)
  expect(inspectorTiles.readPixel(frame, 0, 255)).toBe('Uint8 0 / 0 / 0')
  inspectorTiles.clear()
})

it('shares two in-flight slots, retains overlap and ignores an obsolete response in either pane', async () => {
  const inspectorTiles = new InspectorTiles()
  const calls: { signal: AbortSignal; resolve: (value: PixelFrame) => void }[] = []
  const load: Picture['loadView'] = (_, signal) => new Promise(resolve => calls.push({ signal, resolve }))
  const first = createPicture(load)
  const second = createPicture(load)
  const left = Symbol()
  const right = Symbol()
  const painted = vi.fn()
  function show(owner: symbol, frame: Picture, area: Rect) {
    inspectorTiles.update(owner, frame, area, selectVisibleTiles(frame, 1, area, 1, [1, 1]), painted, vi.fn())
  }
  show(left, first, [0, 0, 500, 200])
  show(right, second, [0, 0, 500, 200])
  await Promise.resolve()
  expect(calls).toHaveLength(2)
  show(left, first, [15, 0, 500, 200])
  inspectorTiles.remove(right)
  await Promise.resolve()
  expect(calls[0].signal.aborted).toBe(false)
  expect(calls[1].signal.aborted).toBe(true)
  calls[0].resolve(createGrayFrame(256, 256, 19))
  calls[1].resolve(createGrayFrame(256, 256, 29))
  await vi.waitFor(() => expect(calls).toHaveLength(4))
  expect(painted).toHaveBeenCalledTimes(1)
  expect(inspectorTiles.readPixel(first, 24, 10)).toBe('Uint8 19')
  expect(inspectorTiles.readPixel(second, 24, 10)).toBeUndefined()
  inspectorTiles.clear()
  expect(calls[2].signal.aborted && calls[3].signal.aborted).toBe(true)
  expect(inspectorTiles.readPixel(first, 24, 10)).toBeUndefined()
})

it('evicts old pixels under one byte budget for both panes and only retries missing tiles', async () => {
  const inspectorTiles = new InspectorTiles(256 * 256 * 2)
  const load = vi.fn().mockResolvedValue(createGrayFrame(256, 256))
    .mockRejectedValueOnce(new Error('tile failed'))
  const first = createPicture(load)
  const second = createPicture(load)
  const owner = Symbol()
  const area: Rect = [0, 0, 512, 200]
  const missing = vi.fn()
  function retry() {
    inspectorTiles.update(owner, first, area, selectVisibleTiles(first, 1, area, 1), vi.fn(), missing)
  }
  retry()
  await vi.waitFor(() => expect(missing).toHaveBeenCalledOnce())
  retry()
  await vi.waitFor(() => expect(inspectorTiles.readPixel(first, 0, 0)).toBeDefined())
  expect(load).toHaveBeenCalledTimes(3)
  inspectorTiles.remove(owner)
  inspectorTiles.update(Symbol(), second, area, selectVisibleTiles(second, 1, area, 1), vi.fn(), missing)
  await vi.waitFor(() => expect(inspectorTiles.readPixel(second, 257, 0)).toBeDefined())
  expect(inspectorTiles.readPixel(first, 0, 0)).toBeUndefined()
  inspectorTiles.clear()
})
