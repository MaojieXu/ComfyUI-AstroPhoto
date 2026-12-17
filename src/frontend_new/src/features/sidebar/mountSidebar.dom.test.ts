import { nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { mountSidebar } from './mountSidebar'

describe('mountSidebar', () => {
  it('tracks the host locale only while mounted and preserves host content', async () => {
    const container = document.createElement('div')
    container.textContent = 'host'
    const settings = new EventTarget()
    const read = vi.fn(() => 'en')
    const destroy = mountSidebar(container, settings, read)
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
