import { defineComponent, watch } from 'vue';
import Button from '@comfyorg/design-system/button/Button';
import Message from '@comfyorg/design-system/message/Message';
import { notifyHost } from '../host/notify';
import { useI18n } from 'vue-i18n';
import { ApiError } from '../api/client';

type Props = { error: unknown; retry?: () => void };

export const Feedback = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        watch(() => props.error, error => {
            if (!error) return;
            const code = error instanceof ApiError ? error.code : 'canvas';
            notifyHost('error', t(`errors.${code}`, { status: error instanceof ApiError ? error.status : '' }, t('errors.unknown')));
        }, { immediate: true });
        return () => {
            const { error, retry } = props;
            const code = error instanceof ApiError ? error.code : 'canvas';
            return (
                <Message severity="error">
                    <p>
                        {t(
                            `errors.${code}`,
                            { status: error instanceof ApiError ? error.status : '' },
                            t('errors.unknown'),
                        )}
                    </p>
                    {retry && <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button', onClick: retry }}>{t('actions.retry')}</Button>}
                </Message>
            );
        };
    },
    { props: ['error', 'retry'] },
);
