import { catalogSource } from '@/host/nodeCatalog'
import { createApiClient } from '@/api/client'
import { nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { mountTestSidebar } from '../../../tests/support/mountTestSidebar'

describe('mountSidebar', () => {
  it('tracks the host locale only while mounted and preserves host content', async () => {
    const container = document.createElement('div')
    container.textContent = 'host'
    const hostSettingEvents = new EventTarget()
    const read = vi.fn(() => 'en')
    const destroy = mountTestSidebar(container, {
      hostSettingEvents, getLocale: read, apiClient: createApiClient(vi.fn()), confirm: vi.fn(), catalog: catalogSource(async () => []),
    })
    expect(container.querySelector('header h2')?.textContent).toBe('AstroPhoto')
    hostSettingEvents.dispatchEvent(new CustomEvent('Comfy.Locale.change', { detail: { value: 'zh-CN' } }))
    await nextTick()
    expect(container.querySelector('header h2')?.textContent).toBe('天文图形工作流')
    destroy()
    hostSettingEvents.dispatchEvent(new Event('Comfy.Locale.change'))
    expect(read).toHaveBeenCalledTimes(1)
    expect(container.textContent).toBe('host')
  })
})

it('can release the same mounted application twice', () => {
  const container = document.createElement('aside')
  const destroy = mountTestSidebar(container, {
    hostSettingEvents: new EventTarget(), getLocale: () => 'en', apiClient: createApiClient(vi.fn()), confirm: vi.fn(), catalog: catalogSource(async () => []),
  })
  destroy()
  const replacement = mountTestSidebar(container, {
    hostSettingEvents: new EventTarget(), getLocale: () => 'en', apiClient: createApiClient(vi.fn()), confirm: vi.fn(), catalog: catalogSource(async () => []),
  })
  destroy()
  expect(container.classList.contains('astrophoto-host-container')).toBe(true)
  expect(container.children).toHaveLength(1)
  replacement()
})
