import { mount } from '@vue/test-utils';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { Inspector } from '../../../extension/node_components/frontend/preview/Inspector';
import { createFrontendI18n } from '../../src/i18n';

test('comparison splitters expose bounded keyboard resizing', async () => {
  const view = mount(Inspector, { attachTo: document.body,
    props: { title: 'Preview', onClose: () => {} },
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
