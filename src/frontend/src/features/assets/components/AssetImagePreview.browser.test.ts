import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { createApiClient } from '@/api/client'
import type { AssetSummary, Owner } from '../model/types'
import AssetPreviewCard from './AssetPreviewCard.vue'

it('renders a JPEG in place using storage headers and cancels a fly-by before reading', async () => {
  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = 341
  const jpeg = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/jpeg'))
  const target = { scope: 'storage', runtimeId: 'runtime', instanceId: 'store' } as const
  const transport = vi.fn(async (path: string, options: RequestInit) => {
    expect(path).toBe('/astrophoto/v1/assets/2/preview?expected_version=3')
    expect(new Headers(options.headers).get('X-AstroPhoto-Instance-ID')).toBe('store')
    return new Response(jpeg, { headers: { 'Content-Type': 'image/jpeg' } })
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
    const height = panel.clientHeight
    await wrapper.setProps({ asset: { ...asset, id: 2, name: 'B', row_version: 3 } })
    await expect.poll(() => panel.querySelector('img')?.naturalWidth).toBe(512)
    expect(transport).toHaveBeenCalledOnce()
    expect(panel.clientHeight).toBe(height)
    expect(getComputedStyle(panel.querySelector('img')!).objectFit).toBe('contain')
  } finally {
    wrapper.unmount()
  }
})
