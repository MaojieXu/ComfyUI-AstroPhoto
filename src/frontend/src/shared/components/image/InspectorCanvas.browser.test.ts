import { mount } from '@vue/test-utils'
import { expect, it, onTestFinished } from 'vitest'
import type { Picture } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'
import InspectorCanvas from './InspectorCanvas.vue'

it('discards a late crop and never carries overlap across generations', async () => {
  const pending: { signal: AbortSignal; done: (value: PixelFrame) => void; area: number[] }[] = []
  const image: Picture = {
    width: 1, height: 1, data: new Uint8Array([0]), channels: 1, original: [10, 10],
    generation: 1, formal: false, independent: false,
    loadView: (area, signal) => new Promise(done => pending.push({ area, signal, done })),
  }
  const wrapper = mount(InspectorCanvas, { props: { frame: image, scale: 1, alt: 'Result', area: [0, 0, 3, 1] } })
  onTestFinished(() => wrapper.unmount())
  const gray = (v: number): PixelFrame => ({ width: 3, height: 1, channels: 1, data: new Uint8Array(3).fill(v) })
  const read = () => wrapper.get('canvas').element.getContext('2d')!.getImageData(0, 0, 1, 1).data[0]
  await wrapper.setProps({ area: [1, 0, 3, 1] })
  expect(pending[0].signal.aborted).toBe(true)
  pending[1].done(gray(47))
  await expect.poll(read).toBe(47)
  pending[0].done(gray(2))
  await wrapper.vm.$nextTick()
  expect(read()).toBe(47)
  await wrapper.setProps({ frame: { ...image, generation: 2 }, area: [2, 0, 3, 1] })
  expect(pending[2].area).toEqual([2, 0, 3, 1])
  pending[2].done(gray(98))
  await expect.poll(read).toBe(98)
})
