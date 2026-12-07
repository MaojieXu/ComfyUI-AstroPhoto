import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { errorText } from '../../../i18n/errorText';
import type { NodeErrorRecord } from './state';
import type { NodeErrorState } from './types';
import './nodeErrors.css';

type Props = { state: NodeErrorState; onOpen: (error: NodeErrorRecord) => void };

export const NodeErrorDetails = defineComponent((props: Props) => {
  const { t } = useI18n();
  return () => {
    const error = props.state.error;
    if (!error) return null;
    const code = error.code || t('nodeErrors.unknownCode');
    const tooltip = `${t('nodeErrors.label')}: ${code}. ${errorText(t, error.code)}\n${t('nodeErrors.details')}`;
    return (
      <div class="ap-node-error-details-root">
        <Button
          class="ap-native-button ap-node-error-trigger"
          variant="secondary"
          size="sm"
          aria-haspopup="dialog"
          aria-label={tooltip}
          {...{ type: 'button', title: tooltip, onClick: () => props.onOpen(error) }}
        >
          <i class="icon-[lucide--triangle-alert] size-4" aria-hidden="true" />
          <span class="ap-node-error-summary">{t('nodeErrors.label')}</span>
          <code class="ap-node-error-code">{code}</code>
          <span class="ap-node-error-action">{t('nodeErrors.details')}</span>
        </Button>
      </div>
    );
  };
}, { props: ['state', 'onOpen'] });
