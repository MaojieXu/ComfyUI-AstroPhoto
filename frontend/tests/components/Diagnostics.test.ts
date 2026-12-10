import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { expect, test, vi } from 'vitest';
import DiagnosticsDialog from '../../src/features/diagnostics/DiagnosticsDialog.vue';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';

const selector = { kind: 'operation_id', id: '12345678-1234-1234-1234-123456789abc' } as const;

test('downloads the current JSONL only after the user clicks', async () => {
  const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:diagnostics');
  const release = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  app.api.fetchApi.mockResolvedValue(new Response(new Blob(['{"event":"backend.started"}\n']), {
    headers: { 'content-type': 'application/x-ndjson', 'content-disposition': 'attachment; filename="session.jsonl"' },
  }));
  const wrapper = mount(DiagnosticsDialog, { props: { open: true, selector },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    expect(app.api.fetchApi).not.toHaveBeenCalled();
    expect(document.body.textContent).toContain(selector.id);
    const button = [...document.querySelectorAll<HTMLButtonElement>('button')]
      .find(item => item.textContent?.includes('Download .jsonl'));
    expect(button).toBeTruthy();
    button!.click();
    await vi.waitFor(() => expect(click).toHaveBeenCalledOnce());
    expect(app.api.fetchApi).toHaveBeenCalledWith('/astrophoto/v1/diagnostics/session-log', expect.anything());
  } finally {
    wrapper.unmount(); create.mockRestore(); release.mockRestore(); click.mockRestore();
  }
});

test('download failure remains visible in the dialog', async () => {
  app.api.fetchApi.mockResolvedValue(Response.json({ error: { code: 'DIAGNOSTICS_UNAVAILABLE' } }, { status: 503 }));
  const wrapper = mount(DiagnosticsDialog, { props: { open: true, selector },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    const button = [...document.querySelectorAll<HTMLButtonElement>('button')]
      .find(item => item.textContent?.includes('Download .jsonl'));
    button!.click();
    await vi.waitFor(() => expect(document.querySelector('[role="alert"]')).toBeTruthy());
  } finally { wrapper.unmount(); }
});
