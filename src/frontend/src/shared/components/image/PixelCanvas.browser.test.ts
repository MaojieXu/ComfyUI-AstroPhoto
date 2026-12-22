import { mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import PixelCanvas from './PixelCanvas.vue'

afterEach(() => {
  vi.restoreAllMocks()
})

it('paints top-down gray and interleaved RGB, including the last partial strip', async () => {
  const data = new Uint8Array(3 * 257)
  data[0] = 37
  data[data.length - 1] = 204
  const wrapper = mount(PixelCanvas, { props: { frame: { width: 3, height: 257, channels: 1, data }, alt: 'Input' } })
  const canvas = wrapper.get('canvas').element
  const ctx = canvas.getContext('2d')!
  const pixel = (x: number, y: number) => Array.from(ctx.getImageData(x, y, 1, 1).data)
  expect(pixel(0, 0)).toEqual([37, 37, 37, 255])
  expect(pixel(2, 256)).toEqual([204, 204, 204, 255])
  const rgb = new Uint8Array(3 * 257 * 3)
  rgb.set([240, 80, 10], rgb.length - 3)
  await wrapper.setProps({ frame: { width: 3, height: 257, channels: 3, data: rgb } })
  expect(pixel(0, 0)).toEqual([0, 0, 0, 255])
  expect(pixel(2, 256)).toEqual([240, 80, 10, 255])
  wrapper.unmount()
  expect(canvas.width).toBe(0)
})

it('reports a missing canvas context', async () => {
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  const wrapper = mount(PixelCanvas, {
    props: { frame: { width: 1, height: 1, channels: 1, data: new Uint8Array([7]) }, alt: 'Input' },
  })
  await nextTick()
  expect(wrapper.emitted('error')).toHaveLength(1)
  wrapper.unmount()
})

it('preserves distinct gray and RGB levels within one 8-bit interval', async () => {
  const data = new Uint16Array([6554, 6586, 6619, 6652])
  const wrapper = mount(PixelCanvas, { props: { frame: { width: 4, height: 1, channels: 1, data } } })
  const ctx = wrapper.get('canvas').element.getContext('2d')!
  const read = () => Array.from(ctx.getImageData(0, 0, 4, 1, { pixelFormat: 'rgba-float16' }).data)
  expect(wrapper.emitted('error')).toBeUndefined()
  expect(new Set(read().filter((_, i) => i % 4 === 0)).size).toBe(4)
  const rgb = new Uint16Array(12)
  rgb.set(data.subarray(0, 3))
  await wrapper.setProps({ frame: { width: 4, height: 1, channels: 3, data: rgb } })
  expect(new Set(read().slice(0, 3)).size).toBe(3)
  expect(read()[3]).toBe(1)
  wrapper.unmount()
})

it('reports a createImageData failure', async () => {
  vi.spyOn(CanvasRenderingContext2D.prototype, 'createImageData').mockImplementation(() => {
    throw new Error('createImageData failed')
  })
  const wrapper = mount(PixelCanvas, {
    props: { frame: { width: 1, height: 1, channels: 1, data: new Uint8Array([7]) }, alt: 'Input' },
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
    props: { frame: { width: 1, height: 1, channels: 1, data: new Uint8Array([7]) }, alt: 'Input' },
  })
  await nextTick()
  expect(wrapper.emitted('error')).toHaveLength(1)
  wrapper.unmount()
})
