import { useI18n } from 'vue-i18n';

export type Translate = (key: string, values?: Record<string, unknown>, fallback?: string) => string;

type CodedError = { code: string | null | undefined; status?: number };

/** Resolve a stable error code through the single user-facing error dictionary. */
export function errorText(t: Translate, source: string | CodedError | null | undefined, values?: Record<string, unknown>): string {
  const code = typeof source === 'object' && source !== null ? source.code : source;
  const merged = typeof source === 'object' && source !== null && source.status !== undefined
    ? { status: source.status, ...values } : values;
  const key = `errors.${code || 'unknown'}`;
  const text = t(key, merged || {}, t('errors.unknown'));
  return text === key ? t('errors.unknown') : text;
}

export function useErrorText() {
  const { t } = useI18n();
  return (code: string | null | undefined, values?: Record<string, unknown>) => errorText(t, code, values);
}
