import { createI18n } from 'vue-i18n'
import en from './locales/en.json'
import zh from './locales/zh.json'

export function normalizeLocale(value: unknown) {
  return typeof value === 'string' && /^zh(?:-|_|$)/i.test(value) ? 'zh' : 'en'
}

const messages = { en, zh }

export function sidebarLabel(locale: unknown) {
  return messages[normalizeLocale(locale)].tab
}

export function createFrontendI18n(locale: unknown) {
  return createI18n({ legacy: false, locale: normalizeLocale(locale), messages })
}
