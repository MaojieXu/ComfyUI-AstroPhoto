import { createApp, h, nextTick } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createApiClient } from '@/api/client'
import { loadSoftware, software, type SoftwarePickerOwner } from '@/api/software'
import type { Transport } from '@/api/types'
import { createFrontendI18n } from '@/i18n'
import { TooltipProvider } from '@/shared/ui'
import '@/styles/index.css'
import SoftwarePage from './SoftwarePage.vue'

const createLabel = (en: string, zh = en) => ({ en, zh })
const initialPath = 'C:\\Program Files\\Siril\\bin\\siril-cli.exe'
const downloadUrl = 'https://siril.org/download/'
const runtime = { scope: 'runtime' as const, runtimeId: 'runtime-1' }
const storage = { scope: 'storage' as const, runtimeId: 'runtime-1', instanceId: 'storage-1' }

function external(overrides: Record<string, unknown> = {}) {
  return {
    status: 'ready', version: '1.4.2', path: initialPath, source: 'manual',
    download_url: downloadUrl, ...overrides,
  }
}

function catalog(revision = 0, sirilExternal = external()) {
  return {
    revision,
    items: [
      {
        id: 'builtin', enabled: true, available: true, name: createLabel('Built-in Tools'), description: createLabel('Native processing'),
        external: null, node_ids: ['BuiltinTool'], groups: [
          { name: createLabel('Tools'), count: 1, titles: [createLabel('Built-in Tool')] },
        ],
      },
      {
        id: 'siril', enabled: true, available: sirilExternal.status === 'ready',
        name: createLabel('Siril'), description: createLabel('Astronomy processing'),
        external: sirilExternal, node_ids: ['SirilAutoStretch', 'SirilAutoStretchBatch'], groups: [
          { name: createLabel('Stretch'), count: 1, titles: [createLabel('Auto Stretch'), createLabel('Batch Auto Stretch')] },
        ],
      },
    ],
  }
}

type Request = {
  route: string
  method: string
  body?: { path?: string | null; expected_revision?: number; [field: string]: unknown }
  headers: Headers
}

function makeOwner(handler: (request: Request) => Response | Promise<Response>) {
  const requests: Request[] = []
  const sendSoftwareRequest: Transport = async (route, init) => {
    const softwareRequest: Request = {
      route,
      method: init.method ?? 'GET',
      body: typeof init.body === 'string' ? JSON.parse(init.body) as Request['body'] : undefined,
      headers: new Headers(init.headers),
    }
    requests.push(softwareRequest)
    return handler(softwareRequest)
  }
  return {
    requests,
    owner: {
      softwareClient: createApiClient(sendSoftwareRequest, { check: () => undefined, rejected: () => undefined }),
      getRuntimeTarget: () => runtime,
      getStorageTarget: () => storage,
    },
  }
}

let dispose: (() => void) | undefined
afterEach(() => {
  dispose?.()
  dispose = undefined
  software.value = undefined
})

function render(owner: SoftwarePickerOwner) {
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = 'display:flex;flex-direction:column;width:420px;height:560px'
  document.body.append(root)
  const app = createApp(() => h(TooltipProvider, () => h(SoftwarePage, { owner })))
  app.use(createFrontendI18n('en'))
  app.mount(root)
  dispose = () => {
    app.unmount()
    root.remove()
  }
  return root
}

function pathInput(root: HTMLElement) {
  return root.querySelector<HTMLInputElement>('#software-program-path')!
}

function saveButton(root: HTMLElement) {
  return root.querySelector<HTMLButtonElement>('footer button[data-variant="primary"]')!
}

it('edits declared controls and keeps unrelated revisions when saving the runtime draft', async () => {
  let revision = 0
  let currentPath = initialPath
  const runtimeOptions = { hidden: true, idle: 60, timeout: 90 }
  const { owner, requests } = makeOwner(({ method, body }) => {
    if (method === 'PUT') {
      if (body?.expected_revision !== revision)
        return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      Object.assign(runtimeOptions, body.settings)
      revision++
    }
    const softwareCatalog = catalog(revision, external({ path: currentPath }))
    const commonFields = { min: null, max: null, choices: [], unit: 'seconds', advanced: false, description: createLabel('Hint') }
    Object.assign(softwareCatalog.items[1], {
      name: createLabel('Fixture'), settings: [
        { ...commonFields, id: 'hidden', title: createLabel('Background'), control: 'toggle',
          unit: null, default: true, value: runtimeOptions.hidden },
        { ...commonFields, id: 'idle', title: createLabel('Idle'), control: 'select',
          choices: [30, 60], default: 60, value: runtimeOptions.idle },
        { ...commonFields, id: 'timeout', title: createLabel('Timeout'), control: 'integer',
          min: 1, advanced: true, default: 90, value: runtimeOptions.timeout },
      ],
    })
    return Response.json(softwareCatalog)
  })
  const root = render(owner)
  await page.getByRole('button', { name: /Fixture/ }).click()
  const timeoutField = page.getByRole('spinbutton', { name: 'Timeout' })
  await timeoutField.fill('0')
  await vi.waitFor(() => expect(root.textContent).toContain('at least 1'))
  expect(saveButton(root).disabled).toBe(true)
  await timeoutField.fill('100')
  await page.getByRole('switch', { name: 'Background' }).click()
  await page.getByRole('combobox', { name: 'Idle' }).click()
  await page.getByRole('option', { name: '30 s' }).click()
  await page.getByRole('button', { name: 'Reset to defaults' }).click()
  await vi.waitFor(() => expect(saveButton(root).disabled).toBe(true))
  expect(pathInput(root).value).toBe(initialPath)
  expect(requests).toHaveLength(1)
  await timeoutField.fill('120')
  currentPath = 'D:\\Other\\tool.exe'
  runtimeOptions.idle = 30
  revision++
  saveButton(root).click()
  await vi.waitFor(() => expect(pathInput(root).value).toBe(currentPath))
  expect(root.textContent).toContain('30 s')
  saveButton(root).click()
  await vi.waitFor(() => expect(root.textContent).toContain('Program saved.'))
  expect(requests.at(-1)?.body).toEqual({ expected_revision: 1, settings: { timeout: 120 } })
  await page.getByRole('button', { name: 'Reset to defaults' }).click()
  await page.getByRole('button', { name: 'Cancel' }).click()
  expect(root.querySelector<HTMLInputElement>('#software-setting-timeout')?.value).toBe('120')
  expect(saveButton(root).disabled).toBe(true)
})

it('shows software states and edits a validated external program without writing on cancel', async () => {
  let revision = 0
  let saved = 0
  let validateCalls = 0
  let currentExternal = external()
  const { owner, requests } = makeOwner(({ route, method, body }) => {
    const path = route.slice('/astrophoto/v1'.length)
    if (path === '/software' && method === 'GET') return Response.json(catalog(revision, currentExternal))
    if (path === '/nodes/pick-source') return Response.json({ status: 'selected', path: 'D:\\Astro\\siril-cli.exe' })
    if (path === '/software/siril/validate') {
      validateCalls++
      return Response.json(external({
        path: body!.path, status: validateCalls === 1 ? 'invalid' : 'ready',
        version: validateCalls === 1 ? null : '1.4.3',
      }))
    }
    if (path === '/software/siril/detect') {
      return Response.json(external({ source: 'automatic', path: 'C:\\Siril\\bin\\siril-cli.exe', version: '1.4.4' }))
    }
    if (path === '/software/siril/program' && method === 'PUT') {
      revision = ++saved
      currentExternal = external({
        source: body!.path ? 'manual' : 'automatic',
        path: body!.path ?? (saved === 1 ? 'C:\\Siril\\bin\\siril-cli.exe' : 'C:\\Auto\\siril.exe'),
        version: body!.path ? '1.4.4' : saved === 1 ? '1.4.4' : '1.4.2',
      })
      return Response.json(catalog(revision, currentExternal))
    }
    return new Response(null, { status: 404 })
  })
  const root = render(owner)

  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  const sirilCard = [...root.querySelectorAll('article')].find(article => article.textContent?.includes('Siril'))!
  expect(sirilCard.textContent).toMatch(/Ready.*Enabled.*1\.4\.2.*2 node types/s)
  for (const width of [240, 340, 560]) {
    root.style.width = width + 'px'
    const panel = root.querySelector<HTMLElement>('.ap-panel')!
    const body = panel.querySelector<HTMLElement>('.ap-scroll-body')!
    expect(panel.scrollWidth).toBeLessThanOrEqual(panel.clientWidth + 1)
    expect(body.scrollWidth).toBeLessThanOrEqual(body.clientWidth + 1)
  }

  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  expect(root.textContent).toContain('Auto Stretch')
  expect(root.textContent).toContain('Batch Auto Stretch')
  const download = root.querySelector<HTMLAnchorElement>(`a[href="${downloadUrl}"]`)!
  expect(download).toBeTruthy()
  expect(download.target).toBe('_blank')
  expect(download.rel).toContain('noopener')
  expect(pathInput(root).value).toBe(initialPath)

  await page.getByRole('button', { name: 'Browse' }).click()
  await vi.waitFor(() => expect(pathInput(root).value).toBe('D:\\Astro\\siril-cli.exe'))
  const picker = requests.find(request => request.route.endsWith('/nodes/pick-source'))!
  expect(picker.body).toEqual({ language: 'en', kind: 'program' })
  expect(picker.headers.get('X-AstroPhoto-Instance-ID')).toBe('storage-1')

  await page.getByRole('button', { name: 'Validate' }).click()
  await vi.waitFor(() => expect(root.textContent).toContain('Check result'))
  expect(root.textContent).toContain('Invalid')
  await page.getByRole('button', { name: 'Validate' }).click()
  await vi.waitFor(() => expect(root.textContent).toContain('1.4.3'))

  await page.getByRole('button', { name: 'Detect' }).click()
  await vi.waitFor(() => expect(pathInput(root).value).toBe('C:\\Siril\\bin\\siril-cli.exe'))
  expect(requests.find(request => request.route.endsWith('/detect'))?.body).toEqual({})
  expect(saveButton(root).disabled).toBe(false)
  await saveButton(root).click()
  await vi.waitFor(() => expect(root.textContent).toContain('Program saved.'))
  expect(requests.find(request => request.route.endsWith('/program'))?.body).toEqual({
    path: null, expected_revision: 0,
  })
  expect(saveButton(root).disabled).toBe(true)

  await page.elementLocator(pathInput(root)).fill('E:\\Unsaved\\siril-cli.exe')
  expect(saveButton(root).disabled).toBe(false)
  await page.getByRole('button', { name: 'Cancel', exact: true }).click()
  await vi.waitFor(() => expect(pathInput(root).value).toBe('C:\\Siril\\bin\\siril-cli.exe'))
  expect(saveButton(root).disabled).toBe(true)

  await page.getByRole('button', { name: 'Use automatic' }).click()
  await vi.waitFor(() => expect(pathInput(root).value).toBe(''))
  expect(saveButton(root).disabled).toBe(false)
  await saveButton(root).click()
  await vi.waitFor(() => expect(pathInput(root).value).toBe('C:\\Auto\\siril.exe'))
  const programs = requests.filter(request => request.route.endsWith('/program'))
  expect(programs.at(-1)?.body).toEqual({ path: null, expected_revision: 1 })
  expect(root.textContent).toContain('Automatic')

  root.style.width = '240px'
  await nextTick()
  const panel = root.querySelector<HTMLElement>('.ap-panel')!
  expect(panel.scrollWidth).toBeLessThanOrEqual(panel.clientWidth + 1)
})

it('drops late checks and keeps the draft after conflicts before retrying with the new revision', async () => {
  let revision = 0
  let loads = 0
  let validateRequested = false
  let resolveValidate!: (response: Response) => void
  const { owner, requests } = makeOwner(({ route, method, body }) => {
    const path = route.slice('/astrophoto/v1'.length)
    if (path === '/software' && method === 'GET') {
      loads++
      if (loads > 1) revision = 1
      return Response.json(catalog(revision, external()))
    }
    if (path === '/software/siril/validate') {
      validateRequested = true
      return new Promise(resolve => { resolveValidate = resolve })
    }
    if (path === '/software/siril/detect')
      return Response.json({ error: { code: 'SIRIL_RUN_FAILED' } }, { status: 503 })
    if (path === '/software/siril/program' && method === 'PUT') {
      if (body!.expected_revision === 0)
        return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      return Response.json(catalog(2, external({ path: body!.path, version: '1.5.0' })))
    }
    return new Response(null, { status: 404 })
  })
  const root = render(owner)

  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  await page.getByRole('button', { name: 'Validate' }).click()
  await vi.waitFor(() => expect(validateRequested).toBe(true))
  await page.getByRole('button', { name: 'Back' }).click()
  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  resolveValidate(Response.json(external({ status: 'invalid', version: null })))
  await new Promise(resolve => setTimeout(resolve, 0))
  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  expect(root.textContent).not.toContain('Check result')
  expect(pathInput(root).value).toBe(initialPath)

  await page.getByRole('button', { name: 'Detect' }).click()
  await vi.waitFor(() => expect(root.textContent).toContain('Could not detect the program'))
  await page.elementLocator(pathInput(root)).fill('D:\\Conflict\\siril-cli.exe')
  await saveButton(root).click()
  await vi.waitFor(() => expect(root.textContent).toContain('The software setting changed'))
  expect(pathInput(root).value).toBe('D:\\Conflict\\siril-cli.exe')
  expect(saveButton(root).disabled).toBe(false)

  await saveButton(root).click()
  await vi.waitFor(() => expect(root.textContent).toContain('Program saved.'))
  const programs = requests.filter(request => request.route.endsWith('/program'))
  expect(programs.map(request => request.body)).toEqual([
    { path: 'D:\\Conflict\\siril-cli.exe', expected_revision: 0 },
    { path: 'D:\\Conflict\\siril-cli.exe', expected_revision: 1 },
  ])
})

it('allows saving when validating the same previously invalid path recovers it', async () => {
  let currentExternal = external({ status: 'invalid', version: null })
  const { owner, requests } = makeOwner(({ route, method, body }) => {
    const routePath = route.slice('/astrophoto/v1'.length)
    if (routePath === '/software' && method === 'GET') return Response.json(catalog(0, currentExternal))
    if (routePath === '/software/siril/validate') {
      currentExternal = external({ status: 'ready', version: '1.4.6', path: body!.path })
      return Response.json(currentExternal)
    }
    if (routePath === '/software/siril/program' && method === 'PUT')
      return Response.json(catalog(1, external({ status: 'ready', version: '1.4.6', path: body!.path })))
    return new Response(null, { status: 404 })
  })
  const root = render(owner)

  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  expect(saveButton(root).disabled).toBe(true)
  await page.getByRole('button', { name: 'Validate' }).click()
  await vi.waitFor(() => expect(root.textContent).toContain('1.4.6'))
  expect(pathInput(root).value).toBe(initialPath)
  expect(saveButton(root).disabled).toBe(false)
  await saveButton(root).click()
  await vi.waitFor(() => expect(root.textContent).toContain('Program saved.'))
  expect(requests.find(request => request.route.endsWith('/program'))?.body).toEqual({
    path: initialPath, expected_revision: 0,
  })
})

it('follows external refreshes until edited and submits the draft revision after a conflict', async () => {
  let finishValidation!: (response: Response) => void
  let revision = 0
  let currentPath = initialPath
  const draft = 'D:\\Draft\\siril-cli.exe'
  const { owner, requests } = makeOwner(({ route, method, body }) => {
    const routePath = route.slice('/astrophoto/v1'.length)
    if (routePath === '/software' && method === 'GET')
      return Response.json(catalog(revision, external({ path: currentPath })))
    if (routePath.endsWith('/validate')) return new Promise<Response>(resolve => { finishValidation = resolve })
    if (routePath === '/software/siril/program' && method === 'PUT') {
      if (body!.expected_revision !== revision)
        return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      revision++
      currentPath = String(body!.path)
      return Response.json(catalog(revision, external({ path: currentPath })))
    }
    return new Response(null, { status: 404 })
  })
  const root = render(owner)

  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  expect(pathInput(root).value).toBe(initialPath)

  await page.getByRole('button', { name: 'Validate' }).click()
  await vi.waitFor(() => expect(finishValidation).toBeDefined())
  revision = 1
  currentPath = 'C:\\External\\siril-cli.exe'
  await loadSoftware(owner)
  await vi.waitFor(() => expect(pathInput(root).value).toBe(currentPath))
  finishValidation(Response.json(external()))
  await new Promise(requestAnimationFrame)
  expect(pathInput(root).value).toBe(currentPath)
  expect(saveButton(root).disabled).toBe(true)

  await page.elementLocator(pathInput(root)).fill(draft)
  revision = 2
  currentPath = 'C:\\External-2\\siril-cli.exe'
  await loadSoftware(owner)
  await vi.waitFor(() => expect(root.textContent).toContain('The software setting changed'))
  expect(pathInput(root).value).toBe(draft)

  await saveButton(root).click()
  await vi.waitFor(() => expect(requests.filter(request => request.route.endsWith('/program'))).toHaveLength(1))
  expect(requests.find(request => request.route.endsWith('/program'))?.body).toEqual({
    path: draft, expected_revision: 1,
  })
  await vi.waitFor(() => expect(saveButton(root).disabled).toBe(false))
  expect(pathInput(root).value).toBe(draft)
  expect(root.textContent).toContain('The software setting changed')
})

it('keeps the draft and conflict when a save response is older than a refreshed catalog', async () => {
  let revision = 0
  const draft = 'D:\\Draft\\siril-cli.exe'
  const refreshed = 'E:\\External\\siril-cli.exe'
  let releaseSave: ((response: Response) => void) | undefined
  const { owner } = makeOwner(({ route, method }) => {
    const routePath = route.slice('/astrophoto/v1'.length)
    if (routePath === '/software' && method === 'GET')
      return Response.json(catalog(revision, external({ path: revision ? refreshed : initialPath })))
    if (routePath === '/software/siril/program' && method === 'PUT')
      return new Promise(resolve => { releaseSave = resolve })
    return new Response(null, { status: 404 })
  })
  const root = render(owner)

  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  await page.elementLocator(pathInput(root)).fill(draft)
  await saveButton(root).click()
  await vi.waitFor(() => expect(releaseSave).toBeTypeOf('function'))

  revision = 2
  await loadSoftware(owner)
  await vi.waitFor(() => expect(root.textContent).toContain('The software setting changed'))
  releaseSave!(Response.json(catalog(1, external({ path: draft }))))
  await vi.waitFor(() => expect(saveButton(root).disabled).toBe(false))

  expect(pathInput(root).value).toBe(draft)
  expect(root.textContent).toContain('The software setting changed')
  expect(root.textContent).not.toContain('Program saved.')
})

it.each([false, true])('prior conflict %s never hides an unconfirmed save', async priorConflict => {
  let loads = 0
  let puts = 0
  const draft = 'D:\\Draft\\siril-cli.exe'
  const { owner } = makeOwner(({ route, method }) => {
    const routePath = route.slice('/astrophoto/v1'.length)
    if (routePath === '/software' && method === 'GET') {
      loads++
      if (loads === 1) return Response.json(catalog())
      if (priorConflict && loads === 2) return Response.json(catalog(1))
      throw new Error('offline')
    }
    if (routePath === '/software/siril/program' && method === 'PUT') {
      if (priorConflict && ++puts === 1)
        return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      throw new Error('connection lost')
    }
    return new Response(null, { status: 404 })
  })
  const root = render(owner)

  await vi.waitFor(() => expect(root.querySelectorAll('article')).toHaveLength(2))
  await page.getByRole('button', { name: /Siril/ }).click()
  await vi.waitFor(() => expect(root.querySelector('h3')?.textContent).toBe('Siril'))
  await page.elementLocator(pathInput(root)).fill(draft)
  await saveButton(root).click()
  if (priorConflict) {
    await vi.waitFor(() => expect(root.textContent).toContain('The software setting changed'))
    await saveButton(root).click()
  }
  await vi.waitFor(() => expect(root.textContent)
    .toContain('Could not confirm whether the program setting was saved'))

  expect(root.textContent).not.toContain('Could not save the program setting')
  expect(pathInput(root).value).toBe(draft)
})
