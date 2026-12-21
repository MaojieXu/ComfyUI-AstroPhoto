import { createApp, h, ref } from 'vue'
import { describe, expect, it, onTestFinished } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import '@/styles/index.css'
import InputSlider from './InputSlider.vue'

function renderSliders(labels: string[], { step = 0.01, initial = 0.35, max = 1 } = {}) {
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.width = '216px'
  document.body.append(root)
  const values = ref(labels.map(() => initial))
  const app = createApp(() => labels.map((label, index) => h(InputSlider, {
    key: label,
    label,
    min: 0,
    max,
    step,
    modelValue: values.value[index],
    'onUpdate:modelValue': (next: number) => { values.value[index] = next },
  })))
  app.use(createFrontendI18n('en')).mount(root)
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })
  return { root, values }
}

describe('InputSlider', () => {
  it.each(['Enter', 'Tab', 'blur'])('restores an empty edit on %s', async action => {
    const { values } = renderSliders(['Strength'])
    const input = page.getByRole('spinbutton', { name: 'Strength' })
    await input.click()
    await userEvent.keyboard('{Control>}a{/Control}{Backspace}')
    await expect.element(input).toHaveValue('')
    if (action === 'blur') (input.element() as HTMLInputElement).blur()
    else await userEvent.keyboard(`{${action}}`)
    await expect.element(input).toHaveValue('0.35')
    await expect.element(page.getByRole('slider', { name: 'Strength' })).toHaveAttribute('aria-valuenow', '0.35')
    expect(values.value[0]).toBe(0.35)
    await page.getByRole('button', { name: 'Increase Strength' }).click()
    await expect.element(input).toHaveValue('0.36')
  })

  it('identifies each thumb by its field name', async () => {
    const { values } = renderSliders(['Strength', 'Radius'])
    const strength = page.getByRole('slider', { name: 'Strength' })
    const radius = page.getByRole('slider', { name: 'Radius' })
    await expect.element(strength).toBeVisible()
    await expect.element(radius).toBeVisible()
    await radius.click()
    await userEvent.keyboard('{ArrowRight}')
    expect(values.value).toEqual([0.35, 0.36])
  })

  it('keeps pointer, keyboard, stepper and numeric input in sync without a preview page', async () => {
    const { root, values } = renderSliders(['Strength'])
    const input = page.getByRole('spinbutton', { name: 'Strength' })
    const thumb = page.getByRole('slider', { name: 'Strength' })
    const bar = root.querySelector<HTMLElement>('[data-slot="slider-track"]')!
    expect(bar.getBoundingClientRect().width).toBeGreaterThan(40)
    expect(root.scrollWidth).toBe(root.clientWidth)
    await page.getByRole('button', { name: 'Increase Strength' }).click()
    await expect.element(thumb).toHaveAttribute('aria-valuenow', '0.36')
    await thumb.click()
    await userEvent.keyboard('{ArrowRight}')
    await expect.element(input).toHaveValue('0.37')
    await input.fill('0.75')
    await userEvent.keyboard('{Enter}')
    await expect.element(thumb).toHaveAttribute('aria-valuenow', '0.75')
    await userEvent.dragAndDrop(thumb, bar, { steps: 12 })
    expect(values.value[0]).toBeCloseTo(0.5, 1)
    await input.fill('2')
    await userEvent.keyboard('{Enter}')
    await expect.element(thumb).toHaveAttribute('aria-valuenow', '1')
    await expect.element(page.getByRole('button', { name: 'Increase Strength' })).toBeDisabled()
  })

  it('preserves the black point precision in the thumb, number input and submitted value', async () => {
    const { values } = renderSliders(['Black Point'], { step: 0.0001, initial: 0, max: 0.99 })
    const input = page.getByRole('spinbutton', { name: 'Black Point' })
    const thumb = page.getByRole('slider', { name: 'Black Point' })
    await expect.element(input).toHaveValue('0')
    const handle = thumb.element() as HTMLElement
    handle.focus()
    await userEvent.keyboard('{ArrowRight}')
    await expect.element(input).toHaveValue('0.0001')
    expect(values.value[0]).toBe(0.0001)

    for (const [text, commit] of [['0.0004', 'Tab'], ['0.001', 'Enter'], ['0.99', 'Tab']]) {
      await input.fill(text)
      await userEvent.keyboard(`{${commit}}`)
      await expect.element(input).toHaveValue(text)
      await expect.element(thumb).toHaveAttribute('aria-valuenow', text)
      expect(values.value[0]).toBe(Number(text))
    }
  })
})
