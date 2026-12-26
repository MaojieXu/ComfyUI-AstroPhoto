import { createApiClient } from '@/api/client'
import { describe, expect, it, vi } from 'vitest'
import type { Host } from '@/host/types'
import { registerExtension } from './registerExtension'
import * as sidebar from '@/features/sidebar/mountSidebar'
import { readyStatus, resourceChange, RuntimeEventApi } from '../../tests/support/runtimeFixtures'
import * as nodeViews from '@/host/widgets/mount'

function setupHost() {
  const hostSettingEvents = new EventTarget()
  const tabs: {
    title: string
    tooltip: string
    id: string
    render: (container: HTMLElement) => void
    destroy: () => void
  }[] = []
  const api = new RuntimeEventApi()
  const confirm = vi.fn().mockResolvedValue(false)
  const toast = { info: vi.fn(), error: vi.fn() }
  const host = {
    api,
    ui: { settings: hostSettingEvents },
    registerExtension: vi.fn(),
    extensionManager: {
      workflow: { openWorkflows: [] },
      toast, dialog: { confirm },
      getSidebarTabs: () => tabs,
      registerSidebarTab: (tab: typeof tabs[number]) => tabs.push(tab),
      setting: { get: (id: string) => id === 'Comfy.Locale' ? 'zh-CN' : undefined },
    },
  }
  const transport = vi.fn(async () => Response.json(readyStatus()))
  registerExtension(host as unknown as Host, createApiClient(transport))
  const [extension] = host.registerExtension.mock.calls[0]
  extension.setup()
  return { hostSettingEvents, tabs, extension, api, confirm, transport, toast }
}

describe('registerExtension', () => {
  it('constructs the display through the host only and binds parameters after construction', () => {
    const { extension } = setupHost()
    const controls = [{ id: 'factor', kind: 'slider' }]
    const viewers = [{ id: '0', default: 0, sources: [{ direction: 'output', port: 'image', slot: 0, sequence: false }] }]
    const layout = { controls, viewers, inputs: [] }
    const required = { factor: ['FLOAT', { default: 2 }] }
    const data = { name: 'TestView', input: { required, optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: layout }],
    } } }
    extension.beforeRegisterNodeDef({}, data)
    extension.beforeRegisterNodeDef({}, data)
    expect(Object.keys(required)).toEqual(['factor', 'astrophoto_view'])
    expect(required).toHaveProperty('astrophoto_view', ['ASTROPHOTO_VIEW', { socketless: true }])

    const element = document.createElement('div')
    const remove = vi.fn()
    const addDOMWidget = vi.fn((name, type, el, options) => {
      element.append(el)
      return { name, type, options, onRemove: remove }
    })
    const node = { comfyClass: data.name, title: data.name, id: 1, size: [280, 120], addDOMWidget, outputs: [{}],
      computeSize: () => [280, 120], setSize: vi.fn(), widgets: [] as object[] }
    const { widget } = extension.getCustomWidgets().ASTROPHOTO_VIEW(node, 'astrophoto_view')
    expect(widget).toMatchObject({ serialize: false, options: { serialize: false, socketless: true } })
    expect(element.querySelector('button')).toBeNull()
    const field = { name: 'factor', value: 3, callback: vi.fn() }
    const original = field.callback
    node.widgets.push(field, widget, { name: 'astrophoto_preview' })
    extension.nodeCreated(node)
    extension.nodeCreated(node)
    expect(addDOMWidget).toHaveBeenCalledOnce()
    expect(element.querySelectorAll('.preview-toggle')).toHaveLength(1)
    expect(element.querySelector<HTMLButtonElement>('.reset-parameters')?.disabled).toBe(false)
    widget.onRemove()
    expect(remove).toHaveBeenCalledOnce()
    expect(field.callback).toBe(original)
    expect(element.querySelector('button')).toBeNull()
  })

  it('leaves ordinary and opted-out nodes untouched', () => {
    const { extension } = setupHost()
    const required = { factor: ['FLOAT', { default: 2 }] }
    extension.beforeRegisterNodeDef({}, { name: 'Native', input: { required } })
    extension.beforeRegisterNodeDef({}, { name: 'NoView', input: { required, optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
        controls: [{ id: 'factor', kind: 'number' }], viewers: [], inputs: [],
      } }],
    } } })
    expect(Object.keys(required)).toEqual(['factor'])
  })

  it('delegates to the host without repeating a write if presentation fails', () => {
    const { tabs: [tab], toast } = setupHost()
    const mount = vi.spyOn(sidebar, 'mountSidebar')
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
    try {
      tab.render(document.createElement('aside'))
      const { notify } = mount.mock.calls[0][1]
      notify!('info', 'Skipped one')
      expect(toast.info).toHaveBeenCalledExactlyOnceWith('Skipped one')
      toast.error.mockImplementation(() => { throw new Error('private host details') })
      expect(() => notify!('error', 'Folder unavailable')).not.toThrow()
      expect(toast.error).toHaveBeenCalledExactlyOnceWith('Folder unavailable')
      expect(warning).toHaveBeenCalledExactlyOnceWith('AstroPhoto: host notification unavailable')
    } finally {
      tab.destroy()
      warning.mockRestore()
      mount.mockRestore()
    }
  })

  it('forwards distinct host confirmations', async () => {
    const { tabs: [tab], confirm } = setupHost()
    const mount = vi.spyOn(sidebar, 'mountSidebar')
    try {
      tab.render(document.createElement('aside'))
      const options = mount.mock.calls[0][1]
      expect(await options.confirm('Discard', 'Leave?')).toBe(false)
      await options.confirm('Discard', 'Leave?')
      expect(confirm.mock.calls[0][0]).toMatchObject({ title: 'Discard', message: 'Leave?', type: 'default' })
      expect(confirm.mock.calls[1][0].key).not.toBe(confirm.mock.calls[0][0].key)
    } finally {
      tab.destroy()
      mount.mockRestore()
    }
  })

  it.each(['replace slot', 'reuse container'])('releases a custom panel without destroy: %s', async mode => {
    const { tabs: [tab], api, transport } = setupHost()
    const mount = vi.spyOn(sidebar, 'mountSidebar')
    const slot = document.createElement('section')
    const container = document.createElement('aside')
    document.body.append(slot)
    slot.append(container)
    try {
      tab.render(container)
      slot.remove()
      document.body.append(slot)
      await new Promise(resolve => setTimeout(resolve, 0))
      expect(container.querySelector('.astrophoto-ui')).not.toBeNull()
      const other = document.createElement('section')
      if (mode === 'replace slot') slot.replaceChildren(other)
      else container.replaceChildren(other)
      await vi.waitFor(() => expect(container.classList.contains('astrophoto-host-container')).toBe(false))
      expect(other.isConnected).toBe(true)
      transport.mockClear()
      const { catalog } = mount.mock.calls[0][1]
      api.dispatchEvent(new Event('reconnecting'))
      api.dispatchEvent(new Event('reconnected'))
      catalog.snapshot.value = []
      api.dispatchEvent(new Event('reconnected'))
      expect(catalog.snapshot.value).toEqual([])
      expect(transport).toHaveBeenCalledOnce()
      slot.replaceChildren(container)
      tab.render(container)
      expect(container.querySelectorAll('.astrophoto-ui')).toHaveLength(1)
      expect(transport).toHaveBeenCalledOnce()
      transport.mockClear()
      api.dispatchEvent(new Event('reconnecting'))
      api.dispatchEvent(new Event('reconnected'))
      expect(transport).toHaveBeenCalledOnce()
      tab.destroy()
      tab.destroy()
      expect([...container.children]).toEqual(mode === 'reuse container' ? [other] : [])
    } finally {
      mount.mockRestore()
      tab.destroy()
      slot.remove()
    }
  })

  it('registers one tab and updates its label even when the panel is closed', () => {
    const { hostSettingEvents, tabs, extension } = setupHost()
    extension.setup()
    expect(tabs).toHaveLength(1)
    expect(tabs[0]).toMatchObject({ title: '天文', tooltip: '天文' })
    hostSettingEvents.dispatchEvent(new CustomEvent('Comfy.Locale.change', { detail: { value: 'en' } }))
    expect(tabs[0]).toMatchObject({ title: 'AstroPhoto', tooltip: 'AstroPhoto' })
  })

  it('invalidates node previews on current library changes even with the sidebar closed', async () => {
    const { tabs: [tab], api } = setupHost()
    const invalidate = vi.spyOn(nodeViews, 'invalidateLibraryViews')
    try {
      tab.render(document.createElement('aside'))
      tab.destroy()
      await new Promise(resolve => setTimeout(resolve, 0))
      api.change()
      api.change({ ...resourceChange(), scope: 'library' })
      await vi.waitFor(() => expect(invalidate).toHaveBeenCalledOnce())
    } finally {
      invalidate.mockRestore()
    }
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
