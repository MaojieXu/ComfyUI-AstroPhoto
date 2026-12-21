import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { createApiClient } from '@/api/client'
import type { AssetSummary, Owner } from '../model/types'
import AssetPreviewCard from './AssetPreviewCard.vue'

it('renders pixels in place using storage headers and cancels a fly-by before reading', async () => {
  const frameWidth = 512
  const frameHeight = 341
  const frame = new Uint8Array(frameWidth * frameHeight * 3)
  for (let index = 0; index < frame.length; index++) frame[index] = index % 251
  const target = { scope: 'storage', runtimeId: 'runtime', instanceId: 'store' } as const
  const transport = vi.fn(async (path: string, options: RequestInit) => {
    expect(path).toBe('/astrophoto/v1/assets/2/preview?expected_version=3')
    expect(new Headers(options.headers).get('X-AstroPhoto-Instance-ID')).toBe('store')
    return new Response(frame, {
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-AstroPhoto-Width': String(frameWidth),
        'X-AstroPhoto-Height': String(frameHeight),
        'X-AstroPhoto-Channels': '3',
      },
    })
  })
  const owner = {
    client: createApiClient(transport, { check: vi.fn(), rejected: vi.fn() }),
    state: { value: { snapshot: { preview: { hover_enabled: true, max_edge: 512, hover_delay_ms: 120 } } } }, availableStorageTarget: () => target,
  } as unknown as Owner
  const asset = { name: 'A', id: 1, row_version: 1, media_type: 'image' } as AssetSummary
  const wrapper = mount(AssetPreviewCard, { attachTo: document.body, props: { asset, owner },
    global: { plugins: [createFrontendI18n('en')] } })
  try {
    const panel = wrapper.get('.media-placeholder').element as HTMLElement
    panel.style.width = '220px'
    const panelHeight = panel.clientHeight
    await wrapper.setProps({ asset: { ...asset, id: 2, name: 'B', row_version: 3 } })
    await expect.poll(() => {
      const canvas = panel.querySelector('canvas')
      if (!canvas || canvas.width !== frameWidth || canvas.height !== frameHeight) return
      const pixel = canvas.getContext('2d')?.getImageData(0, 0, 1, 1).data
      return pixel ? [...pixel] : undefined
    }).toEqual([frame[0], frame[1], frame[2], 255])
    expect(transport).toHaveBeenCalledOnce()
    expect(panel.clientHeight).toBe(panelHeight)
    const canvas = panel.querySelector('canvas')!
    expect(canvas.width).toBe(frameWidth)
    expect(canvas.height).toBe(frameHeight)
    expect(canvas.getAttribute('aria-label')).toBe('B')
    const last = (frameWidth * frameHeight - 1) * 3
    expect([...canvas.getContext('2d')!.getImageData(frameWidth - 1, frameHeight - 1, 1, 1).data])
      .toEqual([frame[last], frame[last + 1], frame[last + 2], 255])
    expect(getComputedStyle(canvas).objectFit).toBe('contain')
  } finally {
    wrapper.unmount()
  }
})
