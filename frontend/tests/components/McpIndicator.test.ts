import { app } from '../host';
import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { createFrontendI18n } from '../../src/i18n';
import { McpIndicator } from '../../src/features/sidebar/McpIndicator';

const api = vi.hoisted(() => ({ fetchMcp: vi.fn(), retryMcp: vi.fn() }));
vi.mock('../../src/api/mcp', () => api);

test('shows a running MCP independently of storage without repeating agent status', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null,
    connections: [{ id: 'one', role: 'Codex', state: 'connected', operation: null }] });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await wrapper.find('button').trigger('click');
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    expect(document.querySelector('.ap-mcp-detail pre')).toBeNull();
    expect(document.body.textContent).not.toContain('Reference configuration');
    expect(document.body.textContent).not.toContain('Agent connections');
    expect(document.body.textContent).not.toContain('MCP available');
  } finally { wrapper.unmount(); container.remove(); }
});

test('offers a retry when MCP is unavailable', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'failed', url: 'http://127.0.0.1:8765/mcp', error: { code: 'PORT_IN_USE', message: 'Port in use' }, connections: [] });
  api.retryMcp.mockResolvedValue(undefined);
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-unavailable').exists()).toBe(true);
    await wrapper.find('button').trigger('click');
    const [, notice] = app.extensionManager.toast.error.mock.calls.at(-1)!;
    notice.action.onClick();
    const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    const details = mount(dialog.component);
    expect(details.text()).toContain('PORT_IN_USE');
    await details.get('button').trigger('click');
    details.unmount();
    await expect.poll(() => api.retryMcp).toHaveBeenCalled();
  } finally { wrapper.unmount(); container.remove(); }
});

test('keyboard focus and Escape expose and dismiss details', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    const button = wrapper.find('button').element as HTMLButtonElement;
    button.focus();
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).toBeNull();
  } finally { wrapper.unmount(); container.remove(); }
});

test('pointer can open details and move into them', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await page.getByRole('button', { name: /MCP service details/ }).click();
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
  } finally { wrapper.unmount(); container.remove(); }
});


test('client configuration can be selected inside the hover panel', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await page.getByRole('button', { name: /MCP service details/ }).click();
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
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await userEvent.hover(page.getByRole('button', { name: /MCP service details/ }));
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
  api.fetchMcp.mockResolvedValue({ status: 'failed', url: 'http://127.0.0.1:8765/mcp', error: { code: 'DEPENDENCY_MISSING', message: 'No module', repair_command: "& 'C:/Comfy Python/python.exe' -m pip install -r 'requirements.txt'" }, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-unavailable').exists()).toBe(true);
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
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
  const i18n = createFrontendI18n();
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [i18n] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await page.getByRole('button', { name: /MCP service details/ }).click();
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
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const copy = vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('denied'));
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await page.getByRole('button', { name: /MCP service details/ }).click();
    await page.getByRole('button', { name: 'Copy prompt' }).click();
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[0]).toBe('Could not copy the prompt.');
  } finally { copy.mockRestore(); wrapper.unmount(); container.remove(); }
});

test('hover previews MCP details while a click pins them until an outside click', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const outside = document.createElement('button'); outside.textContent = 'Outside'; outside.style.cssText = 'position:fixed;right:0;bottom:0'; document.body.append(outside);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    outside.focus();
    const trigger = page.getByRole('button', { name: /MCP service details/ });
    await userEvent.hover(trigger);
    await expect.poll(() => document.querySelector('.ap-mcp-detail')).not.toBeNull();
    await userEvent.hover(page.getByRole('dialog').getByText('MCP service', { exact: true }));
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
