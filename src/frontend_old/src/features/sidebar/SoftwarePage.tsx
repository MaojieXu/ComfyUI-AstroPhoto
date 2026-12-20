import { defineComponent, h, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { BackButton } from '../../shared/BackButton';
import Switch from '@comfyorg/design-system/switch/Switch';
import type { FrontendBundle } from '../../bundles/types';
import './software.css';

type Props = { bundles: readonly FrontendBundle[]; onBack: () => void };

export const SoftwarePage = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        const selected = ref<string>();
        return () => {
            const bundle = props.bundles.find((entry) => entry.id === selected.value);
            if (selected.value)
                return (
                    <div class="ap-software">
                        <div class="ap-page-heading">
                            <BackButton onBack={() => { selected.value = undefined; }} />
                            <h2>{bundle?.nameKey ? t(bundle.nameKey) : bundle?.name ?? 'PixInsight'}</h2>
                        </div>
                        {bundle ? (
                            h(bundle.settings)
                        ) : (
                            <section class="ap-software-section">
                                <p>{t('software.plannedDetails')}</p>
                            </section>
                        )}
                    </div>
                );

            return (<>
                <div class="ap-page-heading">
                    <BackButton onBack={props.onBack} />
                    <h2>{t('modules.software.title')}</h2>
                </div>
                <div class="ap-software-list">
                    {props.bundles.map((entry) =>
                        h(entry.summary, {
                            key: entry.id,
                            onOpen: () => {
                                selected.value = entry.id;
                            },
                        }),
                    )}
                    <div class="ap-software-item">
                        <button
                            type="button"
                            class="ap-software-open ap-row"
                            onClick={() => {
                                selected.value = 'pixinsight';
                            }}
                        >
                            <span class="ap-software-item-icon" aria-hidden="true">
                                <i class="icon-[lucide--app-window]" />
                            </span>
                            <span class="ap-software-item-copy">
                                <strong>PixInsight</strong>
                                <small>{t('software.pixinsightPurpose')}</small>
                                <small class="ap-software-status">
                                    <span class="ap-software-dot" data-state="planned" />
                                    {t('states.planned')}
                                </small>
                            </span>
                        </button>
                        <div class="ap-software-switch">
                            <span class="ap-software-switch-label">{t('software.enabled')}</span>
                            <Switch
                                aria-label={t('software.enableNamed', { name: 'PixInsight' })}
                                disabled
                            />
                        </div>
                    </div>
                </div>
            </>);
        };
    },
    { props: ['bundles', 'onBack'] },
);
