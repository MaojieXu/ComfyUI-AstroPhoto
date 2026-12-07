import { useI18n } from 'vue-i18n';

export type Translate = (key: string, values?: Record<string, unknown>, fallback?: string) => string;

/** Resolve a stable error code through the single user-facing error dictionary. */
export function errorText(t: Translate, code: string | null | undefined, values?: Record<string, unknown>): string {
  const key = `errors.${code || 'unknown'}`;
  const text = t(key, values || {}, t('errors.unknown'));
  return text === key ? t('errors.unknown') : text;
}

export function useErrorText() {
  const { t } = useI18n();
  return (code: string | null | undefined, values?: Record<string, unknown>) => errorText(t, code, values);
}
