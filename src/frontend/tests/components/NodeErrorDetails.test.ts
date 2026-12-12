import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { expect, test, vi } from 'vitest';
import { userEvent } from 'vitest/browser';
import { NodeErrorDialog } from '../../src/features/nodes/errors/NodeErrorDialog';
import { registerNodeErrors } from '../../src/features/nodes/errors/register';
import { diagnosticsWindow, exceptionClassName, parseErrorCode, timestampDate } from '../../src/features/nodes/errors/state';
import { createFrontendI18n } from '../../src/i18n';
import { sirilBundle } from '../../../astrophoto_software/siril/frontend';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

test('extract reason and copy work without diagnostics', async () => {
  const i18n = createFrontendI18n();
  i18n.global.locale.value = 'zh';
  const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
  const onExport = vi.fn().mockRejectedValue(new Error('diagnostics unavailable'));
  const view = mount(NodeErrorDialog, {
    props: { error: { code: 'SOURCE_NOT_FOUND', nodeType: 'AstroPhotoExtractFiles', nodeTitle: '提取文件',
      promptId: 'run-1', executionNodeId: '1',
      extractFailure: { stage: 'resolve_selection', reason: 'selected_files_missing', missingCount: 1 } },
    onClose: vi.fn(), onExport },
    global: { plugins: [i18n] },
  });
  try {
    expect(view.text()).toContain('有 1 个已选文件已不在输入目录');
    await view.findAll('button').find(button => button.text() === '下载日志')!.trigger('click');
    await vi.waitFor(() => expect(view.text()).toContain('生成或下载日志失败'));
    await view.findAll('button').find(button => button.text() === '复制排查信息')!.trigger('click');
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining('有 1 个已选文件已不在输入目录'));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining('run-1'));
  } finally {
    view.unmount();
    writeText.mockRestore();
  }
});

type Extension = Parameters<ComfyApp['registerExtension']>[0];

function mountHost() {
  const container = document.body.appendChild(document.createElement('div'));
  const nodes: Record<string, unknown>[] = [];
  const graph = { id: 'graph', nodes, getNodeById: (id: string | number) => nodes.find(node => String(node.id) === String(id)) };
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = {
    ...app,
    canvas: { graph, setDirty: vi.fn() },
    registerExtension,
  } as unknown as ComfyApp;
  const cleanup = registerNodeErrors(host);
  const extension = registerExtension.mock.calls[0][0];
  extension.setup?.();
  function node(id: number, code = 'STORAGE_UNAVAILABLE') {
    const widget = { hidden: true, serialize: false, onRemove: vi.fn(), element: null as unknown as HTMLElement, name: 'astrophoto_error_details' };
    const value = {
      id, graph, comfyClass: 'AstroPhotoAggregate', title: `Node ${id}`, size: [320, 90],
      widgets: [], setSize: (next: [number, number]) => { value.size = [...next]; }, computeSize: () => [320, 126], setDirtyCanvas: vi.fn(),
      addDOMWidget: (_name: string, _type: string, content: HTMLElement) => {
        container.append(content);
        Object.assign(widget, { node: value, element: content });
        return widget;
      },
    };
    nodes.push(value);
    extension.nodeCreated?.(value as never, host);
    return { value, widget, element: widget.element, code };
  }
  const error = (value: ReturnType<typeof node>['value'], prompt = 'prompt-1', code = value.comfyClass === 'AstroPhotoAggregate' ? 'STORAGE_UNAVAILABLE' : 'PREVIEW_FAILED') => {
    app.extensionManager.lastExecutionError = {
      prompt_id: prompt, node_id: value.id, node_type: value.comfyClass,
      exception_message: `AstroPhoto/${code}: failed`, exception_type: 'module.StorageError', timestamp: 1765000000000,
    } as never;
    app.api.dispatchEvent(new CustomEvent('execution_error', { detail: app.extensionManager.lastExecutionError }));
  };
  return { host, extension, node, error, cleanup, container, graph, nodes };
}

test('mounts a hidden details widget and shows the latest reliably scoped error', async () => {
  const context = mountHost();
  try {
    const first = context.node(4);
    const second = context.node(5);
    expect(first.widget.hidden).toBe(true);
    context.error(first.value);
    context.error(second.value, 'prompt-2', 'PREVIEW_FAILED');
    await nextTick();
    expect(first.widget.hidden).toBe(false);
    expect(second.widget.hidden).toBe(false);
    expect(first.value.size[1]).toBeGreaterThan(90);
    expect(first.element.textContent).toContain('STORAGE_UNAVAILABLE');
    expect(second.element.textContent).toContain('PREVIEW_FAILED');
    context.error(first.value, 'prompt-3', 'PREVIEW_FAILED');
    await nextTick();
    expect(first.element.textContent).toContain('PREVIEW_FAILED');
    expect(second.element.textContent).toContain('PREVIEW_FAILED');
    context.error(first.value, 'prompt-4', 'PREVIEW_FAILED');
    await nextTick();
    expect(first.element.textContent).toContain('PREVIEW_FAILED');
  } finally {
    context.cleanup();
  }
});

test('an error from another workflow is not attached to a same-numbered node', async () => {
  const context = mountHost();
  try {
    const first = context.node(4);
    app.extensionManager.lastExecutionError = { prompt_id: 'other', node_id: 99, exception_message: 'STORAGE_UNAVAILABLE' } as never;
    app.api.dispatchEvent(new CustomEvent('execution_error', { detail: app.extensionManager.lastExecutionError }));
    await nextTick();
    expect(first.widget.hidden).toBe(true);
    expect(first.element.textContent).not.toContain('STORAGE_UNAVAILABLE');
  } finally {
    context.cleanup();
  }
});

test('new runs, per-node success and workflow replacement clear the right entries', async () => {
  const context = mountHost();
  try {
    const first = context.node(4);
    const second = context.node(5);
    context.error(first.value, 'prompt-1');
    context.error(second.value, 'prompt-1', 'PREVIEW_FAILED');
    await nextTick();
    app.extensionManager.lastExecutionError = { prompt_id: 'prompt-1', node_id: 5 } as never;
    app.api.dispatchEvent(new CustomEvent('executed', { detail: { node: 4, prompt_id: 'prompt-1' } }));
    await nextTick();
    expect(first.widget.hidden).toBe(true);
    expect(second.widget.hidden).toBe(false);
    app.extensionManager.lastExecutionError = null;
    app.api.dispatchEvent(new CustomEvent('execution_start', { detail: { prompt_id: 'prompt-2' } }));
    await nextTick();
    expect(second.widget.hidden).toBe(true);
    expect(second.value.size[1]).toBe(90);
    context.error(first.value);
    await nextTick();
    context.extension.beforeConfigureGraph?.();
    await nextTick();
    expect(first.widget.hidden).toBe(true);
  } finally {
    context.cleanup();
  }
});

test('bare native codes are parsed; free-form messages and unrelated types are not', () => {
  expect(parseErrorCode('STORAGE_UNAVAILABLE\n')).toBe('STORAGE_UNAVAILABLE');
  expect(parseErrorCode('AstroPhoto/SIRIL_RUN_FAILED: command failed')).toBe('SIRIL_RUN_FAILED');
  expect(parseErrorCode('Error: AstroPhoto/SIRIL_RUN_FAILED: command failed')).toBeUndefined();
  expect(parseErrorCode('some lowercase text')).toBeUndefined();
  expect(exceptionClassName('<class \'module.StorageError\'>')).toBe('StorageError');
  expect(exceptionClassName('module.Deep.StorageError')).toBe('StorageError');
  expect(exceptionClassName('')).toBeUndefined();
});

test('the diagnostics window is five minutes around a reliable timestamp and thirty otherwise', () => {
  const timestamp = Date.parse('2026-12-06T01:23:45Z');
  expect(timestampDate(timestamp)?.toISOString()).toBe('2026-12-06T01:23:45.000Z');
  expect(timestampDate('1765000000000')?.toISOString()).toBe('2025-12-06T05:46:40.000Z');
  expect(diagnosticsWindow(timestamp)).toEqual({
    since: '2026-12-06T01:18:45.000Z', until: '2026-12-06T01:28:45.000Z',
  });
  expect(diagnosticsWindow(undefined, timestamp)).toEqual({
    since: '2026-12-06T00:53:45.000Z', until: '2026-12-06T01:53:45.000Z',
  });
});

test('the details row is keyboard reachable and opens one host dialog', async () => {
  const context = mountHost();
  const close = vi.fn();
  app.extensionManager.dialog.showExtensionDialog.mockReturnValue({ closeDialog: close });
  try {
    const first = context.node(4);
    context.error(first.value);
    await nextTick();
    const trigger = first.element.querySelector<HTMLButtonElement>('.ap-node-error-trigger')!;
    trigger.focus();
    await userEvent.keyboard('{Enter}');
    expect(app.extensionManager.dialog.showExtensionDialog).toHaveBeenCalledOnce();
    const [options] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    expect(options.title).toBe('AstroPhoto node error');
    expect(options.component).toBeTruthy();
  } finally {
    context.cleanup();
  }
});

test('the narrow row hides text but keeps an accessible icon action', async () => {
  const context = mountHost();
  try {
    const first = context.node(4);
    first.element.style.width = '180px';
    context.error(first.value);
    await nextTick();
    const trigger = first.element.querySelector<HTMLButtonElement>('.ap-node-error-trigger')!;
    expect(trigger.getAttribute('aria-label')).toContain('AstroPhoto error');
    expect(getComputedStyle(first.element.querySelector('.ap-node-error-action')!).display).toBe('none');
    expect(getComputedStyle(first.element.querySelector('.ap-node-error-code')!).display).toBe('none');
    first.element.style.width = '320px';
    context.error(first.value);
    await nextTick();
    expect(getComputedStyle(first.element.querySelector('.ap-node-error-code')!).display).not.toBe('none');
  } finally {
    context.cleanup();
  }
});

test('node removal releases the widget and the dialog presents only reliable fields', async () => {
  const context = mountHost();
  try {
    const first = context.node(4);
    context.error(first.value);
    await nextTick();
    const onRemove = first.widget.onRemove;
    onRemove();
    expect(first.element.textContent).toBe('');
    const view = mount(NodeErrorDialog, {
      props: { error: {
        code: 'STORAGE_UNAVAILABLE', nodeType: 'AstroPhotoSirilAutoStretch', nodeTitle: 'Auto stretch',
        promptId: 'prompt-1', timestamp: 1765000000000, exceptionType: 'StorageError',
      }, onClose: vi.fn(), onExport: vi.fn() },
      global: { plugins: [createFrontendI18n()] },
    });
    expect(view.text()).toContain('STORAGE_UNAVAILABLE');
    expect(view.text()).toContain('Host run ID');
    expect(view.text()).toContain('StorageError');
    expect(view.text()).toContain('Next step');
    expect(view.text()).not.toContain('command failed');
    view.unmount();
  } finally {
    context.cleanup();
  }
});


test('the dialog localizes fields and omits run ID and time when the host did not provide them', async () => {
  const i18n = createFrontendI18n();
  i18n.global.locale.value = 'zh';
  const view = mount(NodeErrorDialog, {
    props: { error: { code: 'UNKNOWN_CODE', nodeType: 'AstroPhotoAggregate', nodeTitle: '汇总', exceptionType: 'StorageError' },
      onClose: vi.fn(), onExport: vi.fn() },
    global: { plugins: [i18n] },
  });
  expect(view.text()).toContain('错误码');
  expect(view.text()).toContain('未取得');
  expect(view.text()).toContain('说明');
  expect(view.text()).toContain('界面还没有这个错误的说明');
  expect(view.text()).toContain('技术详情');
  expect(view.text()).not.toContain('宿主运行 ID');
  expect(view.text()).not.toContain('发生时间');
  view.unmount();
});

test('bundle-specific error codes use the bundle dictionary in the node dialog', () => {
  const i18n = createFrontendI18n([sirilBundle]);
  const view = mount(NodeErrorDialog, {
    props: { error: { code: 'SIRIL_RUN_FAILED', nodeType: 'AstroPhotoSirilAutoStretch', nodeTitle: 'Auto stretch' },
      onClose: vi.fn(), onExport: vi.fn() },
    global: { plugins: [i18n] },
  });
  expect(view.text()).toContain('Siril processing failed.');
  view.unmount();
});

test('source failure offers copy and direct export', async () => {
  const exportLogs = vi.fn().mockResolvedValue(undefined);
  const i18n = createFrontendI18n();
  i18n.global.locale.value = 'zh';
  const view = mount(NodeErrorDialog, {
    props: { error: { code: 'SOURCE_NOT_FOUND', nodeType: 'AstroPhotoFileSource', nodeTitle: '导入文件',
      promptId: 'prompt-1', executionNodeId: '1' }, onClose: vi.fn(), onExport: exportLogs },
    global: { plugins: [i18n] },
  });
  try {
    expect(view.text()).toContain('复制排查信息');
    const button = view.findAll('button').find(item => item.text() === '下载日志');
    expect(button).toBeDefined();
    await button!.trigger('click');
    await vi.waitFor(() => expect(exportLogs).toHaveBeenCalledOnce());
    await vi.waitFor(() => expect(view.text()).toContain('诊断已下载。'));
  } finally {
    view.unmount();
  }
});
