import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { Inspector } from '../../src/node_components/preview/Inspector';
import { createFrontendI18n } from '../../src/i18n';

test('comparison splitters expose bounded keyboard resizing', async () => {
  const view = mount(Inspector, { attachTo: document.body,
    props: { title: 'Preview', analysis:'Measured', onClose: () => {} },
    global: { plugins: [createFrontendI18n()] } });
  const handle = page.getByRole('separator', { name: 'Adjust analysis and parameter panel heights' });
  await expect.element(handle).toBeVisible();
  (handle.element() as HTMLElement).focus();
  await userEvent.keyboard('{Home}');
  await expect.element(handle).toHaveAttribute('aria-valuenow', '15');
  await userEvent.keyboard('{End}');
  await expect.element(handle).toHaveAttribute('aria-valuenow', '75');
  await userEvent.keyboard('{ArrowUp}');
  await expect.element(handle).toHaveAttribute('aria-valuenow', '72');
  view.unmount();
});

test('the window opens large and resizes by dragging without persisting its size', async () => {
  localStorage.clear();
  await page.viewport(1280, 900);
  const view = mount(Inspector, { attachTo: document.body,
    props: { title: 'Preview', analysis: 'Measured', onClose: () => {} },
    global: { plugins: [createFrontendI18n()] } });
  const dialog = document.querySelector<HTMLDialogElement>('.ap-inspector')!;
  const startWidth = Number.parseFloat(dialog.style.width);
  const startHeight = Number.parseFloat(dialog.style.height);
  expect(dialog.textContent).toContain('Measured');

  const corner = dialog.querySelector<HTMLElement>('.ap-inspector-resize-se')!;
  corner.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, pointerId: 1, clientX: 10, clientY: 10 }));
  corner.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, button: 0, pointerId: 1, clientX: -90, clientY: -60 }));
  corner.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0, pointerId: 1 }));
  await nextTick();
  expect(Number.parseFloat(dialog.style.width)).toBeLessThan(startWidth);
  expect(Number.parseFloat(dialog.style.height)).toBeLessThan(startHeight);
  expect(localStorage.length).toBe(0);

  corner.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
  await nextTick();
  expect(Number.parseFloat(dialog.style.width)).toBeCloseTo(startWidth);

  expect(startWidth).toBeCloseTo(window.innerWidth * 0.96, -1);
  expect(startHeight).toBeCloseTo(window.innerHeight * 0.94, -1);
  expect(page.getByRole('button', { name: 'Maximize window' }).elements()).toHaveLength(0);
  view.unmount();
  localStorage.clear();
  await page.viewport(414, 896);
});

test('an untouched window follows the browser viewport', async () => {
  await page.viewport(1280, 900);
  const view = mount(Inspector, { attachTo: document.body,
    props: { title: 'Preview', onClose: () => {} },
    global: { plugins: [createFrontendI18n()] } });
  const dialog = document.querySelector<HTMLDialogElement>('.ap-inspector')!;
  await page.viewport(900, 700);
  window.dispatchEvent(new Event('resize'));
  await nextTick();
  expect(Number.parseFloat(dialog.style.width)).toBeCloseTo(900 * 0.96, -1);
  expect(Number.parseFloat(dialog.style.height)).toBeCloseTo(700 * 0.94, -1);
  view.unmount();
  await page.viewport(414, 896);
});

test('an empty analysis leaves the entire information panel to parameters', () => {
  const view = mount(Inspector,{attachTo:document.body,props:{title:'Preview',parameters:'Strength',onClose:()=>{}},
    global:{plugins:[createFrontendI18n()]}});
  expect(document.querySelector('.ap-inspector-info')?.textContent).toContain('Strength');
  expect(document.querySelector('.ap-inspector-splitter-y')).toBeNull();
  expect(document.querySelector('[id$="-analysis"]')).toBeNull();
  view.unmount();
});

test('buttons and wheel share the 5000% limit and the percentage restores native size', async () => {
  const view = mount(Inspector, { attachTo: document.body,
    props: { title: 'Preview', onClose: () => {} },
    global: { plugins: [createFrontendI18n()] } });
  try {
    const [minus, percent, plus] = document.querySelectorAll<HTMLButtonElement>('.ap-inspector-zoom-hud button');
    const images = document.querySelector('.ap-inspector-images')!;
    plus.click();
    await nextTick();
    expect(percent.textContent?.trim()).toBe('125%');
    for (let i = 0; i < 20; i++) plus.click();
    await nextTick();
    expect(percent.textContent?.trim()).toBe('5000%');
    minus.click();
    await nextTick();
    expect(percent.textContent?.trim()).toBe('4000%');
    for (let i = 0; i < 4; i++) images.dispatchEvent(new WheelEvent('wheel', { deltaY: -1 }));
    await nextTick();
    expect(percent.textContent?.trim()).toBe('5000%');
    percent.click();
    await nextTick();
    expect(percent.textContent?.trim()).toBe('100%');
    expect(percent.getAttribute('aria-pressed')).toBe('true');
  } finally { view.unmount(); }
});
