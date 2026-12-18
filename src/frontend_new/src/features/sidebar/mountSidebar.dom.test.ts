import { catalogSource } from '@/host/nodeCatalog'
import { createApiClient } from '@/api/client'
import { nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { mountSidebar } from './mountSidebar'

describe('mountSidebar', () => {
  it('keeps the configured reporter on guarded status requests', async () => {
    const report = vi.fn()
    const client = createApiClient(async () => Response.json({}), report)
    const destroy = mountSidebar(document.createElement('aside'), {
      settings: new EventTarget(), getLocale: () => 'en', client, confirm: vi.fn(), catalog: catalogSource(async () => []),
    })
    try {
      await vi.waitFor(() => expect(report).toHaveBeenCalledWith('/status', expect.objectContaining({ kind: 'schema' }), expect.anything()))
      expect(report).toHaveBeenCalledOnce()
    } finally {
      destroy()
    }
  })

  it('tracks the host locale only while mounted and preserves host content', async () => {
    const container = document.createElement('div')
    container.textContent = 'host'
    const settings = new EventTarget()
    const read = vi.fn(() => 'en')
    const destroy = mountSidebar(container, {
      settings, getLocale: read, client: createApiClient(vi.fn()), confirm: vi.fn(), catalog: catalogSource(async () => []),
    })
    expect(container.querySelector('header h2')?.textContent).toBe('AstroPhoto')
    settings.dispatchEvent(new CustomEvent('Comfy.Locale.change', { detail: { value: 'zh-CN' } }))
    await nextTick()
    expect(container.querySelector('header h2')?.textContent).toBe('天文图形工作流')
    destroy()
    settings.dispatchEvent(new Event('Comfy.Locale.change'))
    expect(read).toHaveBeenCalledTimes(1)
    expect(container.textContent).toBe('host')
  })
})

it('can release the same mounted application twice', () => {
  const container = document.createElement('aside')
  const destroy = mountSidebar(container, {
    settings: new EventTarget(), getLocale: () => 'en', client: createApiClient(vi.fn()), confirm: vi.fn(), catalog: catalogSource(async () => []),
  })
  destroy()
  const replacement = mountSidebar(container, {
    settings: new EventTarget(), getLocale: () => 'en', client: createApiClient(vi.fn()), confirm: vi.fn(), catalog: catalogSource(async () => []),
  })
  destroy()
  expect(container.classList.contains('astrophoto-host-container')).toBe(true)
  expect(container.children).toHaveLength(1)
  replacement()
})
