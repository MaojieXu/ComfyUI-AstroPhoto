import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import ResourcePreview from './ResourcePreview.vue'

it('positions outside either sidebar, adjusts after resize and leaves no overlay', async () => {
  const anchor = document.createElement('div')
  anchor.style.cssText = 'position:fixed;left:0;bottom:0;width:70px;height:36px'
  document.body.append(anchor)
  const wrapper = mount(ResourcePreview, { props: { anchor }, slots: { default: 'M31' } })
  try {
    const card = document.querySelector<HTMLElement>('[role="tooltip"]')!
    await expect.poll(() => card.style.visibility).toBe('visible')
    expect(card.getBoundingClientRect().left).toBeGreaterThan(anchor.getBoundingClientRect().right)
    expect(getComputedStyle(card).pointerEvents).toBe('none')
    card.style.height = '180px'
    await expect.poll(() => card.getBoundingClientRect().bottom).toBeLessThanOrEqual(window.innerHeight - 16)
    anchor.style.left = 'auto'
    anchor.style.right = '0'
    window.dispatchEvent(new Event('resize'))
    expect(card.getBoundingClientRect().right).toBeLessThan(anchor.getBoundingClientRect().left)
  } finally {
    wrapper.unmount()
    anchor.remove()
  }
  expect(document.querySelector('[role="tooltip"]')).toBeNull()
})

it.each(['left', 'right'] as const)('never overlaps a wide %s panel', async side => {
  const panel = document.createElement('div')
  const anchor = document.createElement('div')
  panel.style.cssText = 'position:fixed;top:0;' + side + ':0;width:calc(100vw - 212px)'
  anchor.style.cssText = 'height:36px;width:50px'
  panel.append(anchor)
  document.body.append(panel)
  const wrapper = mount(ResourcePreview, { props: { anchor, panel }, slots: { default: 'M31' } })
  try {
    const card = document.querySelector<HTMLElement>('[role="tooltip"]')!
    await expect.poll(() => card.getBoundingClientRect().width).toBe(180)
    const bounds = panel.getBoundingClientRect()
    const rect = card.getBoundingClientRect()
    expect(side === 'left' ? rect.left - bounds.right : bounds.left - rect.right).toBe(16)
    expect(rect.top).toBeGreaterThanOrEqual(16)
    panel.style.width = 'calc(100vw - 192px)'
    await expect.poll(() => card.getBoundingClientRect().width).toBe(160)
    panel.style.width = 'calc(100vw - 191px)'
    await expect.poll(() => card.style.visibility).toBe('hidden')
    panel.style.width = 'calc(100vw - 270px)'
    await expect.poll(() => card.style.visibility).toBe('visible')
    expect(card.getBoundingClientRect().width).toBe(200)
  } finally {
    wrapper.unmount()
    panel.remove()
  }
})
