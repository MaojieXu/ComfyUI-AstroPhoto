import { createI18n, type LocaleMessageValue } from 'vue-i18n';
import enSidebar from './locales/en/sidebar.json';
import zhSidebar from './locales/zh/sidebar.json';
import enAssets from './locales/en/assets.json';
import zhAssets from './locales/zh/assets.json';
import enMcp from './locales/en/mcp.json';
import zhMcp from './locales/zh/mcp.json';
import type { FrontendBundle } from '../bundles/types';

export function normalizeLocale(value: unknown): 'en' | 'zh' {
  return typeof value === 'string' && /^zh(?:-|_|$)/i.test(value) ? 'zh' : 'en';
}

function mergeMessages(...sets: Record<string, unknown>[]) {
  const result: Record<string, unknown> = {};
  for (const set of sets) for (const [key, value] of Object.entries(set)) {
    if (value === undefined) continue;
    result[key] = key === 'errors' && value && typeof value === 'object'
      ? { ...(typeof result[key] === 'object' ? result[key] : {}), ...(value as object) } : value;
  }
  return result;
}

export function createFrontendI18n(bundles: readonly FrontendBundle[] = []) {
  return createI18n({
    legacy: false,
    locale: 'en',
    fallbackLocale: 'en',
    messages: {
      en: mergeMessages(enSidebar, enAssets, enMcp, ...bundles.map(bundle => bundle.messages.en)) as Record<string, LocaleMessageValue>,
      zh: mergeMessages(zhSidebar, zhAssets, zhMcp, ...bundles.map(bundle => bundle.messages.zh)) as Record<string, LocaleMessageValue>,
    },
  });
}
