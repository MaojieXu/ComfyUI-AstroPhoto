import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { expect, test, vi } from 'vitest';
import DiagnosticsDialog from '../../src/features/diagnostics/DiagnosticsDialog.vue';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';

const selector = { kind: 'operation_id', id: '12345678-1234-1234-1234-123456789abc' } as const;
const detail = () => Response.json({ status: 'no_match', selector, events: [], evidence_notes: [] });
const detailPath = '/astrophoto/v1/diagnostics/get';

test('exports a complete default archive and never requests raw output without confirmation', async () => {
  const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:diagnostics');
  const release = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  let body: Record<string, unknown> | undefined;
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path === detailPath) return detail();
    expect(path).toBe('/astrophoto/v1/diagnostics/export');
    body = JSON.parse(String(request.body));
    return new Response(new Blob(['zip']), { headers: {
      'content-type': 'application/zip', 'content-disposition': 'attachment; filename="diagnostics.zip"',
    } });
  });
  const wrapper = mount(DiagnosticsDialog, { props: { open: true, selector },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    const buttons = [...document.querySelectorAll<HTMLButtonElement>('button')];
    const exportButton = buttons.find(button => button.textContent?.includes('Export .zip'));
    expect(exportButton).toBeTruthy();
    exportButton!.click();
    await vi.waitFor(() => expect(body).toEqual({ include_raw_output: false, raw_acknowledged: false,
      selector }));
    await vi.waitFor(() => expect(click).toHaveBeenCalledOnce());
    expect(create).toHaveBeenCalledOnce();
    wrapper.unmount();
  } finally {
    create.mockRestore(); release.mockRestore(); click.mockRestore();
  }
});

test('raw output requires an explicit second confirmation before the request', async () => {
  app.extensionManager.dialog.confirm.mockResolvedValue(false);
  const fetch = app.api.fetchApi.mockImplementation(async () => detail());
  const wrapper = mount(DiagnosticsDialog, { props: { open: true, selector }, attachTo: document.body,
    global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    const raw = document.querySelector<HTMLInputElement>('button[data-slot="checkbox"]');
    expect(raw).toBeTruthy();
    raw!.click();
    await nextTick();
    const exportButton = [...document.querySelectorAll<HTMLButtonElement>('button')]
      .find(button => button.textContent?.includes('Export with raw output'));
    expect(exportButton).toBeTruthy();
    exportButton!.click();
    await vi.waitFor(() => expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce());
    expect(fetch.mock.calls.map(([path]) => path)).toEqual([detailPath]);
  } finally { wrapper.unmount(); }
});

test('an error details window exports both bounds and identifies the current error scope', async () => {
  const since = '2026-12-06T01:18:45.000Z';
  const until = '2026-12-06T01:28:45.000Z';
  const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:diagnostics');
  const release = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  let body: Record<string, unknown> | undefined;
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path === detailPath) return detail();
    expect(path).toBe('/astrophoto/v1/diagnostics/export');
    body = JSON.parse(String(request.body));
    return new Response(new Blob(['zip']), { headers: { 'content-type': 'application/zip' } });
  });
  const wrapper = mount(DiagnosticsDialog, { props: { open: true, selector, since, until },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    expect(document.body.textContent).toContain(`${selector.kind}: ${selector.id}`);
    const exportButton = [...document.querySelectorAll<HTMLButtonElement>('button')]
      .find(button => button.textContent?.includes('Export .zip'));
    exportButton!.click();
    await vi.waitFor(() => expect(body).toEqual({
      include_raw_output: false, raw_acknowledged: false, selector, since, until,
    }));
  } finally {
    wrapper.unmount(); create.mockRestore(); release.mockRestore(); click.mockRestore();
  }
});

test('a missing diagnostics window keeps the dialog open with the user-facing error', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => path === detailPath ? detail()
    : Response.json({ error: { code: 'DIAGNOSTICS_NOT_FOUND' } }, { status: 404 }));
  const wrapper = mount(DiagnosticsDialog, { props: { open: true, selector, since: '2026-12-06T01:18:45.000Z', until: '2026-12-06T01:28:45.000Z' },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    const exportButton = [...document.querySelectorAll<HTMLButtonElement>('button')]
      .find(button => button.textContent?.includes('Export .zip'));
    exportButton!.click();
    await vi.waitFor(() => expect(document.body.textContent).toContain('No matching diagnostics were found.'));
  } finally { wrapper.unmount(); }
});
