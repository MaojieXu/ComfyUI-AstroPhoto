import { defineComponent, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import { Switch } from '@/shared/designSystem';
import { displayError } from '@/api/client';
import { Feedback } from '@/shared/Feedback';
import { loadNodeTranslations, nodeCategoryLabel } from '@/i18n/nodeDefinitions';
import { failure, refresh, saving, status, toggle } from './api';

export const groups = shallowRef<string[]>([]);

function state() {
  return !status.value ? 'loading' : status.value.enabled ? 'enabled' : 'disabled';
}

export const BasicNodesSummary = defineComponent((props: { onOpen: () => void }) => {
  const { t } = useI18n();
  return () => <>
    <div class="ap-software-item">
      <button type="button" class="ap-software-open ap-row" onClick={props.onOpen}>
        <span class="ap-software-item-icon" aria-hidden="true"><i class="icon-[lucide--app-window]" /></span>
        <span class="ap-software-item-copy">
          <strong>{t('basicNodes.name')}</strong>
          <small>{t('basicNodes.purpose')}</small>
          <small class="ap-software-status" role="status">
            <span class="ap-software-dot" data-state={status.value?.enabled ? 'ready' : 'disabled'} />
            {t('basicNodes.' + state())}
          </small>
        </span>
      </button>
      <div class="ap-software-switch">
        <span class="ap-software-switch-label">{t('software.enabled')}</span>
        <Switch aria-label={t('software.enableNamed', { name: t('basicNodes.name') })}
          modelValue={status.value?.enabled ?? false} disabled={!status.value || saving.value}
          onUpdate:modelValue={toggle} />
      </div>
    </div>
    {failure.value != null && <Feedback error={displayError(failure.value)} retry={refresh} />}
  </>;
}, { props: ['onOpen'] });

export const BasicNodesSettings = defineComponent(() => {
  const { t, locale } = useI18n();
  void loadNodeTranslations();
  return () => <section class="ap-software-section">
    <h3>{t('basicNodes.purpose')}</h3>
    <dl class="ap-software-metadata">
      <dt>{t('basicNodes.status')}</dt><dd>{t('basicNodes.' + state())}</dd>
      <dt>{t('basicNodes.count')}</dt><dd>{status.value?.nodes.size ?? '—'}</dd>
      <dt>{t('basicNodes.groups')}</dt>
      <dd>{groups.value.map(group => nodeCategoryLabel(group, locale.value)).join(locale.value === 'zh' ? '、' : ', ')}</dd>
    </dl>
    {failure.value != null && <Feedback error={displayError(failure.value)} retry={refresh} />}
  </section>;
});
