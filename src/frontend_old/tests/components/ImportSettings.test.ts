import { bindImportReceipts } from '../../src/host/importReceipts';
import { describe, expect, it, vi } from 'vitest';
import { registerFileWidgets } from '../../src/node_components/fileWidgets';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

type Extension = Parameters<ComfyApp['registerExtension']>[0];
type Node = Parameters<NonNullable<Extension['nodeCreated']>>[0];

function settingsWidget() {
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const graph = {};
  const host = { ...app, extensionManager:{...app.extensionManager,workflow:{activeWorkflow:{}}}, registerExtension, rootGraphOrUndefined: graph } as unknown as ComfyApp;
  registerFileWidgets(host);
  const widgets = registerExtension.mock.calls.map(([value]) => value)
    .find(value => value.name === 'AstroPhoto.ScientificNodes')!.getCustomWidgets!() as Record<
      string, (node: Node, name: string) => { widget: { value: unknown; element: HTMLElement; onRemove?: () => void; setValue?: (value: unknown) => void } }>;
  const node = {
    id: 1, comfyClass: 'AstroPhotoCollectResult', graph,
    widgets: [] as { name: string; value: unknown }[], inputs: [],
    size: [320, 200], computeSize: () => [320, 200], setSize: vi.fn(),
    getInputLink: () => null, getInputNode: () => null,
    addDOMWidget: vi.fn((name: string, _type: string, target: HTMLElement, options: Record<string, unknown>) => {
      // The host keeps the widget value behind getValue/setValue; mirror that so tests can read it.
      const widget = {
        ...options, name, element: target, node,
        get value() { return (options.getValue as () => unknown)(); },
        set value(next: unknown) { (options.setValue as ((value: unknown) => void) | undefined)?.(next); },
      };
      node.widgets.push(widget as unknown as { name: string; value: unknown });
      return widget;
    }),
  };
  return { host,node, create: () => widgets.ASTRO_IMPORT_CATALOG(node as unknown as Node, 'catalog') };
}

describe('collect node import settings', () => {
  it('starts with the image result default and follows the saved widget value', async () => {
    const { create } = settingsWidget();
    const { widget } = create();
    const element = widget.element;
    expect(JSON.parse(String(widget.value))).toEqual({ catalog: { kind: 'image_result', name: '' } });
    await vi.waitFor(() => expect(element.textContent).toContain('Image Result'));
    expect(element.textContent).toContain('Not set');

    widget.setValue!('{"catalog":{"kind":"subframe_collection","name":"M42 lights","frame_type":"light"}}');
    await vi.waitFor(() => expect(element.textContent).toContain('M42 lights'));
    expect(element.textContent).toContain('Subframe Group');
  });

  it('offers only Master Frame and Image Result when choosing an import type', async () => {
    const { create } = settingsWidget();
    const { widget } = create();
    const element = widget.element;
    await vi.waitFor(() => expect(element.textContent).toContain('Edit import settings'));
    const button = [...element.querySelectorAll('button')]
      .find(item => item.textContent?.includes('Edit import settings'));
    button!.click();
    await vi.waitFor(() => {
      const labels = [...document.querySelectorAll('.ap-import-dialog button.ap-import-kind .ap-import-kind-text > span')]
        .map(label => label.textContent?.trim());
      expect(labels).toEqual(['Master Frame', 'Image Result']);
    });
    expect(JSON.parse(String(widget.value)).catalog.kind).toBe('image_result');
  });
});

it.each(['missing', 'invalid', 'multiple'])('a %s receipt clears the previous task and never triggers resubmission', async kind => {
  const {host,create}=settingsWidget();
  const {widget}=create();
  const events=new EventTarget();
  const queuePrompt=vi.fn();
  host.api=Object.assign(events,{queuePrompt});
  host.graphToPrompt=async()=>({output:{'1':{class_type:'AstroPhotoCollectResult',inputs:{catalog:JSON.stringify({catalog:{name:'image',kind:'image_result'}})}}}});
  bindImportReceipts(host);
  const submit=async(prompt_id:string)=>{
    queuePrompt.mockResolvedValueOnce({prompt_id});
    await host.api.queuePrompt(0,await host.graphToPrompt());
  };
  const operation = 'abcdef12-3456-4789-abcd-123456789abc';
  const send = (event: string, prompt: string, ids?: string[]) =>
    events.dispatchEvent(new CustomEvent(event, { detail: event==='executing'?'1':{ node: '1', prompt_id: prompt,
      output: { astrophoto_import_task: ids } } }));
  try {
    app.api.fetchApi.mockClear();
    await submit('first');
    send('execution_start', 'first');
    send('executing', 'first');
    send('executed', 'first', [operation]);
    await vi.waitFor(() => expect(widget.element.textContent).toContain('IMP-ABCDEF12'));
    send('execution_success','first');
    await submit('next');
    send('execution_start', 'next');
    send('executing', 'next');
    send('executed', 'first', [operation]);
    if (kind !== 'missing') send('executed', 'next', kind === 'invalid' ? ['bad'] : [operation, operation]);
    send('execution_success', 'next');
    await vi.waitFor(() => expect(widget.element.textContent).toContain('Result unconfirmed'));
    expect(widget.element.textContent).not.toContain('IMP-');
    expect(app.api.fetchApi).not.toHaveBeenCalled();
  } finally {
    widget.onRemove?.();
  }
});
