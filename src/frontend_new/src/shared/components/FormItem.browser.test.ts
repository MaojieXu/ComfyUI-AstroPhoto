import { createApp, h, ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { Input, Switch } from '@/shared/ui'
import '@/styles/index.css'
import SettingGroup from './SettingGroup.vue'
import FormItem from './FormItem.vue'

type FieldSlot = Parameters<NonNullable<InstanceType<typeof FormItem>['$slots']['default']>>[0]

describe('FormItem', () => {
  it('stacks text fields in narrow groups while keeping switches aligned and distinguishable', async () => {
    const root = document.createElement('div')
    root.className = 'astrophoto-ui'
    root.style.cssText = 'width: 360px; --foreground: white; --border: gray;'
    document.body.append(root)
    const enabled = ref(true)
    const app = createApp(() => h(SettingGroup, { title: 'Preview' }, () => [
      h(FormItem, { id: 'name', label: 'Name' }, {
        default: ({ control }: FieldSlot) => h(Input, control),
      }),
      h(FormItem, { id: 'enabled', label: 'Enabled', size: 'compact' }, {
        default: ({ control }: FieldSlot) => h(Switch, {
          ...control,
          modelValue: enabled.value,
          'onUpdate:modelValue': (next: boolean) => { enabled.value = next },
        }),
      }),
    ]))
    app.mount(root)
    const rect = (selector: string) => root.querySelector(selector)!.getBoundingClientRect()
    try {
      expect(rect('#name').left).toBeGreaterThan(rect('label[for="name"]').right)
      expect(rect('#name').right).toBeCloseTo(rect('#enabled').right)
      root.style.width = '220px'
      expect(rect('#name').top).toBeGreaterThan(rect('label[for="name"]').bottom)
      expect(rect('#enabled').left).toBeGreaterThan(rect('label[for="enabled"]').right)
      const toggle = page.getByRole('switch', { name: 'Enabled' })
      const track = root.querySelector('#enabled > span')!
      const checked = getComputedStyle(track).backgroundColor
      expect(checked).toBe(getComputedStyle(root).color)
      await toggle.click()
      await expect.poll(() => getComputedStyle(track).backgroundColor).not.toBe(checked)
    } finally {
      app.unmount()
      root.remove()
    }
  })
})
