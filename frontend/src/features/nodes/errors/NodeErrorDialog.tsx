import { defineComponent, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { errorText } from '../../../i18n/errorText';
import { timestampDate, type NodeErrorRecord } from './state';
import './nodeErrors.css';

type Props = { error: NodeErrorRecord; onClose: () => void; onExport: () => void };

function timeText(value: unknown, locale: string) {
  const date = timestampDate(value);
  if (!date) return '';
  return new Intl.DateTimeFormat(locale === 'zh' ? 'zh-CN' : 'en-US', {
    dateStyle: 'medium', timeStyle: 'medium',
  }).format(date);
}

export const NodeErrorDialog = defineComponent((props: Props) => {
  const { t, locale } = useI18n();
  const copied = ref(false);
  const copy = async () => {
    if (!props.error.promptId || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(props.error.promptId);
      copied.value = true;
    } catch {
      copied.value = false;
    }
  };
  return () => {
    const error = props.error;
    const code = error.code || t('nodeErrors.unknownCode');
    const time = timeText(error.timestamp, locale.value);
    const className = error.exceptionType;
    return (
      <div class="astrophoto-ui ap-node-error-dialog">
        <p class="ap-node-error-description">{t('nodeErrors.dialogDescription')}</p>
        <dl class="ap-node-error-fields">
          <div><dt>{t('nodeErrors.code')}</dt><dd><code>{code}</code></dd></div>
          <div><dt>{t('nodeErrors.description')}</dt><dd>{errorText(t, error.code)}</dd></div>
          <div><dt>{t('nodeErrors.node')}</dt><dd>{error.nodeTitle || error.nodeType} · {error.nodeType}</dd></div>
          {error.promptId && <div>
            <dt>{t('nodeErrors.hostRunId')}</dt>
            <dd class="ap-node-error-run-id">
              <code>{error.promptId}</code>
              <Button class="ap-native-button" variant="textonly" size="sm"
                aria-label={t('nodeErrors.copyRunId')} {...{ type: 'button', title: t('nodeErrors.copyRunId'), onClick: copy }}>
                <i class="icon-[lucide--copy] size-3.5" aria-hidden="true" />
              </Button>
              {copied.value && <span class="ap-node-error-copied" role="status">{t('nodeErrors.copied')}</span>}
            </dd>
          </div>}
          {time && <div><dt>{t('nodeErrors.time')}</dt><dd>{time}</dd></div>}
        </dl>
        {className && <details class="ap-node-error-technical">
          <summary>{t('nodeErrors.technical')}</summary>
          <dl><div><dt>{t('nodeErrors.exceptionType')}</dt><dd><code>{className}</code></dd></div></dl>
        </details>}
        <p class="ap-node-error-next"><strong>{t('nodeErrors.next')}</strong> {t('nodeErrors.nextHint')}</p>
        <div class="ap-node-error-actions">
          <Button class="ap-native-button" variant="textonly" size="md" {...{ type: 'button', onClick: props.onClose }}>
            {t('nodeErrors.close')}
          </Button>
          <Button class="ap-native-button" variant="primary" size="md" {...{ type: 'button', onClick: props.onExport }}>
            {t('diagnostics.title')}
          </Button>
        </div>
      </div>
    );
  };
}, { props: ['error', 'onClose', 'onExport'] });
