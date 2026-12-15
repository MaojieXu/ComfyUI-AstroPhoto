import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { ref } from 'vue';
import { GeometryEditor } from '../../src/node_components/selectors';
import { mountOptions } from '../host';

function editor(type: string, id: string, value: number[][] | number[]) {
  const write = vi.fn();
  const selected = { index: 0 };
  const view = mount(GeometryEditor, { ...mountOptions(), props: {
    field: { type, id, display_name: id }, selected, size: [100, 100], src: '',
    model: { tick: ref(0), read: () => value, write },
  } });
  const svg = view.element as SVGSVGElement;
  svg.style.cssText = 'width:400px;height:400px';
  vi.spyOn(svg, 'setPointerCapture').mockImplementation(() => {});
  function send(event: string, x: number, y: number, target: Element = svg) {
    const p = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM()!);
    target.dispatchEvent(new PointerEvent(event, { bubbles: true, pointerId: 1, clientX: p.x, clientY: p.y }));
  }
  return { view, send, write, selected };
}

test('selecting a sample never moves it, a drag writes once relative to grab, Escape cancels', () => {
  const { view, send, write, selected } = editor('Points', 'sample_points', [[2, 2], [50, 50]]);
  try {
    const marker = view.get('[data-handle="1"]').element;
    send('pointerdown', 51, 51, marker);
    send('pointerup', 51, 51);
    expect(selected.index).toBe(1);
    expect(write).not.toHaveBeenCalled();
    send('pointerdown', 51, 51, marker);
    send('pointermove', 62, 63);
    view.element.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    send('pointerup', 62, 63);
    expect(write).not.toHaveBeenCalled();
    send('pointerdown', 51, 51, marker);
    send('pointermove', 55, 60);
    send('pointerup', 61, 71);
    expect(write).toHaveBeenCalledExactlyOnceWith('sample_points', [[2, 2], [60, 70]]);
  } finally { view.unmount(); }
});

test.each(['area', 'background_reference'])('the same rectangle is bound to %s in original pixels', id => {
  const { view, send, write } = editor('Rect', id, []);
  try {
    send('pointerdown', 80, 60);
    send('pointermove', 20, 10);
    send('pointercancel', 20, 10);
    send('pointerup', 20, 10);
    expect(write).not.toHaveBeenCalled();
    send('pointerdown', 80, 60);
    send('pointerup', 20, 10);
    expect(write).toHaveBeenCalledExactlyOnceWith(id, [20, 10, 60, 50]);
  } finally { view.unmount(); }
});

test('automatic sampling starts empty and commits a single point in original coordinates', () => {
  const { view, send, write } = editor('Points', 'sample_points', []);
  try {
    expect(write).not.toHaveBeenCalled();
    send('pointerdown', 17, 42);
    send('pointerup', 17, 42);
    expect(write).toHaveBeenCalledExactlyOnceWith('sample_points', [[17, 42]]);
  } finally { view.unmount(); }
});
