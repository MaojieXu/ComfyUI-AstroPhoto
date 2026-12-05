import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { createFrontendI18n } from '../../src/i18n';
import { McpIndicator } from '../../src/features/sidebar/McpIndicator';

const api = vi.hoisted(() => ({ fetchMcp: vi.fn(), retryMcp: vi.fn() }));
vi.mock('../../src/api/mcp', () => api);

test('shows a running MCP independently of storage and lists agent roles', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null,
    connections: [{ id: 'one', role: 'Codex', state: 'connected', operation: null }] });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, props: { storageStatus: 'not_open' }, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await wrapper.find('button').trigger('click');
    await expect.poll(() => document.body.textContent).toContain('Codex');
    expect(document.body.textContent).toContain('data directory is not ready');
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
    await expect.poll(() => document.body.textContent).toContain('PORT_IN_USE');
    const retry = Array.from(document.querySelectorAll('button')).find(button => button.textContent?.trim() === 'Retry');
    expect(retry).toBeDefined(); retry!.click();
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
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-ready').exists()).toBe(true);
    await page.getByRole('button', { name: /MCP service details/ }).click();
    await page.getByRole('combobox', { name: 'Client configuration' }).click();
    await page.getByRole('option', { name: 'OpenCode' }).click();
    await expect.poll(() => document.querySelector('.ap-mcp-detail pre')?.textContent).toContain('"remote"');
  } finally { wrapper.unmount(); container.remove(); }
});

test('missing dependency shows a copyable repair command', async () => {
  api.fetchMcp.mockResolvedValue({ status: 'failed', url: 'http://127.0.0.1:8765/mcp', error: { code: 'DEPENDENCY_MISSING', message: 'No module', repair_command: "& 'C:/Comfy Python/python.exe' -m pip install -r 'requirements.txt'" }, connections: [] });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(McpIndicator, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.find('.ap-mcp-dot-unavailable').exists()).toBe(true);
    await page.getByRole('button', { name: /MCP service details/ }).click();
    await expect.poll(() => document.body.textContent).toContain('pip install -r');
    expect(document.body.textContent).toContain('Copy repair command');
  } finally { wrapper.unmount(); container.remove(); }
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
