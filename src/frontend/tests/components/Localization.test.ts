import { expect, test } from 'vitest';
import enSidebar from '../../src/i18n/locales/en/sidebar.json';
import zhSidebar from '../../src/i18n/locales/zh/sidebar.json';
import enAssets from '../../src/i18n/locales/en/assets.json';
import zhAssets from '../../src/i18n/locales/zh/assets.json';
import enMcp from '../../src/i18n/locales/en/mcp.json';
import zhMcp from '../../src/i18n/locales/zh/mcp.json';
import enCommon from '../../../../locales/en/main.json';
import zhCommon from '../../../../locales/zh/main.json';
import enSiril from '../../../astrophoto_software/siril/frontend/locales/en/siril.json';
import zhSiril from '../../../astrophoto_software/siril/frontend/locales/zh/siril.json';
import { catalogProblems, coverageProblems, messageLeaves, sourceKeys } from '../../src/i18n/check';
import { createFrontendI18n } from '../../src/i18n';
import { errorText } from '../../src/i18n/errorText';
import { sirilBundle } from '../../../astrophoto_software/siril/frontend';

// Supplement to CASE-07/10-A: the migration moved the sidebar dictionary into
// frontend/src and the Siril dictionary into the bundle. The rules live in
// src/i18n/check.ts, which the build runs as well, so a missing Chinese entry
// fails the build instead of shipping as a raw key.
test('07: the dictionaries stay in step in both languages', () => {
  expect(messageLeaves(enSidebar).size).toBeGreaterThan(300);
  expect([
    ...catalogProblems({ name: 'sidebar', en: enSidebar, zh: zhSidebar }),
    ...catalogProblems({ name: 'assets', en: enAssets, zh: zhAssets }),
    ...catalogProblems({ name: 'mcp', en: enMcp, zh: zhMcp }),
    ...catalogProblems({ name: 'siril', en: enSiril, zh: zhSiril }),
    ...catalogProblems({ name: 'main', en: enCommon, zh: zhCommon }),
  ]).toEqual([]);
});

test('07: the shipped bundle messages merge into both interface locales', () => {
  const i18n = createFrontendI18n([sirilBundle]);
  const en = messageLeaves({ siril: enSiril });
  const zh = messageLeaves({ siril: zhSiril });
  const key = 'siril.purpose';
  expect(en.has(key) && zh.has(key)).toBe(true);
  i18n.global.locale.value = 'en';
  expect(i18n.global.t(key)).toBe(en.get(key));
  expect(i18n.global.t('nav.assets')).toBe(messageLeaves(enSidebar).get('nav.assets'));
  i18n.global.locale.value = 'zh';
  expect(i18n.global.t(key)).toBe(zh.get(key));
  expect(i18n.global.t('nav.assets')).toBe(messageLeaves(zhSidebar).get('nav.assets'));
});

test('07: every literal t() key in the public sources resolves in both locales', () => {
  // Vite exposes the public sources as raw text; bundle sources live outside the
  // frontend root, so a public file that starts using bundle keys fails here.
  const sources = import.meta.glob('/src/**/*.{ts,tsx,vue}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
  expect(Object.keys(sources).length).toBeGreaterThan(30);
  const en = new Map([...messageLeaves(enSidebar), ...messageLeaves(enAssets), ...messageLeaves(enMcp)]);
  const zh = new Map([...messageLeaves(zhSidebar), ...messageLeaves(zhAssets), ...messageLeaves(zhMcp)]);
  const used = new Set<string>();
  for (const [path, source] of Object.entries(sources))
    if (!path.includes('/vendor/'))
      for (const key of sourceKeys(source)) used.add(key);
  expect(used.size).toBeGreaterThan(100);
  expect(coverageProblems(en, zh, used)).toEqual([]);
});

test('07: error summaries resolve stable codes and fall back on the available facts', () => {
  const i18n = createFrontendI18n();
  const t = i18n.global.t as (key: string, values?: Record<string, unknown>, fallback?: string) => string;
  const unregistered = (dictionary: typeof zhSidebar) => dictionary.errors.unregistered
    .replace('{stage}', dictionary.errors.factMissing).replace('{reason}', dictionary.errors.factMissing);
  i18n.global.locale.value = 'zh';
  expect(errorText(t, { code: 'http', status: 403 })).toBe(zhSidebar.errors.http.replace('{status}', '403'));
  expect(errorText(t, 'NOT_A_CODE')).toBe(unregistered(zhSidebar));
  expect(errorText(t, null)).toBe(zhSidebar.errors.noEvidence.replace('{stage}', zhSidebar.errors.factMissing));
  expect(errorText(t, { code: 'unexpected' })).toBe(zhSidebar.errors.unexpected);
  i18n.global.locale.value = 'en';
  expect(errorText(t, { code: 'http', status: 500 })).toBe(enSidebar.errors.http.replace('{status}', '500'));
  expect(errorText(t, 'NOT_A_CODE')).toBe(unregistered(enSidebar));
});
