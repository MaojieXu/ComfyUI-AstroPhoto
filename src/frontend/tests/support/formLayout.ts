import { expect } from 'vitest'

export function checkFormWidths(panel: HTMLElement) {
  const initial = panel.style.width
  try {
    for (const width of [240, 288, 320, 360, 480, 560, 768, 960]) {
      panel.style.width = width + 'px'
      const fields = [...panel.querySelectorAll<HTMLElement>('.ap-setting-group.responsive .item')]
        .filter(field => field.offsetWidth)
      expect(fields.length, 'Visible fields at ' + width).toBeGreaterThan(0)
      const bounds = panel.getBoundingClientRect()
      const layout = fields[0]!.closest<HTMLElement>('.ap-form-layout')!
      expect(layout.clientWidth).toBeLessThanOrEqual(760)
      expect(layout.scrollWidth, 'Layout overflow at ' + width).toBeLessThanOrEqual(layout.clientWidth + 1)
      const actions = [...panel.querySelectorAll<HTMLElement>('.ap-form-actions')].filter(row => row.offsetWidth)
      expect(actions.length).toBeGreaterThan(0)
      for (const row of actions) {
        expect(row.scrollWidth, 'Actions overflow at ' + width).toBeLessThanOrEqual(row.clientWidth + 1)
        const buttons = [...row.querySelectorAll('button')]
        expect(buttons[0]?.type).toBe('button')
        for (const button of buttons) {
          expect(button.getBoundingClientRect().height).toBeGreaterThanOrEqual(32)
        }
      }
      for (const group of panel.querySelectorAll<HTMLElement>('.ap-setting-group.responsive')) {
        if (!group.offsetWidth) continue
        expect(group.clientWidth, 'Group width at ' + width).toBeLessThanOrEqual(760)
        expect(group.scrollWidth, 'Group overflow at ' + width).toBeLessThanOrEqual(group.clientWidth + 1)
      }
      for (const field of fields) {
        const name = field.querySelector('label')?.textContent + ' at ' + width
        const help = field.querySelector<HTMLButtonElement>('.caption .help')
        if (help) {
          const label = field.querySelector('label')!.getBoundingClientRect()
          const icon = help.getBoundingClientRect()
          expect(help.type).toBe('button')
          expect(icon.left - label.right, name).toBeGreaterThanOrEqual(0)
          expect(icon.left - label.right, name).toBeLessThanOrEqual(5)
        }
        const control = field.querySelector<HTMLElement>('.control')!
        const rect = control.getBoundingClientRect()
        expect(rect.left, name).toBeGreaterThanOrEqual(bounds.left - 1)
        expect(rect.right, name).toBeLessThanOrEqual(bounds.right + 1)
        expect(field.scrollWidth, name).toBeLessThanOrEqual(field.clientWidth + 1)
        expect(control.scrollWidth, name).toBeLessThanOrEqual(control.clientWidth + 1)
        if (field.classList.contains('number') && field.closest('.ap-setting-group')!.clientWidth >= 288) {
          expect(rect.width, name).toBeLessThanOrEqual(160)
        }
      }
    }
  } finally {
    panel.style.width = initial
  }
}
