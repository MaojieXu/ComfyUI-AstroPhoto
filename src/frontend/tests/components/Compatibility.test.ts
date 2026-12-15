import { mount } from '@vue/test-utils';
import { expect, test } from 'vitest';
import { CompatibilitySection } from '../../src/features/sidebar/CompatibilitySection';
import { createFrontendI18n } from '../../src/i18n';
import zhSidebar from '../../src/i18n/locales/zh/sidebar.json';

test('shows exact verified ranges and keeps an unknown version unverified rather than incompatible', () => {
  const wrapper = mount(CompatibilitySection, {
    props: { compatibility: { state: 'unverified', components: [
      { component: 'backend', label: 'ComfyUI', detected: '0.46.0', supported: true, state: 'supported', range: '=0.46.0' },
      { component: 'frontend', label: 'Frontend', detected: null, supported: false, state: 'unverified', range: '=1.59.6' },
      { component: 'optional', label: 'Optional', detected: null, supported: false, state: 'unavailable', range: '1.0.0' },
    ] } },
    global: { plugins: [createFrontendI18n()] },
  });
  const text = wrapper.text();
  expect(text).toContain('Version compatibility');
  expect(text).toContain('Unverified');
  expect(text).toContain('=0.46.0');
  expect(text).toContain('Not configured');
  expect(text).toContain('AstroPhoto cannot identify this version');
  expect(text).not.toContain('incompatible');
});

test('localizes the component names and separates out-of-range from unverified', async () => {
  const compatibility = { state: 'unsupported', components: [
    { component: 'backend', label: 'ComfyUI', detected: '0.45.0', supported: false, state: 'unsupported', range: '=0.46.0' },
    { component: 'frontend', label: 'Frontend', detected: '1.50.0', supported: false, state: 'unsupported', range: '=1.59.6' },
    { component: 'optional', label: 'Optional', detected: null, supported: false, state: 'unverified', range: '1.0.0' },
  ] };
  const i18n = createFrontendI18n();
  const wrapper = mount(CompatibilitySection, { props: { compatibility }, global: { plugins: [i18n] } });
  expect(wrapper.text()).toContain('Frontend');
  i18n.global.locale.value = 'zh';
  await wrapper.vm.$nextTick();
  expect(wrapper.text()).toContain(zhSidebar.compatibility.component.frontend);
  expect(wrapper.text()).not.toContain('Frontend');
  const rows = wrapper.findAll('dd').map(row => row.text());
  expect(rows[0]).toContain(zhSidebar.compatibility.unsupported);
  expect(rows[2]).toContain(zhSidebar.compatibility.unverified);
  expect(zhSidebar.compatibility.unsupported).not.toBe(zhSidebar.compatibility.unverified);
});
