import { createApp, h, ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { Input, Switch } from '@/shared/ui'
import '@/styles/index.css'
import FormActions from './FormActions.vue'
import FormLayout from './FormLayout.vue'
import SettingGroup from './SettingGroup.vue'
import FormItem from './FormItem.vue'

type FieldSlot = Parameters<NonNullable<InstanceType<typeof FormItem>['$slots']['default']>>[0]

describe('FormItem', () => {
  it.each(['每帧曝光时间（秒）', 'Exposure time per frame (seconds)'])('sizes fields by available group width for %s', label => {
    const root = document.createElement('div')
    document.body.append(root)
    const field = (id: string, size: 'number' | 'date' | 'notes') =>
      h(FormItem, { id, label, size }, {
        default: ({ control }: FieldSlot) => h(Input, { ...control, type: size === 'date' ? 'datetime-local' : 'text' }),
      })
    const app = createApp(() => h(FormLayout, () =>
      h(SettingGroup, { responsive: true }, () => [
        field('gain', 'number'), field('offset', 'number'), field('date', 'date'), field('notes', 'notes'),
      ])))
    app.mount(root)
    const rect = (selector: string) => root.querySelector(selector)!.getBoundingClientRect()
    try {
      for (const width of [240, 287, 288, 320, 360, 480, 559, 560, 768, 960]) {
        root.style.width = width + 'px'
        const gain = rect('#gain')
        const offset = rect('#offset')
        const caption = rect('label[for=gain]')
        if (width < 288) expect(gain.top).toBeGreaterThan(caption.bottom)
        else {
          expect(gain.left).toBeGreaterThan(caption.right)
          expect(gain.width).toBeLessThanOrEqual(160)
        }
        if (width >= 560) {
          expect(offset.top).toBeCloseTo(gain.top)
          expect(offset.left).toBeGreaterThan(gain.right)
        } else expect(offset.top).toBeGreaterThan(gain.bottom)
        expect(rect('#date').width).toBeLessThanOrEqual(280)
        expect(rect('#notes').width).toBeCloseTo(Math.min(760, width))
        expect(root.scrollWidth).toBeLessThanOrEqual(width)
      }
    } finally {
      app.unmount()
      root.remove()
    }
  })

  it('wraps long actions and keeps cancel independent of native form submission', async () => {
    const root = document.createElement('form')
    root.style.width = '240px'
    document.body.append(root)
    let cancelled = false
    let submitted = false
    root.onsubmit = event => { event.preventDefault(); submitted = true }
    const app = createApp(() => h(FormActions, {
      cancelLabel: 'Return to the previous step', onCancel: () => { cancelled = true },
    }, () => h('button', { type: 'submit' }, 'Confirm the updated session details')))
    app.mount(root)
    try {
      const [back, save] = root.querySelectorAll('button')
      expect(root.scrollWidth).toBeLessThanOrEqual(root.clientWidth)
      expect(save.getBoundingClientRect().top).toBeGreaterThanOrEqual(back.getBoundingClientRect().bottom)
      back.click()
      expect(cancelled).toBe(true)
      expect(submitted).toBe(false)
      save.click()
      expect(submitted).toBe(true)
    } finally {
      app.unmount()
      root.remove()
    }
  })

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
