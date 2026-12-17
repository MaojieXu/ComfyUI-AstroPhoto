import { describe, expect, it, vi } from 'vitest'
import type { Host } from '@/host/types'
import { registerExtension } from './registerExtension'

function setupHost() {
  const settings = new EventTarget()
  const tabs: {
    title: string
    tooltip: string
    id: string
    render: (container: HTMLElement) => void
    destroy: () => void
  }[] = []
  const host = {
    ui: { settings },
    registerExtension: vi.fn(),
    extensionManager: {
      getSidebarTabs: () => tabs,
      registerSidebarTab: (tab: typeof tabs[number]) => tabs.push(tab),
      setting: { get: () => 'zh-CN' },
    },
  }
  registerExtension(host as unknown as Host)
  const [extension] = host.registerExtension.mock.calls[0]
  extension.setup()
  return { settings, tabs, extension }
}

describe('registerExtension', () => {
  it('registers one tab and updates its label even when the panel is closed', () => {
    const { settings, tabs, extension } = setupHost()
    extension.setup()
    expect(tabs).toHaveLength(1)
    expect(tabs[0]).toMatchObject({ title: '天文', tooltip: '天文' })
    settings.dispatchEvent(new CustomEvent('Comfy.Locale.change', { detail: { value: 'en' } }))
    expect(tabs[0]).toMatchObject({ title: 'AstroPhoto', tooltip: 'AstroPhoto' })
  })

  it('preserves a repeated mount and releases each container on replacement or close', () => {
    const { tabs: [tab] } = setupHost()
    const first = document.createElement('aside')
    const second = document.createElement('aside')
    tab.render(first)
    const root = first.firstElementChild
    expect(root).not.toBeNull()
    tab.render(first)
    expect(first.firstElementChild).toBe(root)
    tab.render(second)
    expect(first.childElementCount).toBe(0)
    expect(second.childElementCount).toBe(1)
    tab.destroy()
    tab.destroy()
    expect(second.childElementCount).toBe(0)
    tab.render(second)
    expect(second.childElementCount).toBe(1)
    tab.destroy()
  })
})
