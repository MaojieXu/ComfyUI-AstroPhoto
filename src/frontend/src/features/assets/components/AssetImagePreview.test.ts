import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h, type PropType } from 'vue'
import { expect, it, vi, afterEach } from 'vitest'
import type { PixelFrame } from '@/contracts/pixelFrame'
import { createFrontendI18n } from '@/i18n'
import type { AssetSummary, Owner } from '../model/types'
import { deferred } from '../../../../tests/support/runtimeFixtures'
import AssetImagePreview from './AssetImagePreview.vue'

const asset = { id: 10, name: 'Night', row_version: 7, media_type: 'sequence' } as AssetSummary
const target = { instanceId: 'db' }
const PixelCanvasStub = defineComponent({
  name: 'PixelCanvas',
  props: {
    frame: { type: Object as PropType<PixelFrame>, required: true },
    alt: { type: String, required: true },
  },
  emits: ['error'],
  setup(canvasProps, { emit }) {
    return () => h('canvas', {
      width: canvasProps.frame.width,
      height: canvasProps.frame.height,
      'data-pixels': Array.from(canvasProps.frame.pixelBytes).join(','),
      'aria-label': canvasProps.alt,
      onError: () => emit('error'),
    })
  },
})

function pixels(width: number, height: number, channels: 1 | 3, data: number[]) {
  const buffer = new ArrayBuffer(data.length)
  new Uint8Array(buffer).set(data)
  return {
    buffer,
    headers: new Headers({
      'Content-Type': 'application/octet-stream',
      'X-AstroPhoto-Width': String(width),
      'X-AstroPhoto-Height': String(height),
      'X-AstroPhoto-Channels': String(channels),
    }),
  }
}

function render(binary: ReturnType<typeof vi.fn>, isHoverPreview = false) {
  const owner = { state: { value: { snapshot: { preview: { hover_enabled: true, max_edge: 512, hover_delay_ms: 120 } } } }, availableStorageTarget: () => target, client: { binary } } as unknown as Owner
  return mount(AssetImagePreview, {
    props: { asset, owner, hover: isHoverPreview },
    global: {
      plugins: [createFrontendI18n('en')],
      stubs: { PixelCanvas: PixelCanvasStub },
    },
  })
}
afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers() })

it('requests only the last hovered file, discards stale pixels and releases the current frame', async () => {
  vi.useFakeTimers()
  const stale = pixels(2, 1, 3, [1, 2, 3, 4, 5, 6])
  const latest = pixels(1, 1, 1, [9])
  const first = deferred<typeof stale>()
  const binary = vi.fn().mockReturnValueOnce(first.promise).mockResolvedValue(latest)
  const card = render(binary,true)
  await card.setProps({fileId: 11})
  await card.setProps({fileId: 12})
  expect(binary).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(150)
  expect(binary).toHaveBeenCalledExactlyOnceWith('/assets/10/preview?expected_version=7&file_id=12',expect.objectContaining({target}))
  await card.setProps({fileId: 13})
  expect(binary.mock.calls[0][1].signal.aborted).toBe(true)
  await vi.advanceTimersByTimeAsync(150)
  await vi.advanceTimersByTimeAsync(0)
  expect(card.get('canvas').attributes('data-pixels')).toBe('9')
  expect(card.get('canvas').attributes('width')).toBe('1')
  expect(card.get('canvas').attributes('height')).toBe('1')
  expect(card.get('canvas').attributes('aria-label')).toBe('Night')
  first.resolve(stale)
  await vi.advanceTimersByTimeAsync(0)
  expect(card.get('canvas').attributes('data-pixels')).toBe('9')
  await card.setProps({fileId: 14})
  expect(card.find('canvas').exists()).toBe(false)
  expect(binary.mock.calls[1][1].signal.aborted).toBe(true)
  card.unmount()
})

it('loads the cover immediately, retries locally and never requests video', async () => {
  const binary = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(pixels(2, 1, 3, [10, 20, 30, 40, 50, 60]))
  const card = render(binary)
  await flushPromises()
  expect(binary.mock.calls[0][0]).toBe('/assets/10/preview?expected_version=7')
  expect(card.text()).toContain('Preview unavailable')
  await card.get('button').trigger('click')
  await flushPromises()
  expect(card.get('canvas').attributes('data-pixels')).toBe('10,20,30,40,50,60')
  expect(binary.mock.calls[1][0]).toBe('/assets/10/preview?expected_version=7')
  await card.setProps({ asset: { ...asset, media_type: 'video' } })
  expect(card.text()).toContain('Video preview coming soon')
  expect(card.find('canvas').exists()).toBe(false)
  expect(binary).toHaveBeenCalledTimes(2)
  card.unmount()
})

it('reports invalid pixels and canvas failures as unavailable', async () => {
  const invalid = pixels(2, 1, 1, [7])
  const binary = vi.fn().mockResolvedValueOnce(invalid).mockResolvedValueOnce(pixels(1, 1, 1, [7]))
  const card = render(binary)
  await flushPromises()
  expect(card.text()).toContain('Preview unavailable')
  await card.get('button').trigger('click')
  await flushPromises()
  expect(card.get('canvas').attributes('data-pixels')).toBe('7')
  await card.get('canvas').trigger('error')
  expect(card.find('canvas').exists()).toBe(false)
  expect(card.text()).toContain('Preview unavailable')
  await card.get('button').trigger('click')
  await flushPromises()
  expect(card.get('canvas').attributes('data-pixels')).toBe('7')
  expect(binary).toHaveBeenCalledTimes(2)
  card.unmount()
})
