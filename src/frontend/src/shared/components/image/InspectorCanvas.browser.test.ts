import { mount } from '@vue/test-utils'
import { expect, it, onTestFinished } from 'vitest'
import type { Picture } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'
import InspectorCanvas from './InspectorCanvas.vue'
import { InspectorTiles } from './viewport'

it('covers the overview one tile at a time and keeps a sharp layer during a pan and generation change', async () => {
  const pending: { signal: AbortSignal; done: (value: PixelFrame) => void; area: number[] }[] = []
  const image: Picture = {
    width: 1, height: 1, pixelBytes: new Uint8Array([11]), channels: 1, original: [4096, 4096],
    generation: 1, formal: false, independent: false,
    loadView: (area, signal) => new Promise(done => pending.push({ area, signal, done })),
  }
  const wrapper = mount(InspectorCanvas, {
    props: { frame: image, scale: 1, alt: 'Result', area: [0, 0, 500, 100], tiles: new InspectorTiles(), retry: 0 },
  })
  onTestFinished(() => wrapper.unmount())
  const createTile = (intensity: number): PixelFrame => ({
    width: 256, height: 256, channels: 1, pixelBytes: new Uint8Array(256 * 256).fill(intensity),
  })
  const canvas = wrapper.get('canvas').element
  const read = (x: number) => canvas.getContext('2d')!.getImageData(x, 0, 1, 1).data[0]
  await expect.poll(() => pending.length).toBe(2)
  expect([canvas.width, canvas.height]).toEqual([500, 100])
  expect(read(0)).toBe(11)
  pending[0].done(createTile(47))
  await expect.poll(() => read(0)).toBe(47)
  expect(read(350)).toBe(11)
  await wrapper.setProps({ area: [100, 0, 500, 100] })
  expect(pending[1].signal.aborted).toBe(false)
  expect(read(0)).toBe(47)
  await expect.poll(() => pending.length).toBe(3)
  pending[1].done(createTile(65))
  await expect.poll(() => read(156)).toBe(65)
  expect(read(155)).toBe(47)
  await wrapper.setProps({ frame: { ...image, generation: 2, pixelBytes: new Uint8Array([7]) }, area: [0, 0, 100, 100] })
  await expect.poll(() => pending.length).toBe(4)
  expect(pending[2].signal.aborted).toBe(true)
  expect(read(0)).toBe(7)
  pending[3].done(createTile(98))
  await expect.poll(() => read(0)).toBe(98)
  pending[2].done(createTile(2))
  await wrapper.vm.$nextTick()
  expect(read(0)).toBe(98)
})
