import { app } from '../host';
import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { createFrontendI18n } from '../../src/i18n';
import enMcp from '../../src/i18n/locales/en/mcp.json';
import zhMcp from '../../src/i18n/locales/zh/mcp.json';
import { McpIndicator } from '../../src/features/sidebar/McpIndicator';
import '../../src/styles/theme.css';

const api = vi.hoisted(() => ({ fetchMcp: vi.fn(), retryMcp: vi.fn() }));
vi.mock('../../src/api/mcp', () => api);

test('shows registered agents and client configuration without status lights', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null,
    connections: [{ id: 'one', role: 'Codex', state: 'connected', operation: null }], registrations: ['Codex'], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    await wrapper.find('button').trigger('click');
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    expect(document.querySelector('.ap-mcp-detail pre')).toBeNull();
    expect(document.body.textContent).not.toContain('Reference configuration');
    expect(document.body.textContent).toContain('Codex');
    expect(wrapper.find('.ap-mcp-dot').exists()).toBe(false);
    expect(document.body.textContent).not.toContain('MCP available');
  } finally { wrapper.unmount(); container.remove(); }
});

test('wraps a 120-character registration name without horizontal scrolling', async () => {
  const role = 'W'.repeat(120);
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null,
    connections: [], registrations: [role], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await page.getByRole('button', { name: 'Connect AI', exact: true }).click();
    await expect.element(page.getByRole('dialog').getByText(role, { exact: true })).toBeVisible();
    const dialog = document.querySelector<HTMLElement>('.ap-mcp-detail')!;
    const name = dialog.querySelector('.ap-mcp-role')!;
    const range = document.createRange();
    range.selectNodeContents(name);
    expect(range.getClientRects().length).toBeGreaterThan(1);
    expect(dialog.scrollWidth).toBeLessThanOrEqual(dialog.clientWidth);
  } finally { wrapper.unmount(); container.remove(); }
});

test('localizes the port conflict notice and keeps the system error in diagnostics', async () => {
  const systemError = '[WinError 10048] 通常每个套接字地址只允许使用一次。';
  api.fetchMcp.mockResolvedValue({ status: 'failed', url: 'http://127.0.0.1:8765/mcp', error: { code: 'PORT_IN_USE', message: systemError }, connections: [], registrations: [], unassociated_registration: false });
  api.retryMcp.mockResolvedValue(undefined);
  app.extensionManager.toast.error.mockReturnValueOnce(76).mockReturnValue(77);
  const container = document.createElement('div'); document.body.append(container);
  const i18n = createFrontendI18n();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [i18n] } });
  try {
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[0]).toBe('MCP unavailable');
    expect(app.extensionManager.toast.error.mock.calls.at(-1)![1]).toMatchObject({
      description: 'The fixed port is in use. Close the program using it and retry.', action: { label: 'Diagnostics' },
    });
    i18n.global.locale.value = 'zh';
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[0]).toBe('MCP 不可用');
    expect(app.extensionManager.toast.dismiss).toHaveBeenCalledWith(76);
    const [, notice] = app.extensionManager.toast.error.mock.calls.at(-1)!;
    expect(notice).toMatchObject({
      description: '固定端口已被占用。关闭占用它的程序后点击重试。', action: { label: '诊断详情' },
    });
    notice.action.onClick();
    const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    const details = mount(dialog.component);
    expect(details.text()).toContain('PORT_IN_USE');
    expect(details.text()).toContain(systemError);
    await details.get('button').trigger('click');
    details.unmount();
    await expect.poll(() => api.retryMcp).toHaveBeenCalled();
  } finally { wrapper.unmount(); container.remove(); }
});

test('an open connection panel reflects registration changes without a page refresh', async () => {
  const running = { status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] };
  api.fetchMcp.mockResolvedValue({ ...running, registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await page.getByRole('button', { name: 'Connect AI', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await expect.element(dialog.getByText('No agent registered')).toBeVisible();
    api.fetchMcp.mockResolvedValue({ ...running, registrations: ['Codex', 'Pi', null], unassociated_registration: true });
    await expect.element(dialog.getByText('Codex', { exact: true }), { timeout: 5000 }).toBeVisible();
    await expect.element(dialog.getByText('Pi', { exact: true })).toBeVisible();
    await expect.element(dialog.getByText('Unknown agent', { exact: true })).toBeVisible();
    await expect.element(dialog.getByText('An agent attempted to register, but its identity could not be associated.')).toBeVisible();
    api.fetchMcp.mockRejectedValue(new Error('unavailable'));
    await expect.element(dialog.getByText('Checking or status unknown'), { timeout: 5000 }).toBeVisible();
    await expect.element(dialog.getByText('Codex', { exact: true })).not.toBeInTheDocument();
  } finally { wrapper.unmount(); container.remove(); }
});

test('keyboard focus and Escape expose and dismiss details', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    const button = wrapper.find('button').element as HTMLButtonElement;
    button.focus();
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).toBeNull();
  } finally { wrapper.unmount(); container.remove(); }
});

test('pointer can open details and move into them', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    await page.getByRole('button', { name: /Connect AI/ }).click();
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
  } finally { wrapper.unmount(); container.remove(); }
});


test('client configuration can be selected inside the hover panel', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    await page.getByRole('button', { name: /Connect AI/ }).click();
    for (const [client, expected] of [['Codex', '[mcp_servers.astrophoto]'], ['Pi', 'mcpServers'],
      ['DeepSeek Harness', '@deepseek-ai/dsh-mcp-client'], ['OpenCode', '"remote"'], ['WorkBuddy', 'streamableHttp']]) {
      await page.getByRole('combobox', { name: 'Client configuration' }).click();
      await page.getByRole('option', { name: client, exact: true }).click();
      await page.getByRole('button', { name: 'Copy prompt' }).click();
      expect(copy.mock.calls.at(-1)?.[0]).toContain(expected);
      expect(copy.mock.calls.at(-1)?.[0]).toContain(`Client: ${client}`);
    }
  } finally { copy.mockRestore(); wrapper.unmount(); container.remove(); }
});

test('a hover-opened panel remains open while selecting a client and copying', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    await userEvent.hover(page.getByRole('button', { name: /Connect AI/ }));
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await page.getByRole('combobox', { name: 'Client configuration' }).click();
    await new Promise(resolve => setTimeout(resolve, 250));
    expect(document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await page.getByRole('option', { name: 'Codex', exact: true }).click();
    expect(document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await page.getByRole('button', { name: 'Copy prompt' }).click();
    expect(copy.mock.calls.at(-1)?.[0]).toContain('Client: Codex');
    await page.getByRole('combobox', { name: 'Client configuration' }).click();
    await userEvent.keyboard('{Escape}');
    await expect.poll(() => document.querySelector('[role="listbox"]')).toBeNull();
    expect(document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await userEvent.keyboard('{Escape}');
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).toBeNull();
  } finally { copy.mockRestore(); wrapper.unmount(); container.remove(); }
});

test('missing dependency reports the repair command in the issue notice', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'failed', url: 'http://127.0.0.1:8765/mcp', error: { code: 'DEPENDENCY_MISSING', message: 'No module', repair_command: "& 'C:/Comfy Python/python.exe' -m pip install -r 'requirements.txt'" }, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.length > 0).toBe(true);
    await expect.poll(() => app.extensionManager.toast.error).toHaveBeenCalled();
    const [, notice] = app.extensionManager.toast.error.mock.calls.at(-1)!;
    notice.action.onClick();
    const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    const details = mount(dialog.component);
    expect(details.text()).toContain('pip install -r');
    details.unmount();
  } finally { wrapper.unmount(); container.remove(); }
});

test('copies the general prompt in the selected interface language', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
  const i18n = createFrontendI18n();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [i18n] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    await page.getByRole('button', { name: /Connect AI/ }).click();
    await page.getByRole('button', { name: 'Copy prompt' }).click();
    expect(copy.mock.calls.at(-1)?.[0]).toContain('your current client');
    expect(copy.mock.calls.at(-1)?.[0]).toContain('http://127.0.0.1:8765/mcp');
    i18n.global.locale.value = 'zh';
    await page.getByRole('button', { name: '已复制' }).click();
    expect(copy.mock.calls.at(-1)?.[0]).toContain('你当前使用的客户端');
    expect(copy.mock.calls.at(-1)?.[0]).toContain('http://127.0.0.1:8765/mcp');
  } finally { copy.mockRestore(); wrapper.unmount(); container.remove(); }
});

test('reports a clipboard failure without referring to a preview', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('denied'));
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    await page.getByRole('button', { name: /Connect AI/ }).click();
    await page.getByRole('button', { name: 'Copy prompt' }).click();
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[0]).toBe('Could not copy the prompt.');
  } finally { copy.mockRestore(); wrapper.unmount(); container.remove(); }
});

test('hover previews MCP details while a click pins them until an outside click', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [], registrations: [], unassociated_registration: false });
  const container = document.createElement('div'); document.body.append(container);
  const outside = document.createElement('button'); outside.textContent = 'Outside'; outside.style.cssText = 'position:fixed;right:0;bottom:0'; document.body.append(outside);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => api.fetchMcp.mock.calls.length > 0).toBe(true);
    outside.focus();
    const trigger = page.getByRole('button', { name: /Connect AI/ });
    await userEvent.hover(trigger);
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await userEvent.hover(page.getByRole('dialog').getByText('Connect AI', { exact: true }));
    expect(document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await userEvent.hover(page.getByRole('button', { name: 'Outside' }));
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).toBeNull();
    expect(document.activeElement).toBe(outside);
    await trigger.click();
    await userEvent.unhover(trigger);
    await new Promise(resolve => setTimeout(resolve, 250));
    expect(document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await page.getByRole('button', { name: 'Outside' }).click();
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).toBeNull();
  } finally { wrapper.unmount(); container.remove(); outside.remove(); }
});

test('localizes the host restriction failure and keeps the reason in diagnostics', async () => {
  const message = 'Use a local, single-user ComfyUI host without TLS or CORS.';
  api.fetchMcp.mockResolvedValue({ status: 'failed', url: 'http://127.0.0.1:8765/mcp',
    error: { code: 'HOST_NOT_LOCAL', message }, connections: [], registrations: [], unassociated_registration: false });
  const toast = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dismiss = app.extensionManager.toast.dismiss as ReturnType<typeof vi.fn>;
  toast.mockReturnValue(72).mockReturnValueOnce(71);
  const container = document.createElement('div'); document.body.append(container);
  const i18n = createFrontendI18n();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [i18n] } });
  try {
    await expect.poll(() => toast.mock.calls.at(-1)?.[0]).toBe('MCP unavailable');
    expect(toast.mock.calls.at(-1)![1].description).toBe(enMcp.errors.HOST_NOT_LOCAL);
    i18n.global.locale.value = 'zh';
    await expect.poll(() => toast.mock.calls.at(-1)?.[0]).toBe('MCP 不可用');
    expect(dismiss).toHaveBeenCalledWith(71);
    const [, notice] = toast.mock.calls.at(-1)!;
    expect(notice.description).toBe(zhMcp.errors.HOST_NOT_LOCAL);
    notice.action.onClick();
    const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    const details = mount(dialog.component);
    expect(details.text()).toContain('HOST_NOT_LOCAL');
    expect(details.text()).toContain(message);
    details.unmount();
  } finally { wrapper.unmount(); container.remove(); }
});

test('a failed status query reports its own title instead of the neutral status label', async () => {
  api.fetchMcp.mockRejectedValue(new Error('host restarted'));
  const toast = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => toast.mock.calls.length).toBeGreaterThan(0);
    expect(toast.mock.calls.at(-1)![0]).toBe(enMcp.mcp.statusFailed);
    expect(toast.mock.calls.at(-1)![0]).not.toBe(enMcp.mcp.unknown);
  } finally { wrapper.unmount(); container.remove(); }
});
