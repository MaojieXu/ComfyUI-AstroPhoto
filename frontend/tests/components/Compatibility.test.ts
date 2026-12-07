import { mount } from '@vue/test-utils';
import { expect, test } from 'vitest';
import { CompatibilitySection } from '../../src/features/sidebar/CompatibilitySection';
import { createFrontendI18n } from '../../src/i18n';

test('shows exact verified ranges and keeps an unknown version unverified rather than incompatible', () => {
  const wrapper = mount(CompatibilitySection, {
    props: { compatibility: { state: 'unverified', components: [
      { component: 'backend', label: 'ComfyUI', detected: '0.46.0', supported: true, state: 'supported', range: '=0.46.0' },
      { component: 'frontend', label: 'Frontend', detected: null, supported: false, state: 'unverified', range: '=1.59.6' },
      { component: 'siril', label: 'Siril', detected: null, supported: false, state: 'unavailable', range: '1.4.5' },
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
