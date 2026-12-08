import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { createI18n } from 'vue-i18n';
import { describe, expect, it, vi } from 'vitest';
import { ImagePreview } from '../../../extension/node_components/frontend/ImagePreview';
import { PointSelect } from '../../../extension/node_components/frontend/PointSelect';
import { RectangleSelect } from '../../../extension/node_components/frontend/RectangleSelect';
import { mountNodeWidgets, outputPreviewUrl } from '../../../extension/node_components/frontend/mountNodeWidgets';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

const i18n = createI18n({ legacy: false, locale: 'en', messages: { en: {
  nodePreview: { preview: 'Preview' },
  nodeComponents: { rectangle: 'Select region', point: 'Select point' },
} } });
const image = { width: 800, height: 400 };

describe('shared node components', () => {
  it('displays the temporary image received from a declared output', () => {
    const host = { api: { apiURL: (route: string) => '/proxy/api' + route } } as ComfyApp;
    const src = outputPreviewUrl(host, {
      astrophoto_preview_images: [{ filename: 'average.png', subfolder: '', type: 'temp' }],
    });
    const view = mount(ImagePreview, { props: { src }, global: { plugins: [i18n] } });
    expect(view.get('img').attributes('src')).toBe('/proxy/api/view?filename=average.png&subfolder=&type=temp');
    view.unmount();
  });

  it('mounts a declared preview and consumes the node execution reply', async () => {
    const element = document.createElement('div');
    const widget = { element, name: 'preview', serialize: true, onRemove: () => undefined };
    const original = vi.fn();
    const node = { addDOMWidget: vi.fn((_name, _type, content: HTMLElement) => {
      widget.element = content;
      return { ...widget, node };
    }), onExecuted: original };
    const host = { ...app, api: { ...app.api, apiURL: (route: string) => '/api' + route } } as unknown as ComfyApp;
    mountNodeWidgets(host, node as unknown as Parameters<typeof mountNodeWidgets>[1], {
      node_type: 'AstroPhotoAverageImages', mode: 'output', port: 'image', point: null, rectangle: null,
    });
    const output = { astrophoto_preview_images: [{ filename: 'average.png', subfolder: '', type: 'temp' }] };
    node.onExecuted(output);
    await nextTick();
    expect(original).toHaveBeenCalledWith(output);
    expect(widget.element.querySelector('img')?.getAttribute('src')).toContain('/api/view?filename=average.png');
    node.addDOMWidget.mock.results[0].value.onRemove();
    expect(node.onExecuted).toBe(original);
  });

  it('writes point and rectangle selections in original pixels', async () => {
    const onPoint = vi.fn();
    const point = mount(PointSelect, { props: { image, onSelect: onPoint }, global: { plugins: [i18n] } });
    Object.defineProperty(point.element, 'getBoundingClientRect', { value: () => new DOMRect(10, 20, 200, 100) });
    point.element.dispatchEvent(new PointerEvent('pointerup', { button: 0, clientX: 60, clientY: 45 }));
    expect(onPoint).toHaveBeenCalledWith({ x: 200, y: 100 });
    point.unmount();

    const onRectangle = vi.fn();
    const rectangle = mount(RectangleSelect, { props: { image, onSelect: onRectangle }, global: { plugins: [i18n] } });
    Object.defineProperty(rectangle.element, 'getBoundingClientRect', { value: () => new DOMRect(10, 20, 200, 100) });
    Object.defineProperty(rectangle.element, 'setPointerCapture', { value: () => undefined });
    const pointer = { pointerId: 1, button: 0 };
    rectangle.element.dispatchEvent(new PointerEvent('pointerdown', { ...pointer, clientX: 60, clientY: 45 }));
    rectangle.element.dispatchEvent(new PointerEvent('pointerup', { ...pointer, clientX: 110, clientY: 70 }));
    expect(onRectangle).toHaveBeenCalledWith({ x: 200, y: 100, width: 200, height: 100 });
    rectangle.unmount();
  });
});
