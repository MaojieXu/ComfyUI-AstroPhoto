import { createApp, h } from 'vue'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { TooltipProvider } from '@/shared/ui'
import StorageManagementPage from './StorageManagementPage.vue'

it('blocks submission of the previous library draft when the host switches libraries', async () => {
  let libraryInstanceId = 'original'
  const storageWrites: string[] = []
  const storageOwner = useRuntimeStatus(async (requestPath, requestInit) => {
    if (requestPath.endsWith('/status')) return Response.json({
      runtime_id: 'host', status: 'ready', mcp: { status: 'running' },
      capabilities: { storage_management: { available: true } }, storage: { status: 'ready', instance_id: libraryInstanceId },
    })
    if (requestPath.endsWith('/select')) return Response.json({ status: 'selected', path: 'D:/Photos', token: 'first', volume_id: null })
    if (requestInit.method === 'POST') storageWrites.push(requestPath)
    return Response.json({
      minimum_free_bytes: 0, system_cache_limit_bytes: 0,
      locations: [{ id: 1, name: 'Library', path: 'C:/AstroPhoto', status: 'online', version: 1,
        volume_version: 1, volume_id: 1, reserved_bytes: 0, cache_limit_bytes: 0, free_bytes: 10, total_bytes: 20 }],
      policies: ['assets','cache'].map(storagePurpose => ({ purpose: storagePurpose, mode: 'priority', location_ids: [1],
        version: 1, preferred_location_id: null, group_batch: true, suggest_split: true })),
    })
  }, ['GET /storage/locations', 'POST /storage/locations/select', 'POST /storage/locations'])
  await storageOwner.refresh()
  const storageRoot = document.createElement('div')
  storageRoot.className = 'astrophoto-ui'
  document.body.append(storageRoot)
  const storageApp = createApp(() => h(TooltipProvider, () => h(StorageManagementPage, { owner: storageOwner })))
    .use(createFrontendI18n('zh'))
  storageApp.mount(storageRoot)
  const findStorageButton = (buttonText: string) => Array.from(storageRoot.querySelectorAll('button')).find(storageButton => storageButton.textContent?.trim() === buttonText)!
  try {
    await vi.waitFor(() => expect(storageRoot.textContent).toContain('素材存储'))
    storageRoot.querySelector<HTMLButtonElement>('nav button')!.click()
    await vi.waitFor(() => expect(storageRoot.textContent).toContain('C:/AstroPhoto'))
    expect(storageRoot.querySelector('#storage-policy')).toBeNull()
    storageRoot.querySelector<HTMLButtonElement>('button[aria-label="添加存储位置"]')!.click()
    await vi.waitFor(() => expect(findStorageButton('选择文件夹')).toBeTruthy())
    findStorageButton('选择文件夹').click()
    await vi.waitFor(() => expect(findStorageButton('添加').disabled).toBe(false))
    libraryInstanceId = 'other'
    await storageOwner.refresh()
    await vi.waitFor(() => expect(findStorageButton('添加').disabled).toBe(true))
    expect(storageRoot.querySelector<HTMLInputElement>('#location-name')?.value).toBe('Photos')
    findStorageButton('添加').click()
    expect(storageWrites).toEqual([])
  } finally {
    storageApp.unmount()
    storageRoot.remove()
    storageOwner.dispose()
  }
})
