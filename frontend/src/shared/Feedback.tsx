import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import { ApiError } from '../api/client';
import { useIssueNotice } from './IssueNotice';

type Props = { error: unknown; retry?: () => void; notify?: boolean; title?: string };

export const Feedback = defineComponent((props: Props) => {
  const { t } = useI18n();
  useIssueNotice(() => {
    if (!props.error || props.notify === false) return;
    const error = props.error instanceof ApiError ? props.error : undefined;
    const title = props.title ?? t('errors.' + (error?.code ?? 'unknown'), { status: error?.status ?? '' }, t('errors.unknown'));
    return { title, code: error?.code, retry: props.retry, details: error?.requestId ? [error.code, error.requestId] : undefined };
  });
  return () => null;
}, { props: ['error', 'retry', 'notify', 'title'] });
