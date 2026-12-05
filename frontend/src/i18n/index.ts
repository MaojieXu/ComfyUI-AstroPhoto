import { createI18n } from 'vue-i18n';
import enWidget from '../../../locales/en/main.json';
import zhWidget from '../../../locales/zh/main.json';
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

export function createFrontendI18n(bundles: readonly FrontendBundle[] = []) {
  return createI18n({
    legacy: false,
    locale: 'en',
    fallbackLocale: 'en',
    messages: {
      en: Object.assign({}, enWidget, enSidebar, enAssets, enMcp, ...bundles.map(bundle => bundle.messages.en)),
      zh: Object.assign({}, zhWidget, zhSidebar, zhAssets, zhMcp, ...bundles.map(bundle => bundle.messages.zh)),
    },
  });
}
