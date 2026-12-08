import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { NodePreview } from '../../../extension/node_components/frontend/preview/NodePreview';
import { createFrontendI18n } from '../../src/i18n';

test('shows a labelled cancel action only while the preview is running', async () => {
  const cancel = vi.fn();
  const wrapper = mount(NodePreview, { props: {
    expanded: false, status: 'Generating preview…', onToggle: () => {}, onCompare: () => {}, onCancel: cancel,
  }, global: { plugins: [createFrontendI18n()] } });
  const button = wrapper.get('.ap-node-cancel');
  expect(button.attributes('aria-label')).toBe('Cancel preview');
  expect(button.text()).toContain('Cancel preview');
  await button.trigger('click');
  expect(cancel).toHaveBeenCalledOnce();
  wrapper.unmount();
});

test('disables the action and reports cancelling while the request is pending', () => {
  const wrapper = mount(NodePreview, { props: {
    expanded: false, status: 'Generating preview…', onToggle: () => {}, onCompare: () => {},
    onCancel: () => {}, cancelling: true,
  }, global: { plugins: [createFrontendI18n()] } });
  const button = wrapper.get('.ap-node-cancel');
  expect(button.attributes('disabled')).toBeDefined();
  expect(button.text()).toContain('Cancelling preview');
  wrapper.unmount();
});
