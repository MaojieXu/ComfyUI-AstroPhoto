import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { expect, it } from 'vitest'
import { DropdownMenuContent, DropdownMenuItem, DropdownMenuPortal, DropdownMenuRoot, DropdownMenuTrigger } from '@/shared/ui'
import ResourceDialog from './ResourceDialog.vue'

const Menu = defineComponent({
  setup: () => () => h(DropdownMenuRoot, { open: true }, () => [
    h(DropdownMenuTrigger, null, () => 'Sort'),
    h(DropdownMenuPortal, null, () => h(DropdownMenuContent, null, () => h(DropdownMenuItem, null, () => 'Name'))),
  ]),
})

it('uses the same portal system for the dialog and the nested menu', async () => {
  const wrapper = mount(ResourceDialog, { props: { open: true, title: 'Choose asset' }, slots: { default: Menu } })
  await flushPromises()
  const dialog = document.body.querySelector('[role="dialog"]')!
  expect(dialog.textContent).toContain('Choose asset')
  expect(dialog.tagName).not.toBe('DIALOG')
  expect(document.body.querySelector('[role="menuitem"]')?.textContent).toBe('Name')
  await wrapper.setProps({ open: false })
  await flushPromises()
  expect(document.body.querySelector('[role="menuitem"]')).toBeNull()
})
