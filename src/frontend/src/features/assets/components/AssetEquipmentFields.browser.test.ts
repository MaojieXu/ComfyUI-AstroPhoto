import { checkFormWidths } from '../../../../tests/support/formLayout'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createApiClient } from '@/api/client'
import { catalogSource } from '@/host/nodeCatalog'
import { mountTestSidebar } from '../../../../tests/support/mountTestSidebar'
import type { AssetDetail } from '../model/types'
import '@/styles/index.css'

it('skips retired cameras by keyboard and sends the edited title and camera together through the sidebar client', async () => {
  const asset: AssetDetail = {
    id: 37, name: 'M42', media_type: 'sequence', role: 'capture', is_calibrated: false, frame_type: 'light', origin: 'imported',
    row_version: 8, file_count: 1, excluded_count: 0, created_at_utc: '2026-01-01', updated_at_utc: '2026-01-01',
    target: null, captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null, exposure_s: null,
    total_exposure_s: null, unexcluded_exposure_s: null, match: null, notes: null,
    camera_id: null, primary_optics_id: null, equipment_setup_id: null, capture_fields: { offset: 20 }, equipment_snapshot: null,
    read_state: 'unchecked', size_bytes: 100,
  }
  const cameras = [
    { id: 5, name: 'Retired', product_name: 'CCD', equipment_type: 'camera', status: 'inactive', row_version: 1 },
    { id: 7, name: 'Current', product_name: 'CMOS', equipment_type: 'camera', status: 'active', row_version: 6 },
  ]
  const writes: unknown[] = []
  const apiClient = createApiClient(async (route, init) => {
    const { pathname, searchParams } = new URL(route, location.origin)
    if (pathname.endsWith('/status')) return Response.json({
      runtime_id: 'runtime', status: 'ready', storage: { status: 'ready', instance_id: 'library' }, mcp: { status: 'stopped' },
      capabilities: Object.fromEntries(['assets', 'asset_edit', 'equipment', 'equipment_setups'].map(key => [key, { available: true }])),
    })
    if (pathname === '/astrophoto/v1/assets/37') {
      if (init.method === 'PATCH') {
        const payload = JSON.parse(String(init.body))
        writes.push(payload)
        asset.name = payload.name
        asset.camera_id = payload.camera_id
        asset.row_version++
      }
      return Response.json(asset)
    }
    if (pathname.endsWith('/files')) return Response.json({
      asset_id: asset.id, row_version: asset.row_version, excluded_count: 0, items: [], total: 0, next_cursor: null,
    })
    const items = searchParams.get('media_type') === 'sequence' ? [asset] : searchParams.get('type') === 'camera' ? cameras : []
    return Response.json({ items, total: items.length, next_cursor: null })
  })
  const panel = document.createElement('aside')
  panel.style.cssText = 'width: 320px; height: 650px;'
  document.body.append(panel)
  const unmount = mountTestSidebar(panel, {
    getLocale: () => 'zh', hostSettingEvents: new EventTarget(), confirm: async () => false, apiClient, catalog: catalogSource(async () => []),
  })
  try {
    await page.getByRole('tab', { name: '素材' }).click()
    await page.getByText('M42', { exact: true }).click()
    await page.getByRole('button', { name: '编辑', exact: true }).click()
    const name = page.getByRole('textbox', { name: '素材名称' })
    await name.fill('Orion')
    const nameClasses = name.element().classList
    await page.getByRole('button', { name: /拍摄设备/ }).click()
    const camera = page.getByRole('combobox', { name: '相机', exact: true })
    await expect.poll(() => panel.querySelector('option[value="7"]')?.textContent).toContain('Current')
    await expect.element(camera).toBeVisible()
    await expect.element(camera).toBeEnabled()
    const control = camera.element()
    for (const token of ['h-10', 'rounded-lg', 'border-none']) {
      expect(nameClasses.contains(token)).toBe(true)
      expect(control.classList.contains(token)).toBe(true)
    }
    expect(control.querySelector('option[value="5"]')?.matches(':disabled')).toBe(true)
    if (!(control instanceof HTMLSelectElement)) throw new Error('Expected a camera selector')
    control.focus()
    await expect.element(camera).toHaveFocus()
    await userEvent.keyboard('{ArrowDown}')
    await expect.element(camera).toHaveValue('7')
    await page.getByRole('button', { name: '完成', exact: true }).click()
    await expect.element(page.getByRole('combobox', { name: '校正状态' })).toBeVisible()
    await page.getByRole('button', { name: '校正状态说明', exact: true }).hover()
    await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('记录图像是否已经校正。修改标记不会处理图像。')
    await userEvent.keyboard('{Escape}')
    await page.getByRole('button', { name: /拍摄信息/ }).click()
    checkFormWidths(panel)
    const gain = page.getByRole('spinbutton', { name: 'Gain', exact: true })
    await gain.fill('12.5')
    await userEvent.keyboard('{Tab}')
    const offset = page.getByRole('spinbutton', { name: 'Offset', exact: true })
    await offset.fill('')
    await userEvent.keyboard('{Tab}')
    await page.getByRole('button', { name: '完成', exact: true }).click()
    await page.getByRole('button', { name: '保存', exact: true }).click()
    await expect.element(page.getByRole('heading', { name: 'Orion' })).toBeVisible()
    expect(writes).toEqual([{ name: 'Orion', expected_version: 8, capture_fields: { gain: 12.5, offset: null }, camera_id: 7, equipment_basis: { devices: [{ id: 7, row_version: 6 }] } }])
  } finally {
    unmount()
    panel.remove()
  }
})
