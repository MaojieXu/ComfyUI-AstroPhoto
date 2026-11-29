import { defineComponent, useId, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import type { ComparisonImages } from './Inspector';
import './nodePreview.css';

type Props = {
    expanded: boolean;
    images?: ComparisonImages;
    status: string;
    badge?: string;
    imageClassName?: string;
    content?: VNodeChild;
    onToggle: () => void;
    onCompare: () => void;
    onRefresh?: () => void;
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
            const refresh = t('actions.refresh');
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
                        {onRefresh && (
                            <Button class="ap-native-button" variant="secondary" size="icon" aria-label={refresh} {...{ type: 'button', title: refresh, onClick: onRefresh }}>
                                <svg viewBox="0 0 24 24" aria-hidden="true">
                                    <path d="M20 7v5h-5M4 17v-5h5M5.5 8a7 7 0 0 1 11-2l3.5 6m-16 0 3.5 6a7 7 0 0 0 11-2" />
                                </svg>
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
                        {expanded &&
                            (content || (images?.after ? (
                                <>
                                    <img
                                        src={images.after}
                                        width={images.width}
                                        height={images.height}
                                        alt={t('nodePreview.after')}
                                        draggable={false}
                                    />
                                    {badge && <small class="ap-node-preview-badge">{badge}</small>}
                                </>
                            ) : (
                                <span role="status">{status}</span>
                            )))}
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
            'imageClassName',
            'content',
            'onToggle',
            'onCompare',
            'onRefresh',
            'onReset',
        ],
    },
);
