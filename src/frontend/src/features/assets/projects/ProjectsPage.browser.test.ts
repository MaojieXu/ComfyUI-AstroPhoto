import { checkFormWidths } from '../../../../tests/support/formLayout'
import { notifyKey } from '@/host/notifications'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { afterEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { readyStatus } from '../../../../tests/support/runtimeFixtures'
import AssetImportPage from '../components/AssetImportPage.vue'
import ProjectsPage from './ProjectsPage.vue'
import '@/styles/index.css'

const stamp = '2026-12-18T00:00:00.000000Z'
const common = { notes: null, created_at_utc: stamp, updated_at_utc: stamp }
const summary = { ...common, id: 3, name: 'M 31', row_version: 4, asset_count: 2 }
const asset = {
  ...common, id: 43, name: 'Hydrogen', media_type: 'image', role: 'master', is_calibrated: null,
  frame_type: 'dark', origin: 'imported', row_version: 2, file_count: 1, excluded_count: 0, target: null,
  captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null, exposure_s: null,
  total_exposure_s: null, unexcluded_exposure_s: null, match: null,
}
const folders = [
  { id: 10, parent_id: null, name: 'Root', asset_count: 1 },
  { id: 11, parent_id: 10, name: 'Data', asset_count: 1 },
  { id: 12, parent_id: 11, name: 'Nested', asset_count: 2 },
]
function rows(items: unknown[]) { return Response.json({ items, total: items.length, next_cursor: null }) }
const button = (name: string) => page.getByRole('button', { name, exact: true })
let dispose: () => void
afterEach(() => dispose?.())

async function setup(conflict = false, create = false, second = false) {
  const notify = vi.fn()
  const changes: { path: string; method?: string; body: unknown }[] = []
  const reads: string[] = []
  const project = { ...summary, root_folder_id: 10, folders: [...folders] }
  let present = !create
  let failDetail = false
  const owner = useRuntimeStatus(async (route, init) => {
    const path = route.slice('/astrophoto/v1'.length)
    if (init.method === 'GET') {
      reads.push(path)
      if (path === '/status') return Response.json({ ...readyStatus(), capabilities: {
        tasks: { available: true }, asset_import: { available: true }, projects: { available: true }, assets: { available: true },
      } })
      const other = { ...summary, id: 7, name: 'M 42', root_folder_id: 20, folders: [
        { ...folders[0], id: 20 }, { ...folders[1], id: 21, parent_id: 20, name: 'Orion' },
      ] }
      if (path.startsWith('/projects?')) return rows(present ? (second ? [project, other] : [project]) : [])
      if (path === '/projects/7') return Response.json(other)
      if (path === '/projects/3' && failDetail) {
        failDetail = false
        return new Response(null, { status: 503 })
      }
      if (path === '/projects/3') return Response.json(project)
      if (path.startsWith('/assets?')) return rows([asset])
      if (path === '/assets/43') return Response.json({
        ...asset, notes: null, camera_id: null, primary_optics_id: null, equipment_setup_id: null,
        capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 8,
      })
      if (path.startsWith('/assets/43/files?')) return Response.json({
        asset_id: 43, row_version: 2, total: 0, excluded_count: 0, items: [], next_cursor: null,
      })
      return new Response(null, { status: 404 })
    }
    changes.push({ path, method: init.method, body: JSON.parse(String(init.body)) })
    project.row_version++
    if (conflict) return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
    if (path === '/projects') {
      present = true
      project.row_version = 1
      return Response.json(project)
    }
    if (path === '/projects/3' && init.method === 'DELETE') {
      present = false
      return Response.json({ id: 3, removed_count: 4 })
    }
    if (path === '/projects/3/folders' || path === '/projects/3/folders/13') {
      project.folders = [...folders, { id: 13, parent_id: 11, asset_count: 0, name: init.method === 'POST' ? 'Ha' : 'OIII' }]
      return Response.json({ folder_id: 13, row_version: project.row_version })
    }
    if (path === '/projects/3/folders/11/assets/43')
      return Response.json({ folder_id: 11, row_version: project.row_version, removed_count: 1 })
    if (path === '/projects/3/folders/11/assets')
      return Response.json({ row_version: project.row_version, added_count: 62, skipped_count: 1 })
    if (path === '/projects/3/folders/11') project.folders = folders.slice(0, 1)
    if (path === '/projects/3' && init.method === 'PATCH') {
      project.name = 'Andromeda'
      return Response.json(project)
    }
    return Response.json({ folder_id: 11, row_version: project.row_version, removed_count: 3, removed_folder_count: 2 })
  }, [
    'GET /projects', 'GET /projects/:id', 'GET /assets', 'GET /assets/:id', 'GET /assets/:id/files', 'POST /projects',
    'DELETE /projects/:id', 'POST /projects/:id/folders', 'PATCH /projects/:id/folders/:id',
    'PATCH /projects/:id', 'DELETE /projects/:id/folders/:id', 'POST /projects/:id/folders/:id/assets',
    'DELETE /projects/:id/folders/:id/assets/:id',
  ])
  await owner.refresh()
  const sync = useRuntimeSync(undefined, owner)
  const host = document.createElement('section')
  host.style.cssText = 'height: 600px; width: 380px; padding-inline: 1rem;'
  document.body.append(host)
  const wrapper = mountWithTooltips(ProjectsPage, {
    attachTo: host, props: { owner, sync }, global: { provide: { [notifyKey]: notify }, plugins: [createFrontendI18n('en')] },
  })
  dispose = () => { wrapper.unmount(); sync.dispose(); host.remove() }
  if (!create) await page.getByText('M 31', { exact: true }).click()
  return { wrapper, host, changes, reads, notify, failRefresh() {
    failDetail = true
    sync.invalidateScope('library')
  }, project }
}

it('expands the project directly in the searchable list without an extra root', async () => {
  const { reads } = await setup()
  await expect.element(button('Add to Data')).toBeVisible()
  await expect.element(button('New project')).toBeVisible()
  await expect.element(page.getByText('Hydrogen', { exact: true })).toBeVisible()
  expect(page.getByText('Project root', { exact: true }).elements()).toHaveLength(0)
  expect(reads.filter(path => path === '/projects/3')).toHaveLength(1)
  await page.getByText('M 31', { exact: true }).click()
  await expect.poll(() => button('Add to Data').elements().length).toBe(0)
})

it('loads only expanded projects and collapses them independently', async () => {
  const { reads } = await setup(false, false, true)
  await expect.element(button('Add to Data')).toBeVisible()
  expect(reads).not.toContain('/projects/7')
  await page.getByText('M 42', { exact: true }).click()
  await expect.element(button('Add to Orion')).toBeVisible()
  await expect.element(button('Add to Data')).toBeVisible()
  await page.getByText('M 31', { exact: true }).click()
  await expect.poll(() => button('Add to Data').elements().length).toBe(0)
  await expect.element(button('Add to Orion')).toBeVisible()
  expect(reads.filter(path => path === '/projects/7')).toHaveLength(1)
})

async function menu(label: string) {
  await button(label === 'Delete folder' ? 'More actions · Data' : 'Add to Data').click()
  await page.getByText(label, { exact: true }).click()
}

it('protects the root, previews the complete subtree and commits only after confirmation', async () => {
  const { changes } = await setup()
  await button('Add to M 31').click()
  await expect.element(page.getByText('New folder', { exact: true })).toBeVisible()
  expect(page.getByText('Delete folder', { exact: true }).elements()).toHaveLength(0)
  await page.getByText('New folder', { exact: true }).click()
  await button('Cancel').click()
  await menu('Delete folder')
  await expect.element(page.getByText(/2 folders and 3 references/)).toBeVisible()
  await button('Cancel').click()
  expect(changes).toEqual([])
  await button('More actions · Data').click()
  await page.getByText('Delete folder', { exact: true }).click()
  await button('Delete folder').click()
  await expect.element(button('New project')).toBeVisible()
  expect(page.getByText(/References removed/).elements()).toHaveLength(0)
  expect(changes).toEqual([{ method: 'DELETE', path: '/projects/3/folders/11', body: { expected_version: 4, confirmed: true } }])
  await expect.poll(() => button('Add to Data').elements().length).toBe(0)
})

it('uses the selected folder for additions and keeps a conflicted write from being replayed', async () => {
  const { changes, reads } = await setup(true)
  await menu('Add existing assets')
  await button('Help for Add existing assets').click()
  await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('Projects reference whole assets in the library. Adding a reference does not copy files.')
  expect(changes).toHaveLength(0)
  await page.getByRole('checkbox').click()
  await button('Select assets').click()
  await button('Add existing assets').click()
  await expect.element(page.getByText(/project changed/)).toBeVisible()
  await expect.element(button('Add existing assets')).toBeDisabled()
  expect(changes).toEqual([{ method: 'POST', path: '/projects/3/folders/11/assets', body: { expected_version: 4, asset_ids: [43] } }])
  await expect.poll(() => reads.filter(path => path === '/projects/3').length).toBe(2)
})

it('refreshes project metadata and removes only the chosen occurrence of a repeated asset', async () => {
  const { changes, reads, host } = await setup()
  await button('More actions · M 31').click()
  await page.getByText('Project details · M 31', { exact: true }).click()
  await button('Edit').click()
  await page.getByLabelText(/Project name/).fill('Andromeda')
  checkFormWidths(host)
  await button('Save').click()
  await expect.element(page.getByRole('heading', { name: 'Andromeda' })).toBeVisible()
  await button('Back').click()
  await page.getByText('Data', { exact: true }).click()
  await expect.poll(() => button('More actions · Hydrogen').elements().length).toBe(2)
  await button('More actions · Hydrogen').first().click()
  await page.getByText('Remove reference', { exact: true }).click()
  await expect.element(page.getByText(/Remove Hydrogen from Data/)).toBeVisible()
  await button('Remove reference').click()
  await expect.element(button('New project')).toBeVisible()
  expect(page.getByText(/References removed/).elements()).toHaveLength(0)
  expect(changes).toEqual([
    { method: 'PATCH', path: '/projects/3', body: { name: 'Andromeda', notes: null, expected_version: 4 } },
    { method: 'DELETE', path: '/projects/3/folders/11/assets/43', body: { expected_version: 5 } },
  ])
  expect(reads.some(path => path.includes('project_folder_id=11'))).toBe(true)
})

it('creates a project, nests and renames a folder, then confirms project deletion with the current version', async () => {
  const { changes } = await setup(false, true)
  await button('New project').click()
  await page.getByLabelText(/Project name/).fill('M 31')
  await button('Save').click()
  await menu('New folder')
  await page.getByRole('textbox', { name: /Folder name/ }).fill('Ha')
  await button('Save').click()
  await page.getByText('Data', { exact: true }).click()
  await button('More actions · Ha').click()
  await page.getByText('Rename folder', { exact: true }).click()
  await page.getByRole('textbox', { name: /Folder name/ }).fill('OIII')
  await button('Save').click()
  await expect.element(button('Add to OIII')).toBeVisible()
  await button('More actions · M 31').click()
  await page.getByText('Project details · M 31', { exact: true }).click()
  await button('More actions').click()
  await page.getByText('Delete project', { exact: true }).click()
  await expect.element(page.getByText(/3 folders and 4 references/)).toBeVisible()
  await button('Delete project').click()
  await expect.element(page.getByText('No projects yet')).toBeVisible()
  expect(changes).toEqual([
    { method: 'POST', path: '/projects', body: { name: 'M 31', notes: null } },
    { method: 'POST', path: '/projects/3/folders', body: { name: 'Ha', parent_id: 11, expected_version: 1 } },
    { method: 'PATCH', path: '/projects/3/folders/13', body: { name: 'OIII', expected_version: 2 } },
    { method: 'DELETE', path: '/projects/3', body: { confirmed: true, expected_version: 3 } },
  ])
})

it('restores focus to the exact project position after viewing a shared asset', async () => {
  const { reads } = await setup()
  await page.getByText('Data', { exact: true }).click()
  const positions = page.getByRole('tree').getByText('Hydrogen', { exact: true })
  await expect.poll(() => positions.elements().length).toBe(2)
  await positions.first().click()
  await expect.element(page.getByRole('heading', { name: 'Hydrogen' })).toBeVisible()
  await button('Back').click()
  await expect.poll(() => positions.elements().length).toBe(2)
  await expect.poll(() => positions.elements()[0]?.closest('[role="treeitem"]') === document.activeElement).toBe(true)
  expect(reads.filter(path => path.startsWith('/assets?')).length).toBe(2)
})

it.each([4, 5])('keeps edits pinned to the original version when the refresh retry reads version %i', async version => {
  const { failRefresh, project, changes } = await setup()
  await button('More actions · M 31').click()
  await page.getByText('Project details · M 31', { exact: true }).click()
  await button('Edit').click()
  const name = page.getByLabelText(/Project name/)
  await name.fill('Andromeda')
  failRefresh()
  await expect.element(page.getByText(/Could not load project data/)).toBeVisible()
  await expect.element(button('Save')).toBeDisabled()
  project.row_version = version
  await button('Retry').click()
  await expect.element(name).toHaveValue('Andromeda')
  if (version === 5) {
    await expect.element(page.getByText(/project changed/)).toBeVisible()
    await expect.element(button('Save')).toBeDisabled()
    expect(changes).toEqual([])
  } else {
    await button('Save').click()
    await expect.element(page.getByRole('heading', { name: 'Andromeda' })).toBeVisible()
    expect(changes).toEqual([{ method: 'PATCH', path: '/projects/3', body: { name: 'Andromeda', notes: null, expected_version: 4 } }])
  }
})


it('sorts on the server and opens a collapsed project only on demand', async () => {
  const { reads } = await setup(false, false, true)
  await button('Sort').click()
  await page.getByText('Asset count', { exact: true }).click()
  await expect.poll(() => reads.some(path => path.includes('sort=asset_count'))).toBe(true)
  expect(reads).not.toContain('/projects/7')
  await button('Add to M 42').click()
  await expect.element(page.getByText('New folder', { exact: true })).toBeVisible()
  expect(reads.filter(path => path === '/projects/7')).toHaveLength(1)
})


it('filters projects by membership and clears the selected tag', async () => {
  const { reads } = await setup()
  await page.viewport(1000, 720)
  await button('Filter projects').click()
  await page.getByText('Assets', { exact: true }).click()
  await page.getByText('Empty projects', { exact: true }).click()
  await expect.poll(() => reads.some(path => path.includes('has_assets=false'))).toBe(true)
  await button('Remove filter: Empty projects').click()
  await expect.poll(() => reads.filter(path => path.startsWith('/projects?')).at(-1)).not.toContain('has_assets')
})

it('passes the selected project folder and its display path to the shared importer', async () => {
  const { wrapper } = await setup()
  await menu('Import new assets')
  await expect.poll(() => wrapper.findComponent(AssetImportPage).exists()).toBe(true)
  expect(wrapper.getComponent(AssetImportPage).props('destination')).toEqual({ project_id: 3, folder_id: 11, path: 'M 31 / Data' })
})

it('previews collapsed projects without detail reads and hides the preview during actions', async () => {
  const { reads, host } = await setup(false, false, true)
  for (const width of [240, 320, 480, 960]) {
    host.style.width = width + 'px'
    await expect.poll(() => host.scrollWidth <= host.clientWidth).toBe(true)
  }
  host.style.width = '360px'
  await page.getByText('M 42', { exact: true }).hover()
  const tooltip = page.getByRole('tooltip')
  await expect.element(tooltip.getByText('Asset count', { exact: true })).toBeVisible()
  await expect.element(tooltip.getByText('M 42', { exact: true })).toBeVisible()
  expect(reads).not.toContain('/projects/7')
  await button('More actions · M 42').click()
  await expect.poll(() => tooltip.elements().length).toBe(0)
})

it('previews direct folder counts and sends a local calendar range as UTC bounds', async () => {
  const { reads } = await setup()
  await page.getByText('Data', { exact: true }).hover()
  await expect.element(page.getByRole('tooltip').getByText('Direct assets')).toBeVisible()
  await button('Filter projects').click()
  await page.getByText('Created', { exact: true }).click()
  await page.getByText('Today', { exact: true }).click()
  await expect.poll(() => reads.some(path => path.includes('created_from=') && path.includes('created_before='))).toBe(true)
})
