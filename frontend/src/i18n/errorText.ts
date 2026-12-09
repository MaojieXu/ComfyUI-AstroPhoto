import { useI18n } from 'vue-i18n';

export type Translate = (key: string, values?: Record<string, unknown>, fallback?: string) => string;

export type CodedError = {
  code?: string | null;
  status?: number;
  stage?: string;
  reasonCode?: string;
};

/**
 * Resolve a stable error code through the single user-facing error dictionary.
 *
 * A code without a dictionary entry falls back to the facts the failure already
 * carries (stage and reason) or to the missing evidence, never to an
 * "unknown error" placeholder.
 */
export function errorText(t: Translate, source: string | CodedError | null | undefined, values?: Record<string, unknown>): string {
  const error: CodedError = typeof source === 'object' && source !== null ? source : { code: source };
  const translate = (key: string, params: Record<string, unknown>) => {
    const text = t(key, params, key);
    return text === key ? undefined : text;
  };
  const code = typeof error.code === 'string' && error.code ? error.code : null;
  const facts = {
    stage: error.stage || t('errors.factMissing'),
    reason: error.reasonCode || t('errors.factMissing'),
  };
  if (code) {
    const known = translate(`errors.${code}`, { status: error.status, ...values });
    if (known !== undefined) return known;
    return translate('errors.unregistered', { ...facts, ...values }) ?? code;
  }
  return translate('errors.noEvidence', { ...facts, ...values }) ?? t('errors.factMissing');
}

export function useErrorText() {
  const { t } = useI18n();
  return (code: string | CodedError | null | undefined, values?: Record<string, unknown>) => errorText(t, code, values);
}
