import { createApp, h } from 'vue'
import { describe, expect, it } from 'vitest'
import '@/styles/index.css'
import SettingGroup from './SettingGroup.vue'

describe('SettingGroup', () => {
  it('draws one separator only between adjacent groups', () => {
    const root = document.createElement('div')
    root.className = 'astrophoto-ui'
    root.style.setProperty('--border', 'gray')
    document.body.append(root)
    const app = createApp(() => ['Preview', 'Output'].map(title => h(SettingGroup, { title })))
    app.mount(root)
    try {
      const [first, second] = Array.from(root.children, element => getComputedStyle(element))
      expect(first.borderTopWidth).toBe('0px')
      expect(first.borderBottomWidth).toBe('0px')
      expect(second.borderTopWidth).toBe('1px')
    } finally {
      app.unmount()
      root.remove()
    }
  })
})
