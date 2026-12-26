import { checkFormWidths } from '../../../tests/support/formLayout'
import { catalogSource } from '@/host/nodeCatalog'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import type { Transport } from '@/api/types'
import { createApiClient } from '@/api/client'
import { mountTestSidebar } from '../../../tests/support/mountTestSidebar'
import { camera as fixture, setup as group, pageOf } from '../../../tests/support/equipmentFixtures'
import '@/styles/index.css'

function render(
  width: number, height: number, locale: string, transport: Transport,
  { hasSetups = false, hasDevices = true, missing = false, canConfirm = async () => false } = {},
) {
  const panel = document.createElement('aside')
  panel.style.cssText = `width: ${width}px; height: ${height}px;`
  document.body.append(panel)
  const apiClient = createApiClient(async (route, init) => {
    if (route.endsWith('/status')) return Response.json({
      runtime_id: 'runtime', mcp: { status: 'running' }, status: 'ready',
      storage: { status: 'ready', instance_id: 'library' }, capabilities: missing ? {} : { equipment: { available: hasDevices }, equipment_setups: { available: hasSetups } },
    })
    if (route.includes('type=') && !route.includes('type=camera') && !route.includes('type=primary_optics'))
      return Response.json(pageOf())
    return transport(route, init)
  })
  const unmount = mountTestSidebar(panel, {
    hostSettingEvents: new EventTarget(), getLocale: () => locale, apiClient, confirm: canConfirm, catalog: catalogSource(async () => []),
  })
  return {
    panel,
    unmountSidebar() {
      unmount()
      panel.remove()
    },
  }
}

it.each([true, false])('keeps six unknown counts without requests (capabilities missing: %s)', async missing => {
  const calls: string[] = []
  const { panel, unmountSidebar } = render(320, 600, 'zh', async route => {
    calls.push(route)
    return Response.json({})
  }, { hasDevices: false, missing })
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
    unmountSidebar()
  }
})

it('restores the virtualized device row after viewing a detail far from the top', async () => {
  const items = Array.from({ length: 100 }, (_, i) => ({
    id: i + 1, name: 'Camera ' + i,
    status: 'active', product_name: 'ASI', equipment_type: 'camera', row_version: 1,
  }))
  const { panel, unmountSidebar } = render(360, 560, 'en', async route => {
    if (route.endsWith('/' + items[99].id)) return Response.json({ ...fixture, ...items[99] })
    return Response.json(route.includes('type=camera') ? pageOf(...items) : pageOf())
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
    unmountSidebar()
  }
})

it('searches and filters a narrow device library, opens details and restores focus on return', async () => {
  const camera = {
    ...fixture,
    name: 'Deep sky camera', product_name: 'ASI2600MM Pro', specifications: { cfa_pattern: 'RGGB' },
  }
  const requests: string[] = []
  const { panel, unmountSidebar } = render(240, 540, 'zh', async route => {
    requests.push(route)
    if (route.endsWith('/' + camera.id)) return Response.json({ ...camera, usage_summary: [] })
    const optics = { ...camera, id: 2, name: 'ASI optics', equipment_type: 'primary_optics' }
    return Response.json(pageOf(route.includes('type=camera') ? camera : optics))
  })
  const { innerWidth, innerHeight } = window
  await page.viewport(960, 720)
  try {
    expect(requests.some(route => route.includes('/equipment'))).toBe(false)
    await page.getByRole('tab', { name: '设备' }).click()
    await page.getByPlaceholder('搜索设备…').fill('ASI')
    await expect.poll(() => requests.at(-1)).toContain('q=ASI')
    await expect.element(page.getByText('ASI optics')).toBeVisible()
    await page.getByRole('button', { name: '筛选设备' }).click()
    const trigger = page.getByRole('button', { name: '筛选设备' }).element()
    const option = page.getByRole('menuitem', { name: '设备类型' })
    await expect.element(option).toBeVisible()
    expect(trigger.getBoundingClientRect().width).toBe(32)
    await option.click()
    await page.getByRole('menuitemcheckbox', { name: '相机' }).click()
    await userEvent.keyboard('{Escape}')
    await userEvent.keyboard('{Escape}')
    await expect.poll(() => page.getByText('ASI optics').elements().length).toBe(0)
    const row = page.getByRole('treeitem', { name: /Deep sky camera/ })
    await row.click()
    await expect.element(page.getByText('RGGB')).toBeVisible()
    const body = panel.querySelector<HTMLElement>('#tabpanel-devices')!
    expect(body.scrollWidth).toBe(body.clientWidth)
    await page.getByRole('button', { name: '返回' }).click()
    await expect.element(row).toHaveFocus()
    await expect.element(page.getByPlaceholder('搜索设备…')).toHaveValue('ASI')
    expect(body.scrollWidth).toBe(body.clientWidth)
    await userEvent.keyboard('{Enter}')
    await expect.element(page.getByText('RGGB')).toBeVisible()
  } finally {
    unmountSidebar()
    await page.viewport(innerWidth, innerHeight)
  }
})

it('confirms clearing the native array and protects a draft when changing tabs', async () => {
  let accept = false
  const writes: unknown[] = []
  const { unmountSidebar } = render(390, 590, 'zh', async (_, init) => {
    if (init.method === 'POST') {
      writes.push(JSON.parse(String(init.body)))
      return Response.json({ error: { code: 'DENIED' } }, { status: 403 })
    }
    return Response.json(pageOf())
  }, { canConfirm: async () => accept })
  try {
    await page.getByRole('tab', { name: '设备' }).click()
    await page.getByRole('button', { name: '新增', exact: true }).click()
    await page.getByRole('menu').getByText('新增相机', { exact: true }).click()
    await page.getByRole('textbox', { name: /产品型号/ }).fill('Ha')
    const pattern = page.getByRole('combobox', { name: '原生阵列' })
    await pattern.click()
    await page.getByRole('option', { name: 'RGGB', exact: true }).click()
    await page.getByRole('tab', { name: '素材' }).click()
    await expect.element(pattern).toHaveTextContent('RGGB')
    const type = page.getByRole('combobox', { name: '设备类型' })
    await type.click()
    await page.getByRole('option', { name: '滤镜', exact: true }).click()
    await expect.element(pattern).toHaveTextContent('RGGB')
    accept = true
    await type.click()
    await page.getByRole('option', { name: '滤镜', exact: true }).click()
    await page.getByRole('textbox', { name: /产品型号/ }).click()
    await userEvent.keyboard('{Enter}')
    await expect.poll(() => writes.length).toBe(1)
    expect(writes[0]).toEqual({ equipment_type: 'filter', name: 'Ha', product_name: 'Ha', notes: null })
  } finally {
    unmountSidebar()
  }
})

it('opens the correct simplified form from an empty folder', async () => {
  const { panel, unmountSidebar } = render(380, 650, 'zh', async () => Response.json(pageOf()))
  try {
    await page.getByRole('tab', { name: '设备' }).click()
    await page.getByText('滤镜', { exact: true }).hover()
    await page.getByRole('button', { name: '新增滤镜' }).click()
    await expect.element(page.getByRole('combobox', { name: '设备类型' })).toHaveTextContent('滤镜')
    checkFormWidths(panel)
    expect(page.getByRole('spinbutton').elements()).toHaveLength(0)
  } finally {
    unmountSidebar()
  }
})

it('separates group expansion from detail navigation and opens the referenced device', async () => {
  const { innerWidth, innerHeight } = window
  await page.viewport(960, 720)
  const camera = { ...fixture, product_name: 'ASI2600MM' }
  const calls: string[] = []
  const { panel, unmountSidebar } = render(320, 560, 'en', async (route, init) => {
    calls.push(init.method + ' ' + route)
    if (route.endsWith('/' + camera.id)) return Response.json(camera)
    if (route.endsWith('/' + group.id)) return Response.json(group)
    return Response.json(route.includes('/equipment-setups') ? pageOf(group) : pageOf())
  }, { hasSetups: true })
  try {
    const getButton = (name: string) => page.getByRole('button', { name, exact: true })
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Equipment groups', { exact: true }).click()
    const folder = page.getByRole('treeitem', { name: /SHO/ })
    await expect.element(folder).toHaveAttribute('aria-expanded', 'false')
    const beforeHover = calls.length
    await folder.hover()
    const tip = page.getByRole('tooltip')
    await expect.element(tip.getByText('Main', { exact: true })).toBeVisible()
    expect(calls).toHaveLength(beforeHover)
    await userEvent.keyboard('{Escape}')
    await expect.poll(() => tip.elements().length).toBe(0)
    const arrow = folder.element().querySelector<HTMLElement>('i')!
    arrow.style.cssText = 'display:inline-block;width:16px;height:16px'
    await page.elementLocator(arrow).click()
    await expect.element(folder).toHaveAttribute('aria-expanded', 'true')
    const leaf = page.getByRole('treeitem', { name: /Main/ })
    await expect.element(leaf).toHaveAttribute('aria-level', '3')
    const beforeFocus = calls.length
    ;(leaf.element() as HTMLElement).focus()
    await expect.element(tip.getByText('ASI', { exact: true })).toBeVisible()
    expect(calls).toHaveLength(beforeFocus)
    expect(calls.filter(route => route.endsWith('/' + group.id))).toHaveLength(1)
    await leaf.click()
    await expect.element(page.getByText('ASI2600MM')).toBeVisible()
    expect(calls.at(-1)).toBe('GET /astrophoto/v1/equipment/' + camera.id)
    await getButton('Back').click()
    await expect.element(leaf).toHaveFocus()
    await getButton('SHO').click()
    await expect.element(page.getByText('Night rig')).toBeVisible()
    await page.getByRole('button', { name: /Camera.*Main/ }).click()
    await expect.element(page.getByText('ASI2600MM')).toBeVisible()
    await getButton('Back').click()
    await expect.element(page.getByRole('button', { name: /Camera.*Main/ })).toHaveFocus()
    await getButton('Back').click()
    await expect.element(folder).toHaveAttribute('aria-expanded', 'true')
    expect(panel.querySelectorAll('.quantity')).toHaveLength(7)
    expect(calls.filter(route => route.endsWith('/' + group.id))).toHaveLength(1)
  } finally {
    unmountSidebar()
    await page.viewport(innerWidth, innerHeight)
  }
})

it('loads one page at a time and resets the cursor on status changes', async () => {
  const requests: string[] = []
  const { unmountSidebar } = render(380, 620, 'en', async route => {
    if (!route.includes('type=camera')) return Response.json(pageOf())
    requests.push(route)
    if (route.includes('status=inactive')) return Response.json(pageOf())
    if (route.includes('after=')) return Response.json({
      ...pageOf({ ...fixture, id: 2, name: 'Backup' }), total: 2,
    })
    return Response.json({ ...pageOf(fixture), next_cursor: 'second', total: 2 })
  })
  const { innerWidth, innerHeight } = window
  await page.viewport(960, 720)
  try {
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Camera', { exact: true }).click()
    await expect.element(page.getByText('Main', { exact: true })).toBeVisible()
    expect(requests).toHaveLength(1)
    await page.getByText('Load more').click()
    await expect.element(page.getByText('Backup')).toBeVisible()
    expect(requests[1]).toContain('after=second')
    await page.getByRole('button', { name: 'Filter equipment' }).click()
    await page.getByRole('menuitem', { name: 'Status' }).click()
    await page.getByRole('menuitemradio', { name: 'Inactive' }).click()
    await userEvent.keyboard('{Escape}')
    await userEvent.keyboard('{Escape}')
    await expect.element(page.getByText('No matching equipment', { exact: false })).toBeVisible()
    await expect.element(page.getByRole('button', { name: 'Remove filter: Inactive' })).toBeVisible()
    expect(requests[2]).toContain('status=inactive')
    expect(requests[2]).not.toContain('after=')
    await page.getByRole('button', { name: 'Remove filter: Inactive' }).click()
    await expect.poll(() => requests.at(-1)).toContain('status=active')
    expect(requests.at(-1)).toContain('direction=desc')
    await page.getByRole('button', { name: 'Sort' }).click()
    await page.getByRole('menuitemradio', { name: 'Name' }).click()
    await expect.poll(() => requests.at(-1)).toContain('sort=name')
    expect(requests.at(-1)).toContain('direction=asc')
    expect(requests.at(-1)).not.toContain('after=')
  } finally {
    unmountSidebar()
    await page.viewport(innerWidth, innerHeight)
  }
})

it('creates a group in a narrow panel and opens a member picker without overflow', async () => {
  const writes: unknown[] = []
  const { panel, unmountSidebar } = render(300, 640, 'en', async (route, init) => {
    if (init.method === 'POST') {
      writes.push(JSON.parse(String(init.body)))
      return Response.json(group, { status: 201 })
    }
    if (route.endsWith('/' + group.id)) return Response.json(group)
    return Response.json(route.includes('type=camera') ? pageOf(fixture) : pageOf())
  }, { hasSetups: true })
  try {
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByRole('button', { name: 'Add', exact: true }).click()
    await page.getByRole('menu').getByText('New equipment group').click()
    await page.getByRole('textbox', { name: /Group name/ }).fill('SHO')
    await page.getByRole('button', { name: 'Choose Camera', exact: true }).click()
    const body = panel.querySelector<HTMLElement>('#tabpanel-devices')!
    await expect.element(page.getByRole('button', { name: /Main.*ASI/ })).toBeVisible()
    checkFormWidths(panel)
    expect(body.scrollWidth).toBe(body.clientWidth)
    await page.getByRole('button', { name: /Main.*ASI/ }).click()
    await page.getByRole('button', { name: 'Save', exact: true }).click()
    await expect.element(page.getByRole('heading', { name: 'SHO' })).toBeVisible()
    expect(writes).toEqual([{ name: 'SHO', notes: null, camera_id: fixture.id,
      primary_optics_id: null, optical_accessory_ids: [], filter_ids: [], other_ids: [] }])
  } finally {
    unmountSidebar()
  }
})

it('shows blocked and optional members separately and confirms deletion only for the group', async () => {
  const calls: string[] = []
  const filter = { ...fixture, name: 'SII', equipment_type: 'filter', id: 2, status: 'inactive' }
  const record = { ...group, summary: { ...group.summary, filters: ['SII'] },
    availability: { available: false, blockers: [{ code: 'camera_inactive', equipment_id: fixture.id }],
      warnings: [{ code: 'filter_inactive', equipment_id: filter.id }] },
    components: [{ role: 'camera', position: 0, equipment: { ...fixture, status: 'inactive' } },
      { role: 'filter', position: 0, equipment: filter }] }
  const { unmountSidebar } = render(340, 640, 'en', async (route, init) => {
    if (route.endsWith('/deletion-impact')) {
      calls.push('impact')
      return Response.json({ id: group.id, row_version: 1, allowed: true, confirmation: 'once', blockers: [], counts: {} })
    }
    if (init.method === 'DELETE') {
      calls.push(route)
      return new Response(null, { status: 204 })
    }
    if (route.endsWith('/' + group.id)) return Response.json(record)
    return Response.json(route.includes('equipment-setups') && !calls.length ? pageOf(record) : pageOf())
  }, { hasSetups: true, canConfirm: async () => { calls.push('confirm'); return true } })
  try {
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Equipment groups', { exact: true }).click()
    await page.getByRole('button', { name: 'SHO' }).click()
    await expect.element(page.getByText(/Unavailable for new captures.*Main/)).toBeVisible()
    await expect.element(page.getByText(/Inactive filter.*SII/)).toBeVisible()
    await page.getByRole('button', { name: 'More actions' }).click()
    await page.getByRole('menu').getByText('Delete permanently').click()
    await expect.element(page.getByPlaceholder('Search equipment…')).toBeVisible()
    expect(calls).toEqual(['impact', 'confirm', '/astrophoto/v1/equipment-setups/' + group.id])
  } finally {
    unmountSidebar()
  }
})

it('highlights the entire member on hover and keyboard focus without shifting controls', async () => {
  const accessory = { ...fixture, id: 3, equipment_type: 'optical_accessory', name: 'Reducer' }
  const record = { ...group, summary: { ...group.summary, accessories: ['Reducer'] },
    components: [...group.components, { role: 'optical_accessory', position: 0, equipment: accessory }] }
  const { panel, unmountSidebar } = render(320, 750, 'en', async route => {
    if (route.endsWith('/' + group.id)) return Response.json(record)
    return Response.json(route.includes('equipment-setups') ? pageOf(record) : pageOf())
  }, { hasSetups: true })
  try {
    panel.style.setProperty('--accent', 'rgb(48, 49, 50)')
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Equipment groups', { exact: true }).click()
    await page.getByRole('button', { name: 'SHO' }).click()
    await page.getByRole('button', { name: 'Edit', exact: true }).click()
    const remove = page.getByRole('button', { name: 'Remove Reducer' })
    const row = remove.element().closest<HTMLElement>('.member')!
    const camera = page.getByRole('button', { name: 'Remove Main' })
    const cameraRow = camera.element().closest<HTMLElement>('.member')!
    const readControlPositions = () => [row, row.querySelector('span')!, remove.element()].map(el => el.getBoundingClientRect().toJSON())
    const initial = readControlPositions()
    await remove.hover()
    await expect.poll(() => getComputedStyle(row).backgroundColor).toBe('rgb(48, 49, 50)')
    expect(getComputedStyle(cameraRow).backgroundColor).toBe('rgba(0, 0, 0, 0)')
    expect(readControlPositions()).toEqual(initial)
    await page.getByRole('heading', { name: 'Edit equipment group' }).hover()
    panel.querySelector<HTMLElement>('#pick-camera')!.focus()
    await userEvent.keyboard('{Tab}')
    await expect.element(camera).toHaveFocus()
    expect(getComputedStyle(cameraRow).backgroundColor).toBe('rgb(48, 49, 50)')
    expect(getComputedStyle(row).backgroundColor).toBe('rgba(0, 0, 0, 0)')
    await userEvent.keyboard('{Enter}')
    await expect.element(page.getByRole('button', { name: 'Choose Camera' })).toHaveFocus()
    await expect.element(page.getByRole('button', { name: 'Save', exact: true })).toBeDisabled()
  } finally {
    unmountSidebar()
  }
})
