import { describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import '@/styles/index.css'
import { mountSidebar } from './mountSidebar'

describe('SidebarPreview', () => {
  it.each(['zh', 'en'])('activates each narrow %s panel without horizontal overflow', async locale => {
    const panel = document.createElement('aside')
    panel.style.cssText = 'width: 220px; height: 360px;'
    document.body.append(panel)
    const destroy = mountSidebar(panel, new EventTarget(), () => locale)
    try {
      const body = panel.querySelector<HTMLElement>('.ap-sidebar-body')!
      const title = panel.querySelector('h2')!
      const top = title.getBoundingClientRect().top
      const tabs = panel.querySelectorAll<HTMLButtonElement>('[role="tab"]')
      expect(tabs.length).toBeGreaterThan(1)
      let switchedAfterScroll = false
      for (const tab of tabs) {
        const wasScrolled = body.scrollTop > 0
        await page.elementLocator(tab).click()
        const target = panel.querySelector<HTMLElement>('#' + tab.getAttribute('aria-controls'))!
        await expect.element(page.elementLocator(target)).toBeVisible()
        expect(panel.querySelectorAll('[role="tab"][aria-selected="true"]')).toHaveLength(1)
        expect(tab.getAttribute('aria-selected')).toBe('true')
        const visible = [...panel.querySelectorAll('[role="tabpanel"]')].filter(el => el.checkVisibility())
        expect(visible).toEqual([target])
        expect(body.scrollWidth, tab.textContent ?? '').toBe(body.clientWidth)
        expect(body.scrollTop).toBe(0)
        if (wasScrolled) switchedAfterScroll = true
        body.scrollTop = body.scrollHeight
        expect(title.getBoundingClientRect().top).toBe(top)
      }
      expect(switchedAfterScroll).toBe(true)
    } finally {
      destroy()
      panel.remove()
    }
  })
})
