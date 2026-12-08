import { expect, test } from 'vitest';
import enSidebar from '../../src/i18n/locales/en/sidebar.json';
import zhSidebar from '../../src/i18n/locales/zh/sidebar.json';
import enAssets from '../../src/i18n/locales/en/assets.json';
import zhAssets from '../../src/i18n/locales/zh/assets.json';
import enMcp from '../../src/i18n/locales/en/mcp.json';
import zhMcp from '../../src/i18n/locales/zh/mcp.json';
import enCommon from '../../../locales/en/main.json';
import zhCommon from '../../../locales/zh/main.json';
import enSiril from '../../../extension/siril/frontend/locales/en/siril.json';
import zhSiril from '../../../extension/siril/frontend/locales/zh/siril.json';
import { createFrontendI18n } from '../../src/i18n';
import { errorText } from '../../src/i18n/errorText';
import { sirilBundle } from '../../../extension/siril/frontend';

// Supplement to CASE-07/10-A: the migration moved the sidebar dictionary into
// frontend/src and the Siril dictionary into the bundle. Only the drawing
// dictionary had a parity test, so a missing Chinese entry could ship as a raw
// key or an English fallback while the interface still looked "translated".

type Catalog = Record<string, unknown>;

function leaves(value: Catalog): Map<string, string> {
  const result = new Map<string, string>();
  const walk = (entry: Catalog, prefix: string) => {
    for (const [key, nested] of Object.entries(entry)) {
      if (nested && typeof nested === 'object' && !Array.isArray(nested))
        walk(nested as Catalog, `${prefix}${key}.`);
      else result.set(`${prefix}${key}`, String(nested));
    }
  };
  walk(value, '');
  return result;
}

const PLACEHOLDER = /\{(\w+)\}/g;

function placeholders(value: string) {
  return [...value.matchAll(PLACEHOLDER)].map(match => match[1]).sort().join(',');
}

function parity(name: string, en: Catalog, zh: Catalog) {
  const english = leaves(en);
  const chinese = leaves(zh);
  expect({
    missing: [...english.keys()].filter(key => !chinese.has(key)),
    extra: [...chinese.keys()].filter(key => !english.has(key)),
    empty: [...chinese.entries()].filter(([, value]) => !value.trim()).map(([key]) => key),
    blankEnglish: [...english.entries()].filter(([, value]) => !value.trim()).map(([key]) => key),
    placeholders: [...english.entries()].filter(([key, value]) => chinese.has(key) && placeholders(value) !== placeholders(chinese.get(key)!))
      .map(([key]) => `${name}.${key}`),
  }).toEqual({ missing: [], extra: [], empty: [], blankEnglish: [], placeholders: [] });
  return english;
}

test('07: the sidebar, assets and Siril dictionaries keep identical Chinese keys', () => {
  const sidebar = parity('sidebar', enSidebar, zhSidebar);
  expect(sidebar.size).toBeGreaterThan(300);
  parity('assets', enAssets, zhAssets);
  parity('mcp', enMcp, zhMcp);
  parity('siril', enSiril, zhSiril);
});

test('07: the shipped bundle messages merge into both interface locales', () => {
  const i18n = createFrontendI18n([sirilBundle]);
  const en = leaves({ siril: enSiril });
  const zh = leaves({ siril: zhSiril });
  const key = 'siril.purpose';
  expect(en.has(key) && zh.has(key)).toBe(true);
  i18n.global.locale.value = 'en';
  expect(i18n.global.t(key)).toBe(en.get(key));
  expect(i18n.global.t('nav.assets')).toBe(leaves(enSidebar).get('nav.assets'));
  i18n.global.locale.value = 'zh';
  expect(i18n.global.t(key)).toBe(zh.get(key));
  expect(i18n.global.t('nav.assets')).toBe(leaves(zhSidebar).get('nav.assets'));
});

test('07: every literal t() key in the public sources resolves in both locales', () => {
  // Vite exposes the public sources as raw text; bundle sources live outside the
  // frontend root, so a public file that starts using bundle keys fails here.
  const sources = import.meta.glob('/src/**/*.{ts,tsx,vue}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
  expect(Object.keys(sources).length).toBeGreaterThan(30);
  const en = new Map([...leaves(enCommon), ...leaves(enSidebar), ...leaves(enAssets), ...leaves(enMcp)]);
  const zh = new Map([...leaves(zhCommon), ...leaves(zhSidebar), ...leaves(zhAssets), ...leaves(zhMcp)]);
  const used = new Set<string>();
  for (const [path, source] of Object.entries(sources))
    if (!path.includes('/vendor/'))
      for (const match of source.matchAll(/\bt\(\s*['"]([\w.]+)['"](?=\s*[,)])/g)) used.add(match[1]);
  expect(used.size).toBeGreaterThan(100);
  const missing = [...used].filter(key => !en.has(key)).sort();
  const untranslated = [...used].filter(key => !zh.has(key)).sort();
  expect({ missing, untranslated }).toEqual({ missing: [], untranslated: [] });
});

// Technical abbreviations are the only values both dictionaries may share; anything
// else means one side was shipped untranslated.
const SHARED_VALUES = new Set([
  '1/2', '1/4', '1/8', '1/16', 'APASS', 'B', 'CFA', 'ComfyUI', 'Drizzle', 'FWHM', 'G', 'Gaia', 'Hα', 'ISO', 'L',
  'Lanczos2', 'Lanczos3', 'Lanczos4', 'NOMAD', 'OIII', 'R', 'RBF', 'Rec. 2020', 'SII', 'Siril', 'Turbo',
  'k-MAD', 'sRGB', '{scope} · {name}',
]);

test('07: dictionaries share values only for technical abbreviations', () => {
  const catalogs: [string, Catalog, Catalog][] = [
    ['sidebar', enSidebar, zhSidebar], ['assets', enAssets, zhAssets], ['mcp', enMcp, zhMcp],
    ['siril', enSiril, zhSiril], ['main', enCommon, zhCommon],
  ];
  const shared: string[] = [];
  for (const [name, en, zh] of catalogs) {
    const chinese = leaves(zh);
    for (const [key, value] of leaves(en))
      if (chinese.get(key) === value && value.trim() && !SHARED_VALUES.has(value)) shared.push(`${name}.${key}=${value}`);
  }
  expect(shared).toEqual([]);
});

test('07: error summaries resolve stable codes, keep the HTTP status and fall back once', () => {
  const i18n = createFrontendI18n();
  const t = i18n.global.t as (key: string, values?: Record<string, unknown>, fallback?: string) => string;
  i18n.global.locale.value = 'zh';
  expect(errorText(t, { code: 'http', status: 403 })).toBe(zhSidebar.errors.http.replace('{status}', '403'));
  expect(errorText(t, 'NOT_A_CODE')).toBe(zhSidebar.errors.unknown);
  expect(errorText(t, null)).toBe(zhSidebar.errors.unknown);
  i18n.global.locale.value = 'en';
  expect(errorText(t, { code: 'http', status: 500 })).toBe(enSidebar.errors.http.replace('{status}', '500'));
  expect(errorText(t, 'NOT_A_CODE')).toBe(enSidebar.errors.unknown);
});
