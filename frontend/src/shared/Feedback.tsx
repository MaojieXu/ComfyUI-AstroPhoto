import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import { ApiError } from '../api/client';
import { errorText } from '../i18n/errorText';
import { useIssueNotice } from './IssueNotice';

type Props = { error: unknown; retry?: () => void; notify?: boolean; title?: string; detailsFirst?: boolean; logOnly?: boolean };

export const Feedback = defineComponent((props: Props) => {
  const { t } = useI18n();
  useIssueNotice(() => {
    if (!props.error || props.notify === false) return;
    const error = props.error instanceof ApiError ? props.error : undefined;
    const title = props.title ?? errorText(t, error ?? null);
    const details = error ? [
      errorText(t, error),
      ...(error.code ? [error.code] : []),
      ...(error.stage ? [`${t('diagnostics.stage')}: ${error.stage}`] : []),
      ...(error.reasonCode ? [`${t('diagnostics.reasonCode')}: ${error.reasonCode}`] : []),
      ...(error.requestId ? [`${t('diagnostics.requestId')}: ${error.requestId}`] : []),
    ] : undefined;
    return { title, code: error?.code, retry: props.retry, details, detailsFirst: props.detailsFirst,
      requestId: error?.requestId, stage: error?.stage, reasonCode: error?.reasonCode, logOnly: props.logOnly };
  });
  return () => null;
}, { props: ['error', 'retry', 'notify', 'title', 'detailsFirst', 'logOnly'] });
