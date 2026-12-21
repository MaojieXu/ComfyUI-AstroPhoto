import { createApp, h, nextTick } from 'vue'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { confirmKey } from '@/host/types'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import '@/styles/index.css'
import { page, userEvent } from 'vitest/browser'
import { TooltipProvider } from '@/shared/ui'
import SettingsPage from './SettingsPage.vue'

const values = {
  conversion_workers: 4, conversion_memory_bytes: 2 ** 31, max_decoded_bytes: 2 ** 29,
  hover_enabled: true, node_auto_preview: true, hover_delay_ms: 120, preview_compute_factor: 2, max_edge: 512, cache_bytes: 2 ** 25,
  data_home: 'D:/' + 'TestFolder'.repeat(18), mcp_port: 8765,
}
const data = {
  revision: 0, values, effective: values, defaults: values, pixel_limit: 2 ** 29,
  sources: Object.fromEntries(Object.keys(values).map(k => [k, 'default'])),
  choices: {
    ...Object.fromEntries(Object.entries(values).map(([k, v]) => [k, [v]])),
    max_edge: [512, 2048, 4096, 8192, 0],
    preview_compute_factor: [1, 2, 4, 8, 16, 32],
  },
  restart_required: [], storage: { free: 1234, total: 3456, registered: 0 },
}

it.each(['zh', 'en'])('edits preferences at changing sidebar widths (%s)', async locale => {
  let remote = data
  const writes: unknown[] = []
  const owner = useRuntimeStatus(async (route, init) => {
    if (route.endsWith('/status')) return Response.json({
      runtime_id: 'test', status: 'ready', mcp: { status: 'running' },
      capabilities: {}, storage: { status: 'ready', instance_id: 'test' },
    })
    expect(route.endsWith('/settings/environment')).toBe(true)
    if (init.method === 'PATCH') {
      writes.push(JSON.parse(String(init.body)))
      if (remote.revision) return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      remote = { ...data, revision: 1, values: { ...values, hover_enabled: false, node_auto_preview: false, preview_compute_factor: 1 } }
      return Response.json(remote)
    }
    return Response.json(remote)
  })
  await owner.refresh()
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = 'display:flex;flex-direction:column;height:480px'
  document.body.append(root)
  const app = createApp(() => h(TooltipProvider, () => h(SettingsPage, { owner, page: 'environment' })))
  app.provide(confirmKey, async () => true)
  app.use(createFrontendI18n(locale))
  app.mount(root)
  try {
    await vi.waitFor(() => expect(root.querySelector('#env-path')).toBeTruthy())
    for (const width of [280, 320, 420, 496, 560, 760]) {
      root.style.width = width + 'px'
      const panel = root.querySelector<HTMLElement>('.ap-panel')!
      expect(panel.scrollWidth).toBeLessThanOrEqual(panel.clientWidth + 1)
      const body = panel.querySelector<HTMLElement>('.ap-scroll-body')!
      const footer = panel.querySelector('footer')!.getBoundingClientRect()
      expect(body.scrollWidth).toBeLessThanOrEqual(body.clientWidth + 1)
      expect(body.getBoundingClientRect().bottom).toBeLessThanOrEqual(footer.top + 1)
      const actions = panel.querySelector('.ap-tools')!
      expect(actions.lastElementChild!.getBoundingClientRect().left - actions.firstElementChild!.getBoundingClientRect().right).toBeLessThan(10)
      expect(panel.querySelector('.group-heading .pi-info-circle')).toBeNull()
      const helpers = panel.querySelectorAll('.caption button')
      expect(helpers.length).toBe(8)
      for (const button of helpers) {
        const label = button.previousElementSibling!.getBoundingClientRect()
        const gap = button.getBoundingClientRect().left - label.right
        expect(gap).toBeGreaterThanOrEqual(0)
        expect(gap).toBeLessThanOrEqual(5)
      }
      const rows = panel.querySelectorAll('.env-row')
      const right = (index: number) => rows[index].getBoundingClientRect().right
      expect(right(0)).toBeCloseTo(right(9))
      expect(right(1)).toBeCloseTo(right(4))
      expect(right(2)).toBeCloseTo(right(5))
      expect(right(2)).toBeCloseTo(right(9))
      if (width <= 560) expect(right(1)).toBeCloseTo(right(9))
      expect(panel.clientWidth).toBeGreaterThan(200)
      expect(panel.querySelector('footer')!.getBoundingClientRect().bottom).toBeLessThanOrEqual(panel.getBoundingClientRect().bottom + 1)
    }
    expect(root.textContent).not.toMatch(/系统信息|System information|当前每张图像|decoded image limit/)
    const trigger = root.querySelector<HTMLButtonElement>('label[for="env-max_decoded_bytes"] + button')!
    const tooltip = () => document.body.querySelector('[data-testid="tooltip-text"]')?.textContent
    await userEvent.hover(trigger)
    await vi.waitFor(() => expect(tooltip()).toContain('512 MiB'))
    await userEvent.unhover(trigger)
    await vi.waitFor(() => expect(tooltip()).toBeUndefined())
    trigger.focus()
    await userEvent.keyboard('{Tab}{Shift>}{Tab}{/Shift}')
    expect(document.activeElement).toBe(trigger)
    await vi.waitFor(() => expect(tooltip()).toContain('512 MiB'))
    await userEvent.keyboard('{Escape}')
    await vi.waitFor(() => expect(tooltip()).toBeUndefined())
    const save = root.querySelector<HTMLButtonElement>('button[type=submit]')!
    expect(save.disabled).toBe(true)
    root.querySelector<HTMLElement>('#env-hover')!.click()
    const automatic = root.querySelector<HTMLElement>('#env-node-auto-preview')!
    expect(automatic.getAttribute('aria-checked')).toBe('true')
    automatic.click()
    expect(root.querySelector('#env-max_edge')).toBeNull()
    await page.elementLocator(root.querySelector<HTMLElement>('#env-preview_compute_factor')!).click()
    for (const factor of ['1/2', '1/4', '1/8', '1/16', '1/32'])
      await expect.element(page.getByRole('option', { name: factor, exact: true })).toBeVisible()
    await page.getByRole('option', { name: locale === 'zh' ? '全分辨率' : 'Full resolution', exact: true }).click()
    await nextTick()
    expect(save.disabled).toBe(false)
    save.click()
    await vi.waitFor(() => expect(owner.state.value.snapshot?.preview?.hover_enabled).toBe(false))
    expect(owner.state.value.snapshot?.preview).toMatchObject({ node_auto_preview: false, preview_compute_factor: 1, max_edge: 512 })
    expect(writes).toEqual([{ expected_revision: 0, changes: { hover_enabled: false, node_auto_preview: false, preview_compute_factor: 1 } }])
    expect(save.disabled).toBe(true)
    const port = root.querySelector<HTMLInputElement>('#env-port')!
    port.value = '65536'
    port.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    expect(port.getAttribute('aria-invalid')).toBe('true')
    expect(save.disabled).toBe(true)
    root.querySelector<HTMLButtonElement>('header button:last-child')!.click()
    await nextTick()
    expect(port.value).toBe('8765')
    expect(automatic.getAttribute('aria-checked')).toBe('true')
    expect(save.disabled).toBe(false)
    expect(writes).toHaveLength(1)
    remote = { ...data, revision: 2 }
    save.click()
    await vi.waitFor(() => expect(root.querySelector('[role=alert] > button:not(:disabled)')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('[role=alert] > button:not(:disabled)')!.click()
    await vi.waitFor(() => expect(owner.state.value.snapshot?.preview?.revision).toBe(2))
    expect(owner.state.value.snapshot?.preview?.hover_enabled).toBe(true)
    expect(writes).toHaveLength(2)
    expect(writes[1]).toMatchObject({ changes: { node_auto_preview: null } })
  } finally {
    app.unmount()
    owner.dispose()
    root.remove()
  }
})
