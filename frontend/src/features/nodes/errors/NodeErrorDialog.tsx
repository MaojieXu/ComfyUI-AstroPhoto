import { defineComponent, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { errorText } from '../../../i18n/errorText';
import { EXTRACT_FILES_NODE, timestampDate, type NodeErrorRecord } from './state';
import { extractErrorText } from './extractErrorText';
import './nodeErrors.css';

type Props = { error: NodeErrorRecord; onClose: () => void; onExport: () => Promise<void> };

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
  const copyFailed = ref(false);
  const exporting = ref(false);
  const exportFailure = ref('');
  const exportComplete = ref(false);
  const exportLogs = async () => {
    if (!props.error.promptId) {
      exportFailure.value = t('nodeErrors.noRunId');
      return;
    }
    exporting.value = true;
    exportFailure.value = '';
    exportComplete.value = false;
    try {
      await props.onExport();
      exportComplete.value = true;
    } catch (error) {
      exportFailure.value = error instanceof Error && 'code' in error && typeof error.code === 'string'
        ? `${t('nodeErrors.exportFailed')} ${errorText(t, error.code)}` : t('nodeErrors.exportFailed');
    } finally {
      exporting.value = false;
    }
  };
  const copy = async () => {
    if (!props.error.promptId || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(props.error.promptId);
      copied.value = true;
    } catch {
      copied.value = false;
    }
  };
  const copyEvidence = async () => {
    const error = props.error;
    const extract = error.nodeType === EXTRACT_FILES_NODE ? extractErrorText(t, error.extractFailure) : undefined;
    const evidence = error.extractFailure ?? error.failure;
    const stage = extract?.stage || evidence?.stage;
    const lines = [
      extract?.summary ?? t('nodeErrors.dialogDescription'),
      `${t('nodeErrors.node')}: ${error.nodeTitle || error.nodeType} · ${error.nodeType}`,
      ...(error.code ? [`${t('nodeErrors.code')}: ${error.code}`] : []),
      ...(error.code ? [`${t('nodeErrors.description')}: ${errorText(t, {
        code: error.code, stage: evidence?.stage, reasonCode: evidence?.reason,
      })}`] : []),
      ...(stage ? [`${t('extractErrors.stage')}: ${stage}`] : []),
      ...(evidence ? [`${t('extractErrors.reasonCode')}: ${evidence.reason}`] : []),
      error.promptId ? `${t('nodeErrors.hostRunId')}: ${error.promptId}` : t('nodeErrors.noRunId'),
      error.executionNodeId ? `${t('nodeErrors.executionNode')}: ${error.executionNodeId}` : t('nodeErrors.noNodeId'),
      timeText(error.timestamp, locale.value) ? `${t('nodeErrors.time')}: ${timeText(error.timestamp, locale.value)}` : t('nodeErrors.noTime'),
    ];
    try {
      if (!navigator.clipboard) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(lines.join('\n'));
      copied.value = true;
      copyFailed.value = false;
    } catch {
      copied.value = false;
      copyFailed.value = true;
    }
  };
  return () => {
    const error = props.error;
    const code = error.code || t('nodeErrors.unknownCode');
    const time = timeText(error.timestamp, locale.value);
    const className = error.exceptionType;
    const extract = error.nodeType === EXTRACT_FILES_NODE ? extractErrorText(t, error.extractFailure) : undefined;
    const failure = error.failure;
    if (extract || (error.nodeType === 'AstroPhotoFileSource' && error.code === 'SOURCE_NOT_FOUND')) return (
      <div class="astrophoto-ui ap-node-error-dialog">
        <p>{extract?.summary ?? t('nodeErrors.sourceMissingSummary')}</p>
        {!extract && <p class="ap-node-error-next">{t('nodeErrors.sourceMissingNext')}</p>}
        <dl class="ap-node-error-fields">
          <div><dt>{t('nodeErrors.node')}</dt><dd>{error.nodeTitle || error.nodeType} · {error.nodeType}</dd></div>
          {error.code && <div><dt>{t('nodeErrors.code')}</dt><dd><code>{error.code}</code></dd></div>}
          {(extract?.stage || failure?.stage) && <div><dt>{t('extractErrors.stage')}</dt><dd>{extract?.stage || failure?.stage}</dd></div>}
          {failure && <div><dt>{t('extractErrors.reasonCode')}</dt><dd><code>{failure.reason}</code></dd></div>}
          {error.promptId && <div><dt>{t('nodeErrors.hostRunId')}</dt><dd><code>{error.promptId}</code></dd></div>}
          {error.executionNodeId && <div><dt>{t('nodeErrors.executionNode')}</dt><dd><code>{error.executionNodeId}</code></dd></div>}
          {time && <div><dt>{t('nodeErrors.time')}</dt><dd>{time}</dd></div>}
        </dl>
        {copied.value && <span class="ap-node-error-copied" role="status">{t('nodeErrors.copied')}</span>}
        {copyFailed.value && <span role="alert">{t('nodeErrors.copyFailed')}</span>}
        {exporting.value && <span role="status">{t('nodeErrors.exporting')}</span>}
        {exportComplete.value && <span role="status">{t('diagnostics.downloaded')}</span>}
        {exportFailure.value && <span role="alert">{exportFailure.value}</span>}
        <div class="ap-node-error-actions">
          <Button variant="textonly" size="md" {...{ type: 'button', onClick: props.onClose }}>{t('nodeErrors.close')}</Button>
          <Button variant="secondary" size="md" disabled={exporting.value} {...{ type: 'button', onClick: exportLogs }}>{t('nodeErrors.exportLogs')}</Button>
          <Button variant="primary" size="md" {...{ type: 'button', onClick: copyEvidence }}>{t('nodeErrors.copyEvidence')}</Button>
        </div>
      </div>
    );
    return (
      <div class="astrophoto-ui ap-node-error-dialog">
        <p class="ap-node-error-description">{t('nodeErrors.dialogDescription')}</p>
        <dl class="ap-node-error-fields">
          <div><dt>{t('nodeErrors.code')}</dt><dd><code>{code}</code></dd></div>
          <div><dt>{t('nodeErrors.description')}</dt><dd>{errorText(t, {
            code: error.code, stage: failure?.stage, reasonCode: failure?.reason,
          })}</dd></div>
          {failure && <div><dt>{t('extractErrors.stage')}</dt><dd><code>{failure.stage}</code></dd></div>}
          {failure && <div><dt>{t('extractErrors.reasonCode')}</dt><dd><code>{failure.reason}</code></dd></div>}
          <div><dt>{t('nodeErrors.node')}</dt><dd>{error.nodeTitle || error.nodeType} · {error.nodeType}</dd></div>
          {error.promptId && <div>
            <dt>{t('nodeErrors.hostRunId')}</dt>
            <dd class="ap-node-error-run-id">
              <code>{error.promptId}</code>
              <Button variant="textonly" size="sm"
                aria-label={t('nodeErrors.copyRunId')} {...{ type: 'button', title: t('nodeErrors.copyRunId'), onClick: copy }}>
                <i class="icon-[lucide--copy] size-3.5" aria-hidden="true" />
              </Button>
              {copied.value && <span class="ap-node-error-copied" role="status">{t('nodeErrors.copied')}</span>}
            </dd>
          </div>}
          {error.executionNodeId && <div>
            <dt>{t('nodeErrors.executionNode')}</dt><dd><code>{error.executionNodeId}</code></dd>
          </div>}
          {time && <div><dt>{t('nodeErrors.time')}</dt><dd>{time}</dd></div>}
        </dl>
        {className && <details class="ap-node-error-technical">
          <summary>{t('nodeErrors.technical')}</summary>
          <dl><div><dt>{t('nodeErrors.exceptionType')}</dt><dd><code>{className}</code></dd></div></dl>
        </details>}
        <p class="ap-node-error-next"><strong>{t('nodeErrors.next')}</strong> {t('nodeErrors.nextHint')}</p>
        {exporting.value && <span role="status">{t('nodeErrors.exporting')}</span>}
        {exportComplete.value && <span role="status">{t('diagnostics.downloaded')}</span>}
        {exportFailure.value && <span role="alert">{exportFailure.value}</span>}
        {copyFailed.value && <span role="alert">{t('nodeErrors.copyFailed')}</span>}
        <div class="ap-node-error-actions">
          <Button variant="textonly" size="md" {...{ type: 'button', onClick: props.onClose }}>
            {t('nodeErrors.close')}
          </Button>
          <Button variant="secondary" size="md" {...{ type: 'button', onClick: copyEvidence }}>{t('nodeErrors.copyEvidence')}</Button>
          <Button variant="primary" size="md" disabled={exporting.value} {...{ type: 'button', onClick: exportLogs }}>
            {t('nodeErrors.exportLogs')}
          </Button>
        </div>
      </div>
    );
  };
}, { props: ['error', 'onClose', 'onExport'] });
