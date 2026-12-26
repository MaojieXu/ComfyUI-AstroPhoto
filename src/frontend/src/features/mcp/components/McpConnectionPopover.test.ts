import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { failed, mountConnection, running } from '../../../../tests/support/mcpPopover'
import { deferred, readyStatus } from '../../../../tests/support/runtimeFixtures'

let fixture: ReturnType<typeof mountConnection>
afterEach(() => fixture?.dispose())

function button(label: string) {
  return Array.from(document.querySelectorAll('button')).find(item => (item.getAttribute('aria-label') ?? item.textContent?.trim()) === label)
}

it('queries details on demand and renders client names as text with recent and active states', async () => {
  fixture = mountConnection()
  expect(fixture.details).not.toHaveBeenCalled()
  const name = '<strong>Codex</strong>'
  fixture.details.mockResolvedValueOnce(Response.json({
    ...running, recent_clients: [
      { name, active: true, last_seen: new Date().toISOString() },
      { name: 'Second', active: false, last_seen: new Date().toISOString() },
    ],
  }))
  fixture.trigger.click()
  await vi.waitFor(() => expect(document.querySelectorAll('li')).toHaveLength(2))
  expect(document.querySelector('li bdi')?.textContent).toBe(name)
  expect(document.querySelector('li')?.textContent).toContain('Calling')
  expect(document.querySelector('li strong')).toBeNull()
  expect(document.querySelectorAll('li')[1].textContent).toContain('Just now')
  expect(document.querySelector('textarea')).toBeNull()
  button('Show prompt')!.click()
  await nextTick()
  expect(document.querySelector('textarea')!.value).not.toContain(name)
  button('Refresh')!.click()
  await vi.waitFor(() => expect(document.body.textContent).toContain('No recent activity'))
  expect(document.querySelector('li')).toBeNull()
  expect(fixture.details).toHaveBeenCalledTimes(2)
  expect(fixture.status).toHaveBeenCalledOnce()
})

it('updates recent calls only for the open popover and matching runtime', async () => {
  fixture = mountConnection()
  const notify = (id: string) => fixture.events.dispatchEvent(
    new CustomEvent('astrophoto.mcp.activity', { detail: { runtime_id: id } }),
  )
  fixture.trigger.click()
  await vi.waitFor(() => expect(document.body.textContent).toContain('No recent activity'))
  notify('another-runtime')
  expect(fixture.details).toHaveBeenCalledOnce()
  fixture.details.mockResolvedValueOnce(Response.json({
    ...running, recent_clients: ['First', 'Second', 'Third', 'Fourth'].map(name => ({
      name, last_seen: new Date().toISOString(), active: false,
    })),
  }))
  notify(readyStatus().runtime_id)
  await vi.waitFor(() => expect(document.querySelectorAll('li')).toHaveLength(3))
  expect(document.body.textContent).toContain('First')
  expect(document.body.textContent).not.toContain('Fourth')
  fixture.trigger.click()
  await nextTick()
  notify(readyStatus().runtime_id)
  expect(fixture.details).toHaveBeenCalledTimes(2)
})

it('queries again after a read failure without requesting startup', async () => {
  fixture = mountConnection()
  fixture.details.mockRejectedValueOnce(new Error('secret path'))
  fixture.trigger.click()
  await vi.waitFor(() => expect(button('Check again')).toBeDefined())
  expect(document.body.textContent).not.toContain('secret path')
  expect(button('Retry startup')).toBeUndefined()
  button('Check again')!.click()
  await vi.waitFor(() => expect(document.querySelector('code')?.textContent).toBe(running.url))
  expect(fixture.retry).not.toHaveBeenCalled()
})

it('withholds both copy actions until a new successful status and detail follow the retry', async () => {
  fixture = mountConnection('en', true)
  fixture.trigger.click()
  await vi.waitFor(() => expect(button('Retry startup')).toBeDefined())
  expect(document.body.textContent).toContain('Port 8766 is in use')
  expect(document.querySelector('textarea')).toBeNull()
  const pending = deferred<Response>()
  fixture.retry.mockReturnValueOnce(pending.promise)
  fixture.status.mockResolvedValueOnce(Response.json(readyStatus()))
  fixture.details.mockResolvedValueOnce(Response.json(running))
  const retry = button('Retry startup')!
  retry.click()
  retry.click()
  await nextTick()
  expect(fixture.retry).toHaveBeenCalledOnce()
  expect(button('Copy prompt')).toBeUndefined()
  pending.resolve(Response.json(readyStatus()))
  await vi.waitFor(() => expect(button('Copy prompt')).toBeDefined())
  expect(document.querySelector('code')?.textContent).toBe(running.url)
  expect(fixture.details).toHaveBeenCalledTimes(2)
  fixture.owner.invalidate()
  await nextTick()
  expect(document.querySelector('textarea')).toBeNull()
  expect(button('Copy address')).toBeUndefined()
})

it('allows a repaired guide to be reloaded by an explicit retry', async () => {
  fixture = mountConnection('en', true)
  fixture.details.mockResolvedValueOnce(Response.json({ ...failed, error: { code: 'GUIDE_INVALID' } }))
  fixture.trigger.click()
  await vi.waitFor(() => expect(document.body.textContent).toContain('MCP guide'))
  fixture.status.mockResolvedValueOnce(Response.json(readyStatus()))
  fixture.details.mockResolvedValueOnce(Response.json(running))
  button('Retry startup')!.click()
  await vi.waitFor(() => expect(document.querySelector('code')?.textContent).toBe(running.url))
  expect(fixture.retry).toHaveBeenCalledOnce()
})

it.each([
  ['INVALID_CONFIG', 'Invalid MCP configuration'],
  ['UNTRUSTED_DEPLOYMENT', 'This deployment'],
])('avoids ineffective retries for %s', async (code, text) => {
  fixture = mountConnection('en', true)
  fixture.details.mockResolvedValueOnce(Response.json({ ...failed, error: { code } }))
  fixture.trigger.click()
  await vi.waitFor(() => expect(document.body.textContent).toContain(text))
  expect(button('Retry startup')).toBeUndefined()
  expect(button('Check again')).toBeDefined()
})

it.each([
  [['port'], 'Invalid MCP port', 'MCP 端口配置无效'],
  [['graceful_shutdown_seconds'], 'Invalid MCP shutdown timeout', 'MCP 关闭超时配置无效'],
  [['graceful_shutdown_seconds', 'port'], 'Invalid MCP port and shutdown timeout', 'MCP 端口和关闭超时配置无效'],
  [['private-value'], 'Invalid MCP configuration', 'MCP 配置无效'],
] as const)('explains invalid settings %j in both languages', async (fields, en, zh) => {
  for (const locale of ['en', 'zh'] as const) {
    fixture = mountConnection(locale, true)
    fixture.details.mockResolvedValueOnce(Response.json({ ...failed, error: { code: 'INVALID_CONFIG', fields } }))
    fixture.trigger.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain(locale === 'zh' ? zh : en))
    expect(document.body.textContent).not.toContain('private-value')
    expect(button(locale === 'zh' ? '重试启动' : 'Retry startup')).toBeUndefined()
    if (locale === 'en') fixture.dispose()
  }
})

it('does not guess an unknown port or claim a successful start from HTTP 200', async () => {
  fixture = mountConnection('zh', true)
  fixture.details.mockResolvedValueOnce(Response.json({ ...failed, error: { code: 'PORT_IN_USE' } }))
  fixture.trigger.click()
  await vi.waitFor(() => expect(button('重试启动')).toBeDefined())
  expect(document.body.textContent).not.toMatch(/876[56]/)
  button('重试启动')!.click()
  await vi.waitFor(() => expect(document.body.textContent).toContain('端口 8766 已被占用'))
  expect(button('复制提示词')).toBeUndefined()
  expect(fixture.retry).toHaveBeenCalledOnce()
})
