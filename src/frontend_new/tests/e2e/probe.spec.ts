import { execFile } from 'node:child_process'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { promisify } from 'node:util'
import { chromium, type Response } from 'playwright'
import { expect, it } from 'vitest'

const root = resolve(import.meta.dirname, '../../../..')
const origin = 'http://127.0.0.1:18188'
const endpoint = origin + '/api/astrophoto/v1/test/probe'

it('round-trips the isolated record through MCP, ComfyUI events and the Vue client', async () => {
  const run = process.env.ASTROPHOTO_JOINT_RUN
  if (!run || !/^joint-[a-f0-9]{10}$/.test(run)) throw new Error('Expected an explicit joint run name')
  const dir = resolve(root, '.artifact/tests/e2e', run)
  const ready = JSON.parse(readFileSync(resolve(dir, 'ready.json'), 'utf8'))
  expect(ready).toMatchObject({
    origin, mcp_url: 'http://127.0.0.1:8766/mcp', assets: { entry: '/extensions/isolated/main.js' },
    initial: { value: 'before', row_version: 1 },
  })
  expect(ready.instance).toBe(ready.database_id)
  expect(ready.instance).toBe(ready.manifest_id)
  const trace: string[] = []
  const events: unknown[] = []
  const responses: Response[] = []

  async function mcp(action: 'discover' | 'set' | 'get', value: string, version: number) {
    const args = ['run', '--no-sync', 'python', 'tests_new/support/host/joint.py', run!, action]
    if (action === 'set') args.push('--value', value, '--expected-version', String(version - 1))
    const { stdout } = await promisify(execFile)('uv', args, { cwd: root, timeout: 30_000 })
    const record = { value, row_version: version }
    expect(JSON.parse(stdout)).toMatchObject({
      runtime: ready.runtime, instance: ready.instance, is_error: false, result: record, database: record,
    })
  }

  await mcp('discover', 'before', 1)
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage({ locale: 'en-US' })
    page.setDefaultTimeout(15_000)
    page.on('websocket', socket => {
      if (new URL(socket.url()).pathname !== '/ws') return
      socket.on('framereceived', ({ payload }) => {
        if (typeof payload !== 'string' || !payload.includes('astrophoto.resources.changed')) return
        const frame = JSON.parse(payload)
        if (frame.type === 'astrophoto.resources.changed') {
          events.push(frame.data)
          trace.push('event')
        }
      })
    })
    page.on('request', request => {
      if (request.url() === endpoint) trace.push(request.method())
    })
    page.on('response', response => {
      if (response.url() === endpoint) responses.push(response)
    })

    async function checkResponse(index: number, value: string, version: number) {
      const response = responses[index]
      expect(response.status()).toBe(200)
      expect(response.request().headers()).toMatchObject({
        'x-astrophoto-local': '1',
        'x-astrophoto-runtime-id': ready.runtime,
        'x-astrophoto-instance-id': ready.instance,
      })
      expect(await response.json()).toMatchObject({ value, row_version: version })
    }

    await page.goto(origin)
    const tab = page.getByTestId('astrophoto.isolated.connection-tab-button')
    await tab.waitFor()
    await page.keyboard.press('Escape')
    await tab.click()
    const output = page.getByTestId('probe-record')
    const shown = (text: string) => expect.poll(() => output.textContent(), { timeout: 12_000 }).toBe(text)
    await shown('before / 1')
    await checkResponse(0, 'before', 1)
    const edit = page.getByRole('button', { name: 'Edit latest' })
    const input = page.getByLabel('Probe value')
    await edit.click()
    await input.fill('unsaved')
    await mcp('set', 'from-mcp', 2)
    await shown('from-mcp / 2')
    expect(trace).toEqual(['GET', 'event', 'GET'])
    expect(await input.inputValue()).toBe('unsaved')
    await checkResponse(1, 'from-mcp', 2)

    await edit.click()
    await input.fill('from-http')
    if (existsSync(resolve(dir, 'CLOSE')) || existsSync(resolve(dir, 'joint.json')))
      throw new Error('Joint window closed')
    await page.getByRole('button', { name: 'Save probe' }).click()
    await shown('from-http / 3')
    await expect.poll(() => page.getByTestId('probe-receipt').textContent()).toBe('confirmed')
    await mcp('get', 'from-http', 3)
    expect(trace).toEqual(['GET', 'event', 'GET', 'PATCH', 'event', 'GET'])
    const expected = { runtime_id: ready.runtime, instance_id: ready.instance, scope: 'equipment' }
    expect(events).toEqual([expected, expected])
    // The commit event may reach the browser before the PATCH response.
    const patchIndex = responses.findIndex(response => response.request().method() === 'PATCH')
    expect(responses[patchIndex].request().postDataJSON()).toEqual({ value: 'from-http', expected_version: 2 })
    await checkResponse(2, 'from-http', 3)
    await checkResponse(3, 'from-http', 3)
    const evidence = { trace, events, final: await output.textContent(), requests: responses.map(response => ({
      method: response.request().method(), status: response.status(), requestId: response.headers()['x-request-id'],
    })) }
    writeFileSync(resolve(dir, 'frontend.json'), JSON.stringify(evidence, null, 2), { flag: 'wx' })
  } finally {
    await browser.close()
  }
}, 150_000)
