import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi, afterEach } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import type { AssetSummary, Owner } from '../model/types'
import { deferred } from '../../../../tests/support/runtimeFixtures'
import AssetImagePreview from './AssetImagePreview.vue'

const asset = { id: 10, name: 'Night', row_version: 7, media_type: 'sequence' } as AssetSummary
const jpeg = { blob: new Blob(['tiny'], { type: 'image/jpeg' }) }
const target = { instanceId: 'db' }
function render(binary: ReturnType<typeof vi.fn>, hover = false) {
  const owner = { state: { value: { snapshot: { preview: { hover_enabled: true, max_edge: 512, hover_delay_ms: 120 } } } }, availableStorageTarget: () => target, client: { binary } } as unknown as Owner
  return mount(AssetImagePreview, {
    props: { asset, owner, hover },
    global: { plugins: [createFrontendI18n('en')] },
  })
}
afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers() })

it('requests only the last hovered file and discards stale pixels and object URLs', async () => {
  vi.useFakeTimers()
  const first = deferred<typeof jpeg>()
  const binary = vi.fn().mockReturnValueOnce(first.promise).mockResolvedValue(jpeg)
  const create = vi.spyOn(URL,'createObjectURL').mockReturnValue('blob:preview')
  const revoke = vi.spyOn(URL,'revokeObjectURL')
  const card = render(binary,true)
  await card.setProps({fileId: 11})
  await card.setProps({fileId: 12})
  expect(binary).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(150)
  expect(binary).toHaveBeenCalledExactlyOnceWith('/assets/10/preview?expected_version=7&file_id=12',expect.objectContaining({target}))
  await card.setProps({fileId: 13})
  expect(binary.mock.calls[0][1].signal.aborted).toBe(true)
  await vi.advanceTimersByTimeAsync(150)
  first.resolve(jpeg)
  await vi.advanceTimersByTimeAsync(0)
  expect(create).toHaveBeenCalledTimes(1)
  expect(card.get('img').attributes('src')).toBe('blob:preview')
  card.unmount()
  expect(revoke).toHaveBeenCalledExactlyOnceWith('blob:preview')
})

it('loads the cover immediately, retries locally and never requests video', async () => {
  const binary = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(jpeg)
  const card = render(binary)
  await flushPromises()
  expect(binary.mock.calls[0][0]).toBe('/assets/10/preview?expected_version=7')
  await card.get('button').trigger('click')
  await flushPromises()
  expect(card.find('img').exists()).toBe(true)
  await card.setProps({ asset: { ...asset, media_type: 'video' } })
  expect(card.text()).toContain('Video preview coming soon')
  expect(binary).toHaveBeenCalledTimes(2)
  card.unmount()
})
