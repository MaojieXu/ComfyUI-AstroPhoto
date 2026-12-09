import { describe, expect, it, vi } from 'vitest';
import { registerFileWidgets } from '../../src/node_components/fileWidgets';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

type Extension = Parameters<ComfyApp['registerExtension']>[0];
type Node = Parameters<NonNullable<Extension['nodeCreated']>>[0];

function settingsWidget() {
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, registerExtension } as unknown as ComfyApp;
  registerFileWidgets(host);
  const widgets = registerExtension.mock.calls.map(([value]) => value)
    .find(value => value.name === 'AstroPhoto.ScientificNodes')!.getCustomWidgets!() as Record<
      string, (node: Node, name: string) => { widget: { value: unknown; element: HTMLElement; setValue?: (value: unknown) => void } }>;
  const node = {
    id: 1, comfyClass: 'AstroPhotoCollectResult', graph: null,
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
  return { node, create: () => widgets.ASTRO_IMPORT_CATALOG(node as unknown as Node, 'catalog') };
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

  it('opens the import form with every catalog type', async () => {
    const { create } = settingsWidget();
    const { widget } = create();
    const element = widget.element;
    await vi.waitFor(() => expect(element.textContent).toContain('Edit import settings'));
    const button = [...element.querySelectorAll('button')]
      .find(item => item.textContent?.includes('Edit import settings'));
    button!.click();
    await vi.waitFor(() => expect(document.querySelector('.ap-import-dialog')).not.toBeNull());
    const dialog = document.querySelector('.ap-import-dialog')!.textContent ?? '';
    for (const label of ['Subframe Group', 'Video', 'Master Frame', 'Image Result', 'Apply']) {
      expect(dialog).toContain(label);
    }
    expect(JSON.parse(String(widget.value)).catalog.kind).toBe('image_result');
  });
});
