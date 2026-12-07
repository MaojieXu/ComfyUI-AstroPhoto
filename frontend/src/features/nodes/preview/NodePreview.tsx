import { defineComponent, useId, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import type { ComparisonImages } from './Inspector';
import { ComfySingleSelect } from '../../../shared/ComfySingleSelect';
import type { DisplayFactor } from './sessionSettings';
import './nodePreview.css';

type Props = {
    expanded: boolean;
    images?: ComparisonImages;
    status: string;
    badge?: string;
    factor?: 1 | 2 | 4 | 8;
    factorDisabled?: boolean;
    allowEighth?: boolean;
    onFactorChange?: (factor: 1 | 2 | 4 | 8) => void;
    displayFactor?: DisplayFactor;
    onDisplayFactorChange?: (factor: DisplayFactor) => void;
    displayLinked?: boolean;
    onDisplayLinkedChange?: (linked: boolean) => void;
    displayAutoStretch?: boolean;
    onDisplayAutoStretchChange?: (enabled: boolean) => void;
    imageClassName?: string;
    imageAlt?: string;
    content?: VNodeChild;
    onToggle: () => void;
    onCompare: () => void;
    onRefresh?: () => void;
    refreshLabel?: string;
    refreshDisabled?: boolean;
    onReset?: () => void;
    onCancel?: () => void;
    cancelling?: boolean;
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
                onCancel,
            } = props;
            const refresh = props.refreshLabel ?? t('actions.refresh');
            const reset = t('nodePreview.reset');

            return (
                <div class="ap-node-preview">
                    <div class="ap-node-preview-toolbar">
                        <Button class="ap-native-button" variant="secondary" size="sm"
                            {...{ type: 'button', onClick: onToggle }}
                            aria-controls={panelId}
                            aria-expanded={expanded}
                        >
                            <i class="icon-[lucide--chevron-right] size-4" aria-hidden="true" />
                            {t('nodePreview.preview')}
                        </Button>
                        <Button
                            class="ap-native-button ap-node-compare" variant="secondary" size="icon"
                            {...{ type: 'button', title: t('nodePreview.openImage'), onClick: onCompare }}
                            aria-haspopup="dialog"
                            aria-label={t('nodePreview.openImage')}
                        >
                            <i class="icon-[lucide--images] size-4" aria-hidden="true" />
                        </Button>
                        {(props.displayFactor && props.onDisplayFactorChange) ? (
                            <ComfySingleSelect id={panelId + '-factor'} label={t('environment.previewResolution')}
                                value={String(props.displayFactor)} compact
                                options={[1, 2, 4, 8].map(value => ({ value: String(value), label: value === 1 ? t('environment.fullResolution') : `1/${value}` }))}
                                onChange={value => {
                                    if (value === '1' || value === '2' || value === '4' || value === '8')
                                        props.onDisplayFactorChange?.(Number(value) as DisplayFactor);
                                }} />
                        ) : props.factor && props.onFactorChange && (
                            <ComfySingleSelect id={panelId + '-factor'} label={t('environment.previewResolution')}
                                value={String(props.factor)} disabled={props.factorDisabled} compact
                                options={[
                                    { value: '1', label: t('environment.fullResolution') },
                                    { value: '2', label: t('environment.halfResolution') },
                                    { value: '4', label: t('environment.quarterResolution') },
                                    ...(props.allowEighth ? [{ value: '8', label: t('environment.eighthResolution') }] : []),
                                ]}
                                onChange={value => {
                                    if (value === '1' || value === '2' || value === '4' || value === '8') {
                                        props.onFactorChange?.(Number(value) as 1 | 2 | 4 | 8);
                                    }
                                }} />
                        )}
                        {props.onDisplayAutoStretchChange && <Button class="ap-native-button" variant="secondary" size="sm"
                            aria-pressed={props.displayAutoStretch} aria-label={t('nodePreview.autoStretch')}
                            {...{ type: 'button', onClick: () => props.onDisplayAutoStretchChange?.(!props.displayAutoStretch) }}>
                            {t('nodePreview.autoStretch')}
                        </Button>}
                        {props.onDisplayLinkedChange && <Button class="ap-native-button" variant="secondary" size="sm" disabled={props.displayAutoStretch === false}
                            aria-pressed={props.displayLinked} aria-label={t('nodePreview.linkChannels')}
                            {...{ type: 'button', onClick: () => props.onDisplayLinkedChange?.(!props.displayLinked) }}>
                            {t('nodePreview.linkChannels')}
                        </Button>}
                        {onCancel && (
                            <Button class="ap-native-button ap-node-cancel" variant="secondary" size="sm" disabled={props.cancelling}
                                aria-label={t('nodePreview.cancelTooltip')}
                                {...{ type: 'button', title: t('nodePreview.cancelTooltip'), onClick: onCancel }}>
                                <i class="icon-[lucide--circle-stop] size-4" aria-hidden="true" />
                                <span class="ap-node-cancel-text">{t(props.cancelling ? 'nodePreview.cancelling' : 'nodePreview.cancel')}</span>
                            </Button>
                        )}
                        {onRefresh && (
                            <Button class="ap-native-button" variant="secondary" size={props.refreshLabel ? 'sm' : 'icon'} disabled={props.refreshDisabled}
                                aria-label={refresh} {...{ type: 'button', title: refresh, onClick: onRefresh }}>
                                <i class="icon-[lucide--refresh-cw] size-4" aria-hidden="true" />
                                {props.refreshLabel}
                            </Button>
                        )}
                        {onReset && (
                            <Button class="ap-native-button" variant="secondary" size="icon" aria-label={reset} {...{ type: 'button', title: reset, onClick: onReset }}>
                                <i class="icon-[lucide--rotate-ccw] size-4" aria-hidden="true" />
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
                </div>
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
            'allowEighth',
            'onFactorChange',
            'displayFactor',
            'onDisplayFactorChange',
            'displayLinked',
            'onDisplayLinkedChange',
            'displayAutoStretch',
            'onDisplayAutoStretchChange',
            'imageClassName',
            'imageAlt',
            'content',
            'onToggle',
            'onCompare',
            'onRefresh',
            'refreshLabel',
            'refreshDisabled',
            'onReset',
            'onCancel',
            'cancelling',
        ],
    },
);
