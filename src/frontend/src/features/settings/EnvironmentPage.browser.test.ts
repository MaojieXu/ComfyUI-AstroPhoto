import { createApp, h, nextTick, ref } from 'vue'
import type { PreferenceSection } from './environment'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { confirmKey } from '@/host/types'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import '@/styles/index.css'
import { userEvent } from 'vitest/browser'
import { TooltipProvider } from '@/shared/ui'
import SettingsPage from './SettingsPage.vue'

const environmentPreferences = {
  memory_limit_bytes: 8 * 2 ** 30, minimum_system_free_bytes: 2 ** 30, cpu_limit_percent: 75, automatic_reclamation: true,
  conversion_workers: 4, conversion_memory_bytes: 2 ** 31, max_decoded_bytes: 2 ** 29,
  hover_enabled: true, node_auto_preview: true, hover_delay_ms: 120, max_edge: 512, cache_bytes: 2 ** 25,
  data_home: 'D:/' + 'TestFolder'.repeat(18), mcp_port: 8765,
}
const environmentSnapshot = {
  preference_schema: { mcp_port: { minimum: 1000, maximum: 9000 } },
  revision: 0, values: environmentPreferences, effective: environmentPreferences, defaults: environmentPreferences, pixel_limit: 2 ** 29,
  sources: Object.fromEntries(Object.keys(environmentPreferences).map(preferenceKey => [preferenceKey, 'default'])),
  choices: {
    ...Object.fromEntries(Object.entries(environmentPreferences).map(([preferenceKey, preferenceValue]) => [preferenceKey, [preferenceValue]])),
    max_edge: [512, 2048, 4096, 8192, 0],
  },
  restart_required: [], storage: { free: 1234, total: 3456, registered: 0 },
  diagnostics: {
    database: 'PostgreSQL', available: true, version: '18.6', database_bytes: 2048, media_path: environmentPreferences.data_home + '/storage',
    postgres_connected: true, zarr_connected: false,
    dependencies: [{ name: 'embedded-postgres', version: '18.6.3', status: 'ready' }, { name: 'zarr', status: 'missing' }],
  },
}

/** Check alignment and scrolling across narrow and wide panels. */
function checkEnvironmentPanelWidths(root: HTMLElement) {
  for (const width of [280, 320, 420, 496, 560, 760]) {
    root.style.width = width + 'px'
    const environmentPanel = root.querySelector<HTMLElement>('.ap-panel')!
    expect(environmentPanel.scrollWidth).toBeLessThanOrEqual(environmentPanel.clientWidth + 1)
    const scrollBody = environmentPanel.querySelector<HTMLElement>('.ap-scroll-body')!
    const footerBounds = environmentPanel.querySelector('footer')?.getBoundingClientRect()
    expect(scrollBody.scrollWidth).toBeLessThanOrEqual(scrollBody.clientWidth + 1)
    if (footerBounds) expect(scrollBody.getBoundingClientRect().bottom).toBeLessThanOrEqual(footerBounds.top + 1)
    expect(environmentPanel.querySelector('.group-heading button.help')).toBeNull()
    const helpers = environmentPanel.querySelectorAll('.caption button')
    expect(helpers.length).toBeGreaterThan(0)
    for (const button of helpers) {
      const label = button.previousElementSibling!.getBoundingClientRect()
      const gap = button.getBoundingClientRect().left - label.right
      expect(gap).toBeGreaterThanOrEqual(0)
      expect(gap).toBeLessThanOrEqual(5)
    }
    const rows = environmentPanel.querySelectorAll('.env-row')
    expect(rows).toHaveLength(3)
    if (width <= 560) expect(rows[0].getBoundingClientRect().right).toBeCloseTo(rows[2].getBoundingClientRect().right)
    expect(environmentPanel.clientWidth).toBeGreaterThan(200)
    if (footerBounds) expect(footerBounds.bottom).toBeLessThanOrEqual(environmentPanel.getBoundingClientRect().bottom + 1)
  }
}

it.each(['zh', 'en'])('edits preferences at changing sidebar widths (%s)', async locale => {
  let remotePreferences = environmentSnapshot
  const writes: unknown[] = []
  const owner = useRuntimeStatus(async (route, init) => {
    if (route.endsWith('/status')) return Response.json({
      runtime_id: 'test', status: 'ready', mcp: { status: 'running' },
      capabilities: {}, storage: { status: 'ready', instance_id: 'test' },
    })
    if (route.endsWith('/resources/status')) return Response.json({
      managed_memory_bytes: 200, reserved_growth_bytes: 500, available_physical_bytes: 10000, available_commit_bytes: 10000,
      managed_cpu_percent: null, waiting_task_count: 0, pressure_level: 'normal', memory_limit_enforced: true,
      cpu_limit_enforced: true, active_memory_limit_bytes: environmentPreferences.memory_limit_bytes, active_cpu_limit_percent: 75, waiting: [],
    })
    expect(route.endsWith('/settings/environment')).toBe(true)
    if (init.method === 'PATCH') {
      writes.push(JSON.parse(String(init.body)))
      if (remotePreferences.revision) return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      remotePreferences = { ...environmentSnapshot, revision: 1, values: { ...environmentPreferences, hover_enabled: false, node_auto_preview: false } }
    }
    return Response.json(remotePreferences)
  })
  await owner.refresh()
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = 'display:flex;flex-direction:column;height:480px'
  document.body.append(root)
  const sectionName = ref<PreferenceSection>('library')
  const app = createApp(() => h(TooltipProvider, () => h(SettingsPage, { owner, settingsPageName: sectionName.value })))
  app.provide(confirmKey, async () => true)
  app.use(createFrontendI18n(locale))
  app.mount(root)
  try {
    await vi.waitFor(() => expect(root.querySelector('#env-path')).toBeTruthy())
    expect(root.textContent).not.toContain('PostgreSQL 18.6')
    expect(root.textContent).toContain(locale === 'zh' ? '存储管理' : 'Storage management')
    sectionName.value = 'performance'
    await vi.waitFor(() => expect(root.querySelector('#env-max_decoded_bytes')).toBeTruthy())
    root.querySelector('details')!.open = true
    checkEnvironmentPanelWidths(root)
    const trigger = root.querySelector<HTMLButtonElement>('label[for="env-max_decoded_bytes"] + button')!
    const getTooltipText = () => document.body.querySelector('[data-testid="tooltip-text"]')?.textContent
    await userEvent.hover(trigger)
    await vi.waitFor(() => expect(getTooltipText()).toContain('512 MiB'))
    await userEvent.unhover(trigger)
    await vi.waitFor(() => expect(getTooltipText()).toBeUndefined())
    // The tooltip dismisses on scroll. Settle the resized sidebar before moving keyboard focus.
    trigger.scrollIntoView({ block: 'center', behavior: 'instant' })
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    root.querySelector<HTMLElement>('#env-max_decoded_bytes')!.focus({ preventScroll: true })
    await userEvent.keyboard('{Shift>}{Tab}{/Shift}')
    expect(document.activeElement).toBe(trigger)
    await vi.waitFor(() => expect(getTooltipText()).toContain('512 MiB'))
    await userEvent.keyboard('{Escape}')
    await vi.waitFor(() => expect(getTooltipText()).toBeUndefined())
    sectionName.value = 'preview'
    await vi.waitFor(() => expect(root.querySelector('#env-hover')).toBeTruthy())
    const submitButton = () => root.querySelector<HTMLButtonElement>('button[type=submit]')
    expect(submitButton()).toBeNull()
    root.querySelector<HTMLElement>('#env-hover')!.click()
    const automatic = root.querySelector<HTMLElement>('#env-node-auto-preview')!
    expect(automatic.getAttribute('aria-checked')).toBe('true')
    automatic.click()
    await nextTick()
    expect(submitButton()!.disabled).toBe(false)
    submitButton()!.click()
    await vi.waitFor(() => expect(owner.state.value.snapshot?.preview?.hover_enabled).toBe(false))
    expect(owner.state.value.snapshot?.preview).toMatchObject({ node_auto_preview: false, max_edge: 512 })
    expect(writes).toEqual([{ expected_revision: 0, changes: { hover_enabled: false, node_auto_preview: false } }])
    expect(submitButton()).toBeNull()
    sectionName.value = 'ai'
    await vi.waitFor(() => expect(root.querySelector('#env-port')).toBeTruthy())
    root.querySelector('details')!.open = true
    const port = root.querySelector<HTMLInputElement>('#env-port')!
    expect(port.min).toBe('1000')
    expect(port.max).toBe('9000')
    port.value = '9001'
    port.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    expect(port.getAttribute('aria-invalid')).toBe('true')
    expect(submitButton()!.disabled).toBe(true)
    root.querySelector<HTMLButtonElement>('header button:last-child')!.click()
    await nextTick()
    expect(port.value).toBe('8765')
    expect(submitButton()).toBeNull()
    sectionName.value = 'preview'
    await vi.waitFor(() => expect(root.querySelector('#env-hover')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('header button:last-child')!.click()
    await nextTick()
    expect(root.querySelector('#env-node-auto-preview')?.getAttribute('aria-checked')).toBe('true')
    expect(submitButton()!.disabled).toBe(false)
    expect(writes).toHaveLength(1)
    remotePreferences = { ...environmentSnapshot, revision: 2 }
    submitButton()!.click()
    await vi.waitFor(() => expect(root.querySelector('[role=alert] .body > button:not(:disabled)')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('[role=alert] .body > button:not(:disabled)')!.click()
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
