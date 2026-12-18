import { catalogSource } from '@/host/nodeCatalog'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import type { Transport } from '@/api/types'
import { createApiClient } from '@/api/client'
import { mountSidebar } from '../sidebar/mountSidebar'
import '@/styles/index.css'

function render(
  width: number, height: number, locale: string, transport: Transport,
  { trains = false, devices = true, missing = false, confirm = async () => false } = {},
) {
  const panel = document.createElement('aside')
  panel.style.cssText = `width: ${width}px; height: ${height}px;`
  document.body.append(panel)
  const client = createApiClient(async (route, init) => {
    if (route.endsWith('/storage/operations')) return Response.json({ operations: [] })
    if (route.endsWith('/status')) return Response.json({
      runtime_id: 'runtime', mcp: { status: 'running' }, status: 'ready',
      storage: { status: 'ready', instance_id: 'library' }, capabilities: missing ? {} : { equipment: { available: devices }, equipment_setups: { available: trains } },
    })
    return transport(route, init)
  })
  const unmount = mountSidebar(panel, {
    settings: new EventTarget(), getLocale: () => locale, client, confirm, catalog: catalogSource(async () => []),
  })
  return {
    panel,
    destroy() {
      unmount()
      panel.remove()
    },
  }
}

it.each([true, false])('keeps six unknown counts without requests (capabilities missing: %s)', async missing => {
  const calls: string[] = []
  const { panel, destroy } = render(320, 600, 'zh', async route => {
    calls.push(route)
    return Response.json({})
  }, { devices: false, missing })
  try {
    await page.getByRole('tab', { name: '设备' }).click()
    const section = panel.querySelector('#tabpanel-devices')!
    await expect.poll(() => section.querySelectorAll('.quantity').length).toBe(6)
    expect(Array.from(section.querySelectorAll('.quantity'), el => el.textContent)).toEqual(Array(6).fill('—'))
    expect(section.querySelectorAll('.ap-toolbar :disabled').length).toBeGreaterThanOrEqual(4)
    expect(section.querySelector('.quick-add')).toBeNull()
    expect(section.querySelectorAll('.arrow-space[aria-hidden="true"]')).toHaveLength(6)
    expect(section.querySelectorAll('[aria-expanded][role="treeitem"]')).toHaveLength(0)
    expect(section.textContent).toContain(missing ? '当前功能尚未提供。' : '当前功能暂时不可用。')
    expect(section.textContent).not.toContain('设备库为空')
    expect(calls).toEqual([])
  } finally {
    destroy()
  }
})

it('restores the virtualized device row after viewing a detail far from the top', async () => {
  const items = Array.from({ length: 100 }, (_, i) => ({
    id: '00000000-0000-4000-8000-' + String(i).padStart(12, '0'), name: 'Camera ' + i,
    product_name: 'ASI', equipment_type: 'camera', row_version: 1, notes: null,
  }))
  const { panel, destroy } = render(360, 560, 'en', async route => {
    if (route.endsWith(items[99].id)) return Response.json({ ...items[99], usage_summary: [] })
    return Response.json({ items, total: items.length, next: null })
  })
  try {
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Camera', { exact: true }).click()
    const body = panel.querySelector<HTMLElement>('#tabpanel-devices')!
    await expect.poll(() => body.scrollHeight).toBeGreaterThan(3500)
    body.scrollTop = body.scrollHeight
    const row = page.getByRole('treeitem', { name: /Camera 99/ })
    await row.click()
    await page.getByRole('button', { name: 'Back' }).click()
    await expect.element(row).toHaveFocus()
    expect(body.scrollTop).toBeGreaterThan(3000)
  } finally {
    destroy()
  }
})

it('searches and filters a narrow device library, opens details and restores focus on return', async () => {
  const camera = {
    id: '00000000-0000-4000-8000-000000000001', equipment_type: 'camera',
    name: 'Deep sky camera', product_name: 'ASI2600MM Pro', notes: null, row_version: 1, pixel_size_um: 3.76,
  }
  const requests: string[] = []
  const { panel, destroy } = render(240, 540, 'zh', async route => {
    requests.push(route)
    if (route.endsWith(camera.id)) return Response.json({ ...camera, usage_summary: [] })
    const optics = { ...camera, id: camera.id.replace(/1$/, '2'), name: 'ASI optics', equipment_type: 'primary_optics' }
    return Response.json({ items: [camera, optics], next: null, total: 2 })
  })
  try {
    expect(requests.some(route => route.includes('/equipment'))).toBe(false)
    await page.getByRole('tab', { name: '设备' }).click()
    await page.getByPlaceholder('搜索设备…').fill('ASI')
    await expect.poll(() => requests.at(-1)).toContain('q=ASI')
    await expect.element(page.getByText('ASI optics')).toBeVisible()
    await page.getByRole('button', { name: '设备类型' }).click()
    await page.getByRole('menu').getByText('相机', { exact: true }).click()
    await userEvent.keyboard('{Escape}')
    await expect.poll(() => page.getByText('ASI optics').elements().length).toBe(0)
    const row = page.getByRole('treeitem', { name: /Deep sky camera/ })
    await row.click()
    await expect.element(page.getByText('3.76 μm')).toBeVisible()
    const body = panel.querySelector<HTMLElement>('#tabpanel-devices')!
    expect(body.scrollWidth).toBe(body.clientWidth)
    await page.getByRole('button', { name: '返回' }).click()
    await expect.element(row).toHaveFocus()
    await expect.element(page.getByPlaceholder('搜索设备…')).toHaveValue('ASI')
    expect(body.scrollWidth).toBe(body.clientWidth)
    await userEvent.keyboard('{Enter}')
    await expect.element(page.getByText('3.76 μm')).toBeVisible()
  } finally {
    destroy()
  }
})

it('preserves numeric precision, cancels tab changes and clears a persisted value', async () => {
  const camera = {
    id: '00000000-0000-4000-8000-000000000001', equipment_type: 'camera',
    name: 'Camera A', product_name: 'ASI', notes: null, row_version: 1, pixel_size_um: 3.76, usage_summary: [],
  }
  const writes: unknown[] = []
  const { panel, destroy } = render(260, 480, 'en', async (route, init) => {
    if (init.method === 'PATCH') {
      writes.push(JSON.parse(String(init.body)))
      return Response.json({ ...camera, pixel_size_um: null, row_version: 2 })
    }
    if (route.endsWith(camera.id)) return Response.json(camera)
    return Response.json({ items: [camera], next: null, total: 1 })
  })
  try {
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Camera', { exact: true }).click()
    const listPanel = panel.querySelector<HTMLElement>('#tabpanel-devices')!
    listPanel.style.maxHeight = '150px'
    const row = page.getByRole('treeitem', { name: /Camera A/ })
    await expect.element(row).toBeVisible()
    listPanel.scrollTop = 60
    expect(listPanel.scrollTop).toBeGreaterThan(0)
    await row.click()
    await expect.element(page.getByRole('button', { name: 'Edit', exact: true })).toBeVisible()
    expect(listPanel.scrollTop).toBe(0)
    listPanel.style.maxHeight = ''
    await page.getByRole('button', { name: 'Edit', exact: true }).click()
    const pixel = page.getByRole('spinbutton', { name: 'Pixel size', exact: true })
    const save = page.getByRole('button', { name: 'Save', exact: true })
    // Incomplete numbers must not erase a previously persisted value.
    await pixel.fill('-')
    await userEvent.keyboard('{Tab}')
    await expect.element(pixel).toHaveValue('3.76')
    await expect.element(save).toBeDisabled()
    await pixel.fill('.')
    await userEvent.keyboard('{Enter}')
    await expect.element(pixel).toHaveValue('3.76')
    expect(writes).toEqual([])
    await pixel.fill('-')
    await save.click()
    await expect.element(pixel).toHaveValue('3.76')
    expect(writes).toEqual([])
    await pixel.fill('3.76842')
    await page.getByRole('heading', { name: 'Sensor', exact: true }).click()
    await expect.element(pixel).toHaveValue('3.76842')
    await page.getByRole('tab', { name: 'Assets' }).click()
    await expect.element(pixel).toHaveValue('3.76842')
    const body = panel.querySelector<HTMLElement>('#tabpanel-devices')!
    expect(body.scrollWidth).toBe(body.clientWidth)
    await pixel.fill('3.76')
    await userEvent.keyboard('{Tab}')
    await expect.element(save).toBeDisabled()
    await pixel.fill('')
    await expect.element(save).toBeEnabled()
    await save.click()
    await expect.poll(() => writes.length).toBe(1)
    expect(writes[0]).toEqual({ pixel_size_um: null, expected_version: 1 })
  } finally {
    destroy()
  }
})

it('switches types only on confirmation and submits the current filter fields using Enter', async () => {
  let accept = false
  const writes: unknown[] = []
  const { destroy } = render(390, 500, 'zh', async (route, init) => {
    if (init.method === 'POST') {
      writes.push(JSON.parse(String(init.body)))
      return Response.json({ error: { code: 'DENIED' } }, { status: 403 })
    }
    return Response.json({ items: [], total: 0, next: null })
  }, { confirm: async () => accept })
  try {
    await page.getByRole('tab', { name: '设备' }).click()
    await page.getByRole('button', { name: '新增', exact: true }).click()
    await page.getByRole('menu').getByText('相机', { exact: true }).click()
    await page.getByRole('textbox', { name: /产品型号/ }).fill('Ha')
    const pixel = page.getByRole('spinbutton', { name: '像元尺寸', exact: true })
    await pixel.fill('3.76')
    await userEvent.keyboard('{Tab}')
    await pixel.fill('-')
    await page.getByRole('heading', { name: '传感器', exact: true }).click()
    await expect.element(pixel).toHaveValue('3.76')
    const type = page.getByRole('combobox', { name: '设备类型' })
    await type.click()
    await page.getByRole('option', { name: '滤镜', exact: true }).click()
    await expect.element(pixel).toHaveValue('3.76')
    accept = true
    await type.click()
    await page.getByRole('option', { name: '滤镜', exact: true }).click()
    const wavelength = page.getByRole('spinbutton', { name: '中心波长', exact: true })
    await wavelength.fill('656.28')
    await userEvent.keyboard('{Enter}')
    await expect.poll(() => writes.length).toBe(1)
    expect(writes[0]).toEqual({ equipment_type: 'filter', name: 'Ha', product_name: 'Ha', notes: null, center_wavelength_nm: 656.28 })
    await expect.element(wavelength).toHaveValue('656.28')
  } finally {
    destroy()
  }
})

it('lists groups read-only and opens the correct form from an empty device folder', async () => {
  const calls: string[] = []
  const { destroy } = render(380, 650, 'zh', async (route, init) => {
    calls.push(init.method ?? 'GET')
    if (route.includes('/optical-trains')) return Response.json({
      items: [{
        id: '00000000-0000-4000-8000-000000000007', row_version: 1, name: 'SHO', notes: null,
        camera_id: null, primary_optics_id: null, accessory_id: null, filter_ids: [], other_ids: [],
        summary: { camera: null, primary_optics: null, accessories: [], filters: [], others: [] },
      }], next: null, total: 1,
    })
    return Response.json({ items: [], next: null, total: 0 })
  }, { trains: true })
  try {
    await page.getByRole('tab', { name: '设备' }).click()
    await page.getByText('设备组合', { exact: true }).click()
    await page.getByText('SHO', { exact: true }).click()
    await expect.element(page.getByRole('heading', { name: 'SHO' })).toBeVisible()
    await expect.element(page.getByText('此组合暂无设备')).toBeVisible()
    await page.getByRole('button', { name: '返回' }).click()
    await expect.element(page.getByRole('button', { name: 'SHO' })).toHaveFocus()
    await page.getByText('滤镜', { exact: true }).hover()
    await page.getByRole('button', { name: '新增滤镜' }).click()
    await expect.element(page.getByRole('combobox', { name: '设备类型' })).toHaveTextContent('滤镜')
    await expect.element(page.getByRole('spinbutton', { name: '中心波长', exact: true })).toBeVisible()
    expect(calls.every(method => method === 'GET')).toBe(true)
  } finally {
    destroy()
  }
})

it('separates group expansion from detail navigation and opens the referenced device', async () => {
  const camera = {
    id: '00000000-0000-4000-8000-000000000001', name: 'Main', product_name: 'ASI2600MM',
    notes: null, row_version: 1, equipment_type: 'camera', usage_summary: [],
  }
  const group = {
    id: '00000000-0000-4000-8000-000000000007', row_version: 1, name: 'SHO', notes: 'Night rig',
    camera_id: camera.id, primary_optics_id: null, accessory_id: null, filter_ids: [], other_ids: [],
    summary: { camera: camera.name, primary_optics: null, accessories: [], filters: [], others: [] },
  }
  const calls: string[] = []
  const { panel, destroy } = render(320, 560, 'en', async (route, init) => {
    calls.push(init.method + ' ' + route)
    if (route.endsWith(camera.id)) return Response.json(camera)
    const items = route.includes('/optical-trains') ? [group] : [camera]
    return Response.json({ items, next: null, total: 1 })
  }, { trains: true })
  try {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Equipment groups', { exact: true }).click()
    const folder = page.getByRole('treeitem', { name: /SHO/ })
    await expect.element(folder).toHaveAttribute('aria-expanded', 'false')
    const arrow = folder.element().querySelector<HTMLElement>('i')!
    arrow.style.cssText = 'display:inline-block;width:16px;height:16px'
    await page.elementLocator(arrow).click()
    await expect.element(folder).toHaveAttribute('aria-expanded', 'true')
    const leaf = page.getByRole('treeitem', { name: /Main/ })
    await expect.element(leaf).toHaveAttribute('aria-level', '3')
    expect(calls).toHaveLength(2)
    await leaf.click()
    await expect.element(page.getByText('ASI2600MM')).toBeVisible()
    expect(calls.at(-1)).toBe('GET /astrophoto/v1/equipment/' + camera.id)
    await button('Back').click()
    await expect.element(leaf).toHaveFocus()
    await button('SHO').click()
    await expect.element(page.getByText('Night rig')).toBeVisible()
    await page.getByRole('button', { name: /Camera.*Main/ }).click()
    await expect.element(page.getByText('ASI2600MM')).toBeVisible()
    await button('Back').click()
    await expect.element(page.getByRole('button', { name: /Camera.*Main/ })).toHaveFocus()
    await button('Back').click()
    await expect.element(folder).toHaveAttribute('aria-expanded', 'true')
    expect(panel.querySelectorAll('.quantity')).toHaveLength(7)
    expect(calls).toHaveLength(4)
  } finally {
    destroy()
  }
})
