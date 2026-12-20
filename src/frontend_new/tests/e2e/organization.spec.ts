import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright'
import { expect, it } from 'vitest'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { assetService } from '@/features/assets/services/assetService'
import { projectService } from '@/features/assets/projects/services/projectService'

// Read a known demo created through MCP without loading a canvas or interacting with the user's tabs.
it('reads MCP-created organization records via the workbench clients on the original host', async () => {
  const instanceId = process.env.ASTROPHOTO_E2E_INSTANCE_ID
  const runtimeId = process.env.ASTROPHOTO_E2E_RUNTIME_ID
  const [projectId, master] = (process.env.ASTROPHOTO_ORGANIZATION_DEMO ?? '').split(',').map(Number)
  if (!instanceId || !runtimeId || ![projectId, master].every(id => Number.isSafeInteger(id) && id > 0))
    throw new Error('Supply the original runtime and instance IDs and the demo project and master IDs')
  const browser = await chromium.launch({ headless: true })
  try {
    const page = await browser.newPage()
    const response = await page.goto('http://127.0.0.1:8188/extensions')
    expect(await response?.json()).toContain('/extensions/ComfyUI_AstroPhoto/main.js')
    const owner = useRuntimeStatus(async (route, init) => {
      if (init.method !== 'GET') throw new Error('Read-only host verification')
      const data = await page.evaluate(async ({ route, headers }) => {
        const res = await fetch('/api' + route, { headers })
        return { body: await res.text(), status: res.status, headers: Array.from(res.headers.entries()) }
      }, { route, headers: Object.fromEntries(new Headers(init.headers).entries()) })
      return new Response(data.body, { status: data.status, headers: data.headers })
    }, ['GET /assets', 'GET /assets/:id', 'GET /assets/:id/references', 'GET /projects/:id'])
    const client = owner.client
    expect(await owner.refresh()).toMatchObject({ runtime_id: runtimeId, storage: { instance_id: instanceId, status: 'ready' } })
    const target = owner.availableStorageTarget('assets')
    if (!target) throw new Error('No active library')
    const library = assetService(client, target)
    const project = await projectService(client, target).get(projectId, new AbortController().signal)
    expect(project.asset_count).toBe(2)
    const members = await library.list({ project_id: projectId })
    expect(members.total).toBe(2)
    expect(members.items.find(row => row.media_type === 'sequence')?.file_count).toBe(2)
    const asset = await library.detail(master)
    expect(asset).toMatchObject({ role: 'master', frame_type: 'dark' })
    const usage = await library.references(master, 'project')
    expect(usage.items.filter(row => row.relation === 'project' && row.project_id === projectId)).toHaveLength(2)
    for (const file of ['main.js', 'assets/main.css']) {
      const remote = await page.request.get('http://127.0.0.1:8188/extensions/ComfyUI_AstroPhoto/' + file)
      expect(remote.ok()).toBe(true)
      const hash = (bytes: Buffer) => createHash('sha256').update(bytes).digest('hex')
      expect(hash(await remote.body())).toBe(hash(await readFile('../../js_new/' + file)))
    }
  } finally {
    await browser.close()
  }
})
