import { afterEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { mountConnection, running } from '../../../../tests/support/mcpPopover'
import { deferred, readyStatus } from '../../../../tests/support/runtimeFixtures'

let fixture: ReturnType<typeof mountConnection>
const button = (name: string) => page.getByRole('button', { name, exact: true })
const prompt = () => document.querySelector('textarea')!
afterEach(() => {
  fixture?.dispose()
  vi.restoreAllMocks()
})

it('copies the displayed URL and complete prompts, switches languages locally and restores focus', async () => {
  fixture = mountConnection()
  const write = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined)
  await button('Connect AI').click()
  await expect.element(button('Copy prompt')).toBeVisible()
  expect(prompt()).toBeNull()
  await button('Copy prompt').click()
  expect(write.mock.calls[0][0]).toContain(running.url)
  await button('Show prompt').click()
  expect(prompt().readOnly).toBe(true)
  const english = prompt().value
  expect(english).toContain(running.url)
  await button('Copy address').click()
  expect(write).toHaveBeenLastCalledWith(running.url)
  await expect.element(button('Copy address')).toHaveAttribute('title', 'Address copied')
  expect(page.getByText('Address copied').element().classList.contains('copy-status')).toBe(true)
  await button('Copy prompt').click()
  expect(write).toHaveBeenLastCalledWith(english)
  fixture.i18n.global.locale.value = 'zh'
  await expect.element(button('复制提示词')).toBeVisible()
  const chinese = prompt().value
  expect(chinese).toContain(running.url)
  expect(chinese).not.toBe(english)
  await button('复制提示词').click()
  expect(write).toHaveBeenLastCalledWith(chinese)
  expect(fixture.details).toHaveBeenCalledOnce()
  await userEvent.keyboard('{Escape}')
  await expect.element(button('连接 AI')).toHaveFocus()
  await expect.poll(() => page.getByRole('dialog').elements().length).toBe(0)
})

it('keeps text selectable after clipboard denial and wraps long activities in a narrow viewport', async () => {
  fixture = mountConnection()
  const width = window.innerWidth
  const height = window.innerHeight
  await page.viewport(320, 540)
  try {
    const url = 'http://127.0.0.1:80/mcp'
    fixture.details.mockResolvedValueOnce(Response.json({
      ...running, url, recent_clients: [{ name: 'X'.repeat(250), last_seen: new Date().toISOString(), active: true }],
    }))
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new DOMException('Denied', 'NotAllowedError'))
    await button('Connect AI').click()
    await button('Copy prompt').click()
    await expect.element(page.getByText(/Select and copy the prompt manually/)).toBeVisible()
    expect(prompt().value).toContain(url)
    prompt().select()
    expect(prompt().selectionEnd - prompt().selectionStart).toBe(prompt().value.length)
    const body = document.querySelector<HTMLElement>('[data-slot="popover-content"]')!
    expect(body.scrollWidth).toBeLessThanOrEqual(body.clientWidth)
    expect(body.clientWidth).toBeGreaterThan(0)
    expect(body.getBoundingClientRect().right).toBeLessThanOrEqual(window.innerWidth)
    await button('Copy address').click()
    await expect.element(page.getByText(/Select the address/)).toBeVisible()
    expect(getComputedStyle(document.querySelector('code')!).userSelect).toBe('text')
  } finally {
    await page.viewport(width, height)
  }
})

it('drops a late clipboard success and the old URL when the runtime changes', async () => {
  fixture = mountConnection()
  const pending = deferred<void>()
  vi.spyOn(navigator.clipboard, 'writeText').mockReturnValue(pending.promise)
  await button('Connect AI').click()
  await button('Show prompt').click()
  expect(prompt().value).toContain(running.url)
  await button('Copy prompt').click()
  fixture.owner.invalidate()
  await expect.poll(() => document.querySelector('textarea')).toBeNull()
  const url = 'http://127.0.0.1:8765/mcp'
  fixture.status.mockResolvedValueOnce(Response.json({ ...readyStatus(), runtime_id: 'different' }))
  fixture.details.mockResolvedValueOnce(Response.json({ ...running, url }))
  await fixture.owner.refresh()
  await expect.element(button('Copy prompt')).toBeVisible()
  pending.resolve()
  await pending.promise
  await expect.element(button('Hide prompt')).toBeVisible()
  expect(prompt().value).toContain(url)
  expect(prompt().value).not.toContain(running.url)
  expect(document.body.textContent).not.toContain('Prompt copied')
  await button('Connect AI').click()
  await expect.element(button('Connect AI')).toHaveFocus()
})

it('suppresses an obsolete detail on close and uses a fresh snapshot on reopen', async () => {
  fixture = mountConnection()
  const old = deferred<Response>()
  fixture.details.mockReturnValueOnce(old.promise)
  await button('Connect AI').click()
  await expect.poll(() => fixture.details.mock.calls.length).toBe(1)
  await button('Connect AI').click()
  await button('Connect AI').click()
  await expect.element(button('Copy address')).toBeVisible()
  old.resolve(Response.json({ ...running, url: 'http://127.0.0.1:1/mcp' }))
  await old.promise
  expect(fixture.details).toHaveBeenCalledTimes(2)
  expect(prompt()).toBeNull()
  await button('Show prompt').click()
  expect(prompt().value).toContain(running.url)
})

it('fits the sidebar as it resizes without covering the navigation rail', async () => {
  fixture = mountConnection('zh')
  const sidebar = fixture.trigger.parentElement!
  sidebar.classList.add('ap-sidebar')
  sidebar.style.cssText = 'margin-left: 70px; width: 300px; text-align: right'
  await button('连接 AI').click()
  await expect.element(button('复制提示词')).toBeVisible()
  const panel = document.querySelector<HTMLElement>('.astrophoto-mcp-popover')!
  await expect.poll(() => panel.getBoundingClientRect().width).toBe(292)
  expect(panel.getBoundingClientRect().left).toBeGreaterThanOrEqual(sidebar.getBoundingClientRect().left)
  expect(getComputedStyle(panel).paddingLeft).toBe('12px')
  sidebar.style.width = '400px'
  await expect.poll(() => panel.getBoundingClientRect().width).toBe(320)
})

it('anchors below the trigger without a modal overlay and closes on an outside click', async () => {
  fixture = mountConnection()
  const outside = document.createElement('button')
  outside.textContent = 'Outside action'
  outside.style.cssText = 'position:fixed;right:8px;bottom:8px'
  document.body.append(outside)
  try {
    await button('Connect AI').click()
    await expect.element(button('Copy prompt')).toBeVisible()
    const panel = document.querySelector<HTMLElement>('[data-slot="popover-content"]')!
    await expect.poll(() => panel.getBoundingClientRect().top).toBeGreaterThanOrEqual(
      fixture.trigger.getBoundingClientRect().bottom,
    )
    expect(panel.getBoundingClientRect().width).toBe(320)
    const show = button('Show prompt').element().getBoundingClientRect()
    const copy = button('Copy prompt').element().getBoundingClientRect()
    expect(show.top).toBe(copy.top)
    expect(show.height).toBe(copy.height)
    expect(show.right).toBeLessThan(copy.left)
    expect(panel.querySelector('h3')?.textContent).toBe('Recent activity')
    expect(panel.textContent).toContain('No recent activity')
    expect(panel.getBoundingClientRect().height).toBeLessThan(240)
    expect(document.body.style.pointerEvents).not.toBe('none')
    await button('Show prompt').click()
    await button('Hide prompt').click()
    expect(prompt()).toBeNull()
    await button('Outside action').click()
    await expect.poll(() => panel.isConnected).toBe(false)
    expect(document.activeElement).toBe(outside)
  } finally {
    outside.remove()
  }
})
