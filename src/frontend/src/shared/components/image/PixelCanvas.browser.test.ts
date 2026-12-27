import { mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import PixelCanvas from './PixelCanvas.vue'

afterEach(() => {
  vi.restoreAllMocks()
})

it('paints top-down gray and interleaved RGB, including the last partial strip', async () => {
  const pixelBytes = new Uint8Array(3 * 257)
  pixelBytes[0] = 37
  pixelBytes[pixelBytes.length - 1] = 204
  const wrapper = mount(PixelCanvas, { props: { frame: { width: 3, height: 257, channels: 1, pixelBytes }, alt: 'Input' } })
  const canvas = wrapper.get('canvas').element
  const ctx = canvas.getContext('2d')!
  const readPixel = (x: number, y: number) => Array.from(ctx.getImageData(x, y, 1, 1).data)
  expect(readPixel(0, 0)).toEqual([37, 37, 37, 255])
  expect(readPixel(2, 256)).toEqual([204, 204, 204, 255])
  await nextTick()
  expect(wrapper.emitted('canvasUpdated')).toHaveLength(1)
  const rgb = new Uint8Array(3 * 257 * 3)
  rgb.set([240, 80, 10], rgb.length - 3)
  await wrapper.setProps({ frame: { width: 3, height: 257, channels: 3, pixelBytes: rgb } })
  expect(readPixel(0, 0)).toEqual([0, 0, 0, 255])
  expect(readPixel(2, 256)).toEqual([240, 80, 10, 255])
  await nextTick()
  expect(wrapper.emitted('canvasUpdated')).toHaveLength(2)
  wrapper.unmount()
  expect(canvas.width).toBe(0)
})

it('reports a missing canvas context', async () => {
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  const wrapper = mount(PixelCanvas, {
    props: { frame: { width: 1, height: 1, channels: 1, pixelBytes: new Uint8Array([7]) }, alt: 'Input' },
  })
  await nextTick()
  expect(wrapper.emitted('error')).toHaveLength(1)
  expect(wrapper.emitted('canvasUpdated')).toBeUndefined()
  wrapper.unmount()
})


it('reports a createImageData failure', async () => {
  vi.spyOn(CanvasRenderingContext2D.prototype, 'createImageData').mockImplementation(() => {
    throw new Error('createImageData failed')
  })
  const wrapper = mount(PixelCanvas, {
    props: { frame: { width: 1, height: 1, channels: 1, pixelBytes: new Uint8Array([7]) }, alt: 'Input' },
  })
  await nextTick()
  expect(wrapper.emitted('error')).toHaveLength(1)
  wrapper.unmount()
})

it('reports a putImageData failure', async () => {
  vi.spyOn(CanvasRenderingContext2D.prototype, 'putImageData').mockImplementation(() => {
    throw new Error('putImageData failed')
  })
  const wrapper = mount(PixelCanvas, {
    props: { frame: { width: 1, height: 1, channels: 1, pixelBytes: new Uint8Array([7]) }, alt: 'Input' },
  })
  await nextTick()
  expect(wrapper.emitted('error')).toHaveLength(1)
  wrapper.unmount()
})
