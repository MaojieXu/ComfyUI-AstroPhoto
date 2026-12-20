import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h, ref } from 'vue'
import TreeExplorerV2 from './TreeExplorerV2.vue'
import type { TreeEntry } from './treeTypes'

const root: TreeEntry = {
  type: 'folder', icon: '', key: 'root', label: 'Root',
  children: [{
    type: 'folder', icon: 'folder', key: 'group', label: 'Group',
    children: [{ type: 'node', icon: 'asset', key: 'leaf', label: 'Item' }],
  }],
}

it('toggles once from the label or arrow and supports keyboard navigation and independent actions', async () => {
  const expanded = ref<string[]>([])
  const actions = ref(0)
  const wrapper = mount(() => h(TreeExplorerV2, {
    root, expandedKeys: expanded.value,
    'onUpdate:expandedKeys': (keys: string[]) => { expanded.value = keys },
  }, {
    actions: ({ node }: { node: TreeEntry }) => node.type === 'node'
      ? h('button', { onClick(event: MouseEvent) { event.stopPropagation(); actions.value++ } }, 'Action')
      : null,
  }), { attachTo: document.body })
  try {
    const label = page.getByText('Group', { exact: true })
    await label.click()
    const leaf = page.getByText('Item', { exact: true })
    await expect.element(leaf).toBeVisible()
    const left = leaf.element().getBoundingClientRect().left
    await leaf.hover()
    expect(leaf.element().getBoundingClientRect().left).toBe(left)
    await page.getByRole('button', { name: 'Action' }).click()
    expect(actions.value).toBe(1)
    expect(expanded.value).toEqual(['group'])
    const folder = page.getByRole('treeitem', { name: 'Group' })
    const arrow = folder.element().querySelector('i')!
    expect(arrow.getBoundingClientRect().width).toBe(16)
    await page.elementLocator(arrow).click()
    await expect.element(folder).toHaveAttribute('aria-expanded', 'false')
    ;(folder.element() as HTMLElement).focus()
    await userEvent.keyboard('{ArrowRight}')
    await expect.element(leaf).toBeVisible()
    await userEvent.keyboard('{ArrowLeft}')
    await expect.element(folder).toHaveAttribute('aria-expanded', 'false')
  } finally {
    wrapper.unmount()
  }
})

it.each([100, 1000, 10000])('windows %i rows in the page and reaches both keyboard boundaries', async count => {
  const panel = document.createElement('section')
  panel.dataset.treeScroll = ''
  panel.style.cssText = 'height:360px; width:360px; overflow:auto'
  document.body.append(panel)
  const items: TreeEntry[] = Array.from({ length: count }, (_, i) => ({
    type: 'node', icon: '', key: String(i), label: 'Item ' + i,
  }))
  const wrapper = mount(() => h(TreeExplorerV2, {
    root: { ...root, children: items }, expandedKeys: [],
  }), { attachTo: panel })
  const rows = () => panel.querySelectorAll<HTMLElement>('[role="treeitem"]')
  const focused = () => document.activeElement?.getAttribute('data-index')
  try {
    await expect.poll(() => rows().length).toBeGreaterThan(0)
    expect(rows().length).toBeLessThan(60)
    panel.scrollTop = panel.scrollHeight
    await expect.poll(() => rows().item(rows().length - 1)?.dataset.index).toBe(String(count - 1))
    expect(rows().length).toBeLessThan(60)
    panel.scrollTop = 0
    await expect.poll(() => rows()[0]?.dataset.index).toBe('0')
    rows()[0].focus()
    await userEvent.keyboard('{End}')
    await expect.poll(focused).toBe(String(count - 1))
    await expect.poll(() => panel.scrollTop).toBeGreaterThan((count - 12) * 36)
    await userEvent.keyboard('{Home}')
    await expect.poll(focused).toBe('0')
    const first = rows()[0].getBoundingClientRect()
    expect(first.top).toBeGreaterThanOrEqual(panel.getBoundingClientRect().top)
    expect(first.bottom).toBeLessThanOrEqual(panel.getBoundingClientRect().bottom)
    await userEvent.keyboard('{ArrowDown}')
    await expect.poll(focused).toBe('1')
    expect(rows().length).toBeLessThan(60)
  } finally {
    wrapper.unmount()
    panel.remove()
  }
})

it.each([220, 320, 480])('aligns same-level labels and icons through empty/data transitions at %ipx', async width => {
  const panel = document.createElement('section')
  panel.style.cssText = 'height: 320px; width:' + width + 'px; overflow: auto'
  panel.dataset.treeScroll = ''
  const style = document.createElement('style')
  // Emulate only the design system's row utilities absent from standalone Vitest.
  style.textContent = '.test-tree [role=treeitem]{display:flex;align-items:center;gap:12px;overflow:hidden}.test-tree [title]{min-width:0;white-space:nowrap;overflow:hidden}'
  panel.className = 'test-tree'
  panel.append(style)
  document.body.append(panel)
  const child: TreeEntry = { key: 'frame', label: 'Frame', type: 'node', icon: '' }
  const populated = ref(false)
  const expanded = ref<string[]>([])
  const wrapper = mount(() => h(TreeExplorerV2, {
    root: { ...root, children: [
      { key: 'empty', type: 'folder', label: 'Empty', icon: '', children: populated.value ? [child] : [] },
      ...root.children!,
      { key: 'sequence', type: 'node', label: 'Series', icon: '', children: [{ ...child, key: 'member' }] },
      { key: 'single', type: 'node', label: 'Single', icon: '' },
    ] },
    expandedKeys: expanded.value, 'onUpdate:expandedKeys': (keys: string[]) => { expanded.value = keys },
  }, { icon: () => h('span', { class: 'test-icon', style: 'flex:0 0 16px' }) }), { attachTo: panel })
  const row = (label: string) => panel.querySelector('[title="' + label + '"]')!.closest<HTMLElement>('[role=treeitem]')!
  const position = (label: string) => ['.test-icon', '[title]'].map(selector => row(label).querySelector(selector)!.getBoundingClientRect().left)
  try {
    await expect.element(page.getByText('Empty', { exact: true })).toBeVisible()
    const baseline = position('Group')
    for (const label of ['Empty', 'Group', 'Single', 'Series']) {
      expect(position(label)).toEqual(baseline)
      expect(row(label).getBoundingClientRect().height).toBe(36)
      expect(row(label).querySelector('.tree-expander')!.getBoundingClientRect().width).toBe(20)
    }
    expect(row('Empty').querySelector('button, .tree-expander i')).toBeNull()
    expect(row('Single').querySelector('button, .tree-expander i')).toBeNull()
    expect(row('Series').querySelector('button i')!.getBoundingClientRect().width).toBe(16)
    await page.getByText('Empty', { exact: true }).click()
    expect(expanded.value).toEqual([])
    populated.value = true
    await expect.poll(() => row('Empty').querySelector('.tree-expander i')).not.toBeNull()
    expect(position('Empty')).toEqual(baseline)
    await page.getByText('Empty', { exact: true }).click()
    await expect.element(page.getByText('Frame', { exact: true })).toBeVisible()
    expect(position('Frame')[0] - baseline[0]).toBe(24)
    populated.value = false
    await expect.poll(() => row('Empty').querySelector('.tree-expander i')).toBeNull()
    expect(position('Empty')).toEqual(baseline)
    expect(panel.scrollWidth).toBe(panel.clientWidth)
  } finally {
    wrapper.unmount()
    panel.remove()
  }
})
