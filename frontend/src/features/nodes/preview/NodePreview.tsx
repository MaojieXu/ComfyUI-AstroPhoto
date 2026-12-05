import { defineComponent, useId, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import type { ComparisonImages } from './Inspector';
import { ComfySingleSelect } from '../../../shared/ComfySingleSelect';
import './nodePreview.css';

type Props = {
    expanded: boolean;
    images?: ComparisonImages;
    status: string;
    badge?: string;
    factor?: 1 | 2 | 4;
    factorDisabled?: boolean;
    onFactorChange?: (factor: 1 | 2 | 4) => void;
    imageClassName?: string;
    imageAlt?: string;
    content?: VNodeChild;
    onToggle: () => void;
    onCompare: () => void;
    onRefresh?: () => void;
    refreshLabel?: string;
    refreshDisabled?: boolean;
    onReset?: () => void;
};

export const NodePreview = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        const panelId = useId();
        return () => {
            const {
                expanded,
                images,
                status,
                badge,
                imageClassName = '',
                content,
                onToggle,
                onCompare,
                onRefresh,
                onReset,
            } = props;
            const refresh = props.refreshLabel ?? t('actions.refresh');
            const reset = t('nodePreview.reset');

            return (
                <>
                    <div class="ap-node-preview-toolbar">
                        <Button class="ap-native-button" variant="secondary" size="sm"
                            {...{ type: 'button', onClick: onToggle }}
                            aria-controls={panelId}
                            aria-expanded={expanded}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d="m9 6 6 6-6 6" />
                            </svg>
                            {t('nodePreview.preview')}
                        </Button>
                        <Button
                            class="ap-native-button ap-node-compare" variant="secondary" size="icon"
                            {...{ type: 'button', title: t('nodePreview.openImage'), onClick: onCompare }}
                            aria-haspopup="dialog"
                            aria-label={t('nodePreview.openImage')}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d="M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 5" />
                            </svg>
                        </Button>
                        {props.factor && props.onFactorChange && (
                            <ComfySingleSelect id={panelId + '-factor'} label={t('environment.previewResolution')}
                                value={String(props.factor)} disabled={props.factorDisabled} compact
                                options={[
                                    { value: '1', label: t('environment.fullResolution') },
                                    { value: '2', label: t('environment.halfResolution') },
                                    { value: '4', label: t('environment.quarterResolution') },
                                ]}
                                onChange={value => {
                                    if (value === '1' || value === '2' || value === '4') {
                                        props.onFactorChange?.(Number(value) as 1 | 2 | 4);
                                    }
                                }} />
                        )}
                        {onRefresh && (
                            <Button class="ap-native-button" variant="secondary" size={props.refreshLabel ? 'sm' : 'icon'} disabled={props.refreshDisabled}
                                aria-label={refresh} {...{ type: 'button', title: refresh, onClick: onRefresh }}>
                                <svg viewBox="0 0 24 24" aria-hidden="true">
                                    <path d="M20 7v5h-5M4 17v-5h5M5.5 8a7 7 0 0 1 11-2l3.5 6m-16 0 3.5 6a7 7 0 0 0 11-2" />
                                </svg>
                                {props.refreshLabel}
                            </Button>
                        )}
                        {onReset && (
                            <Button class="ap-native-button" variant="secondary" size="icon" aria-label={reset} {...{ type: 'button', title: reset, onClick: onReset }}>
                                <svg viewBox="0 0 24 24" aria-hidden="true">
                                    <path d="M3 11h5M3 11V6m0 5 4-4a7 7 0 1 1-1 10" />
                                </svg>
                            </Button>
                        )}
                    </div>
                    <div id={panelId} class={`ap-canvas-preview ${imageClassName}`} hidden={!expanded}>
                        {expanded && <>
                            {content || (images?.after ? (
                                <img
                                    src={images.after}
                                    width={images.width}
                                    height={images.height}
                                    alt={props.imageAlt ?? t('nodePreview.after')}
                                    draggable={false}
                                />
                            ) : (
                                <span role="status">{status}</span>
                            ))}
                            {badge && (content || images?.after) && <small class="ap-node-preview-badge">{badge}</small>}
                        </>}
                    </div>
                </>
            );
        };
    },
    {
        props: [
            'expanded',
            'images',
            'status',
            'badge',
            'factor',
            'factorDisabled',
            'onFactorChange',
            'imageClassName',
            'imageAlt',
            'content',
            'onToggle',
            'onCompare',
            'onRefresh',
            'refreshLabel',
            'refreshDisabled',
            'onReset',
        ],
    },
);
