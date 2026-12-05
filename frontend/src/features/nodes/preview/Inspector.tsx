import {
    defineComponent,
    nextTick,
    onMounted,
    onUnmounted,
    ref,
    Teleport,
    useId,
    watch,
    type CSSProperties,
    type VNodeChild,
} from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import SplitterGroup from '@comfyorg/design-system/splitter/SplitterGroup';
import SplitterPanel from '@comfyorg/design-system/splitter/SplitterPanel';
import SplitterResizeHandle from '@comfyorg/design-system/splitter/SplitterResizeHandle';
import Tooltip from '@comfyorg/design-system/tooltip/Tooltip';
import TooltipContent from '@comfyorg/design-system/tooltip/TooltipContent';
import TooltipTrigger from '@comfyorg/design-system/tooltip/TooltipTrigger';
import { TooltipProvider } from 'reka-ui';
import { useMediaQuery } from '@vueuse/core';
import './inspector.css';

export type ComparisonImages = {
    before?: string;
    after?: string;
    aligned?: boolean;
    width?: number;
    height?: number;
};

type Mode = 'side' | 'wipe' | 'single';
const modes: Mode[] = ['side', 'wipe', 'single'];
const paths: Record<Mode, string> = {
    side: 'M3 5h18v14H3z M12 5v14',
    wipe: 'M3 5h18v14H3z M12 2v20 M8 12h8',
    single: 'M3 5h18v14H3z M7 9h10v6H7z',
};
const clamp = (number: number, min: number, max: number) => Math.max(min, Math.min(max, number));

type Props = {
    preview?: ComparisonImages;
    singleImage?: boolean;
    title: string;
    description?: string;
    details?: { label: string; value: string }[];
    parameters?: VNodeChild;
    imageEditor?: VNodeChild;
    status?: string;
    onRefresh?: () => void;
    refreshLabel?: string;
    refreshDisabled?: boolean;
    onReset?: () => void;
    onClose: () => void;
};

export const Inspector = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        const dialog = ref<HTMLDialogElement | null>(null);
        const close = ref<HTMLButtonElement | null>(null);
        const panelId = useId();
        const narrow = useMediaQuery('(max-width: 600px)');
        const viewPanel = ref<{ resize: (size: number) => void } | null>(null);
        let wideShare = 73;
        watch(narrow, async value => {
            await nextTick();
            viewPanel.value?.resize(value ? 58 : wideShare);
        });
        const mode = ref<Mode>('side');
        const setMode = (next: typeof mode.value) => {
            mode.value = next;
        };
        const single = ref<'before' | 'after'>('after');
        const setSingle = (next: typeof single.value) => {
            single.value = next;
        };
        const divider = ref(50);
        const setDivider = (next: typeof divider.value) => {
            divider.value = next;
        };
        const zoom = ref(1);
        const setZoom = (next: typeof zoom.value) => {
            zoom.value = next;
        };
        const native = ref(false);
        const setNative = (next: typeof native.value) => {
            native.value = next;
        };
        const pan = ref({ x: 0, y: 0 });
        const setPan = (next: typeof pan.value) => {
            pan.value = next;
        };
        let drag: { id: number; x: number; y: number; ox: number; oy: number } | undefined;
        let previous: HTMLElement | null;
        onMounted(() => {
            previous = document.activeElement as HTMLElement | null;
            const element = dialog.value;
            if (element && !element.open) {
                element.show();
            }
            close.value?.focus();
        });
        onUnmounted(() => {
            if (previous?.isConnected) previous.focus();
        });
        return () => {
            const { preview, title, description, details, parameters, imageEditor, status, onRefresh, onReset, onClose } =
                props;
            const canWipe = Boolean(preview?.before && preview.after && preview.aligned);
            const activeMode = props.singleImage ? 'single' : mode.value === 'wipe' && !canWipe ? 'side' : mode.value;

            function pointerDown(event: PointerEvent) {
                if (event.button !== 0 || !event.isPrimary) return;
                event.preventDefault();
                (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
                drag = {
                    id: event.pointerId,
                    x: event.clientX,
                    y: event.clientY,
                    ox: pan.value.x,
                    oy: pan.value.y,
                };
            }

            function pointerMove(event: PointerEvent) {
                const start = drag;
                if (start?.id === event.pointerId)
                    setPan({ x: start.ox + event.clientX - start.x, y: start.oy + event.clientY - start.y });
            }

            function moveDivider(event: PointerEvent) {
                const bounds = (event.currentTarget as HTMLElement).parentElement?.getBoundingClientRect();
                if (bounds?.width)
                    setDivider(clamp(((event.clientX - bounds.left) * 100) / bounds.width, 0, 100));
            }

            const fit = () => {
                setNative(false);
                setPan({ x: 0, y: 0 });
                setZoom(1);
            };
            const pixels = () => {
                fit();
                setNative(true);
            };
            const scale = (factor: number) => setZoom(clamp(zoom.value * factor, 0.1, 16));
            function layer(side: 'before' | 'after', clip?: string) {
                const url = preview?.[side];
                const transform = {
                    '--ap-img-zoom': zoom.value,
                    '--ap-img-x': pan.value.x + 'px',
                    '--ap-img-y': pan.value.y + 'px',
                    '--ap-native-width': preview?.width + 'px',
                    '--ap-native-height': preview?.height + 'px',
                    clipPath: clip,
                } as CSSProperties;
                return (
                    <div class={`ap-inspector-layer${imageEditor && side === 'after' ? ' ap-inspector-editor-layer' : ''}`} style={transform} data-native={native.value}>
                        {imageEditor && side === 'after' ? imageEditor : url ? (
                            <img key={url} src={url} alt={t('nodePreview.' + side)} draggable={false} />
                        ) : (
                            <span>{t('nodePreview.noImage')}</span>
                        )}
                    </div>
                );
            }
            function panel(side: 'before' | 'after') {
                return (
                    <div
                        class="ap-inspector-pane"
                        key={side}
                        onPointerdown={pointerDown}
                        onPointermove={pointerMove}
                        {...{
                            onLostpointercapture: () => {
                                drag = undefined;
                            },
                        }}
                    >
                        {layer(side)}
                        {!imageEditor && <span class="ap-inspector-label">{t('nodePreview.' + side)}{side === 'after' && status && <span role="status"> · {status}</span>}</span>}
                    </div>
                );
            }
            return (
                <Teleport to="body">
                    <dialog
                        ref={dialog}
                        class="astrophoto-ui ap-inspector"
                        aria-label={t('nodePreview.compare')}
                        {...{ onCancel: onClose }}
                        onKeydown={(event) => {
                            event.stopPropagation();
                            if (event.key === 'Escape') {
                                event.preventDefault();
                                onClose();
                            }
                        }}
                    >
                        <header>
                            <div class="ap-inspector-title">
                                <strong>{title}</strong>
                                {description && <InfoTip text={description} />}
                            </div>
                            <Button class="ap-native-button" variant="muted-textonly" size="icon" asChild>
                            <button
                                ref={close}
                                type="button"
                                title={t('nodePreview.close')}
                                aria-label={t('nodePreview.close')}
                                onClick={onClose}
                            >
                                <svg
                                    width="16"
                                    height="16"
                                    viewBox="0 0 24 24"
                                    fill="none"
                                    stroke="currentColor"
                                    aria-hidden="true"
                                >
                                    <path d="m6 6 12 12M18 6 6 18" />
                                </svg>
                            </button>
                            </Button>
                        </header>
                        <SplitterGroup class="ap-inspector-layout" direction={narrow.value ? 'vertical' : 'horizontal'} keyboardResizeBy={3}
                            onLayout={(sizes: number[]) => { if (!narrow.value && sizes[0] !== undefined) wideShare = sizes[0]; }}>
                            <SplitterPanel ref={viewPanel} defaultSize={narrow.value ? 58 : 73} minSize={40} maxSize={80}>
                            <section id={panelId + '-view'} class="ap-inspector-view">
                                <div class="ap-inspector-toolbar">
                                    {!imageEditor && !props.singleImage && <div class="ap-inspector-modes">
                                        {modes.map((item) => (
                                            <Button
                                                key={item}
                                                class="ap-native-button" size="icon" variant={activeMode === item ? 'primary' : 'secondary'}
                                                {...{ type: 'button', title: t('nodePreview.' + item), onClick: () => setMode(item) }}
                                                aria-label={t('nodePreview.' + item)}
                                                aria-pressed={activeMode === item}
                                                disabled={item === 'wipe' && !canWipe}
                                            >
                                                <svg
                                                    width="16"
                                                    height="16"
                                                    viewBox="0 0 24 24"
                                                    fill="none"
                                                    stroke="currentColor"
                                                    aria-hidden="true"
                                                >
                                                    <path d={paths[item]} />
                                                </svg>
                                            </Button>
                                        ))}
                                    </div>}
                                    <div class="ap-inspector-zoom">
                                        {onRefresh && (
                                            <Button class="ap-native-button" variant="secondary" size={props.refreshLabel ? 'sm' : 'icon'} disabled={props.refreshDisabled}
                                                {...{ type: 'button', title: props.refreshLabel ?? t('actions.refresh'), onClick: onRefresh }}
                                                aria-label={props.refreshLabel ?? t('actions.refresh')}
                                            >
                                                <span aria-hidden="true">↻</span>
                                                {props.refreshLabel}
                                            </Button>
                                        )}
                                        {!imageEditor && !props.singleImage && activeMode === 'single' && (
                                            <Button class="ap-native-button" variant="secondary" size="sm"
                                                {...{ type: 'button', onClick: () => setSingle(single.value === 'before' ? 'after' : 'before') }}
                                            >
                                                {t(
                                                    single.value === 'before'
                                                        ? 'nodePreview.after'
                                                        : 'nodePreview.before',
                                                )}
                                            </Button>
                                        )}
                                        <Button class="ap-native-button" variant="secondary" size="icon"
                                            {...{ type: 'button', title: t('nodePreview.zoomOut'), onClick: () => scale(0.8) }}
                                            aria-label={t('nodePreview.zoomOut')}
                                        >
                                            −
                                        </Button>
                                        <Button class="ap-native-button" variant={native.value ? 'primary' : 'secondary'} size="sm" {...{ type: 'button', onClick: pixels }} aria-pressed={native.value}>
                                            {native.value ? Math.round(zoom.value * 100) + '%' : '100%'}
                                        </Button>
                                        <Button class="ap-native-button" variant="secondary" size="icon"
                                            {...{ type: 'button', title: t('nodePreview.zoomIn'), onClick: () => scale(1.25) }}
                                            aria-label={t('nodePreview.zoomIn')}
                                        >
                                            +
                                        </Button>
                                        <Button class="ap-native-button" variant="secondary" size="sm" {...{ type: 'button', onClick: fit }}>
                                            {t('nodePreview.fit')}
                                        </Button>
                                    </div>
                                </div>
                                <div
                                    class="ap-inspector-images"
                                    data-mode={imageEditor ? 'single' : activeMode}
                                    onDragstart={(event) => event.preventDefault()}
                                    onWheel={(event) => {
                                        event.stopPropagation();
                                        scale(event.deltaY < 0 ? 1.12 : 1 / 1.12);
                                    }}
                                >
                                    {imageEditor && panel('after')}
                                    {!imageEditor && activeMode === 'side' && (
                                        <>
                                            {panel('before')}
                                            {panel('after')}
                                        </>
                                    )}
                                    {!imageEditor && activeMode === 'single' && panel(single.value)}
                                    {!imageEditor && activeMode === 'wipe' && (
                                        <div
                                            class="ap-inspector-pane"
                                            onPointerdown={pointerDown}
                                            onPointermove={pointerMove}
                                            {...{
                                                onLostpointercapture: () => {
                                                    drag = undefined;
                                                },
                                            }}
                                        >
                                            {layer('after')}
                                            {layer('before', `inset(0 ${100 - divider.value}% 0 0)`)}
                                            <span class="ap-inspector-label">{t('nodePreview.before')}</span>
                                            <span class="ap-inspector-label ap-inspector-end">
                                                {t('nodePreview.after')}{status && <span role="status"> · {status}</span>}
                                            </span>
                                            {/* Pointer capture and keyboard behavior adapted from ComfyUI_frontend
                v1.59.1 src/components/common/VideoCompareSlider.vue (GPL-3.0). */}
                                            <div
                                                class="ap-inspector-divider"
                                                style={{ left: divider.value + '%' }}
                                                tabindex={0}
                                                role="slider"
                                                aria-label={t('nodePreview.wipe')}
                                                aria-valuemin={0}
                                                aria-valuemax={100}
                                                aria-valuenow={Math.round(divider.value)}
                                                onPointerdown={(event) => {
                                                    event.stopPropagation();
                                                    if (event.button !== 0 || !event.isPrimary) return;
                                                    event.preventDefault();
                                                    (event.currentTarget as HTMLElement).focus();
                                                    (event.currentTarget as HTMLElement).setPointerCapture(
                                                        event.pointerId,
                                                    );
                                                    moveDivider(event);
                                                }}
                                                onPointermove={(event) => {
                                                    event.stopPropagation();
                                                    if (
                                                        (
                                                            event.currentTarget as HTMLElement
                                                        ).hasPointerCapture(event.pointerId)
                                                    )
                                                        moveDivider(event);
                                                }}
                                                onPointerup={(event) => {
                                                    if (
                                                        (
                                                            event.currentTarget as HTMLElement
                                                        ).hasPointerCapture(event.pointerId)
                                                    )
                                                        (
                                                            event.currentTarget as HTMLElement
                                                        ).releasePointerCapture(event.pointerId);
                                                }}
                                                onKeydown={(event) => {
                                                    const values: Record<string, number> = {
                                                        ArrowLeft: divider.value - 2,
                                                        ArrowRight: divider.value + 2,
                                                        Home: 0,
                                                        End: 100,
                                                    };
                                                    if (!(event.key in values)) return;
                                                    event.preventDefault();
                                                    event.stopPropagation();
                                                    setDivider(clamp(values[event.key], 0, 100));
                                                }}
                                            />
                                        </div>
                                    )}
                                </div>
                                {!canWipe && preview?.before && preview.after && (
                                    <small>{t('nodePreview.unaligned')}</small>
                                )}
                            </section>
                            </SplitterPanel>
                            <SplitterResizeHandle class="ap-inspector-splitter ap-inspector-splitter-x" disabled={narrow.value}
                                aria-label={t('nodePreview.adjustWidth')} />
                            <SplitterPanel defaultSize={narrow.value ? 42 : 27} minSize={20} maxSize={60}>
                            <SplitterGroup class="ap-inspector-info" direction="vertical" keyboardResizeBy={3}>
                                <SplitterPanel defaultSize={50} minSize={15} maxSize={75}>
                                <section id={panelId + '-analysis'}>
                                    <h3>{t('nodePreview.analysis')}</h3>
                                    <p>{t('nodePreview.analysisEmpty')}</p>
                                </section>
                                </SplitterPanel>
                                <SplitterResizeHandle class="ap-inspector-splitter ap-inspector-splitter-y" aria-label={t('nodePreview.adjustHeight')} />
                                <SplitterPanel defaultSize={50} minSize={25} maxSize={85}>
                                <section>
                                    <div class="ap-inspector-parameters-header">
                                        <h3>
                                            {t(
                                                parameters
                                                    ? 'nodePreview.parameters'
                                                    : 'nodePreview.readonly',
                                            )}
                                        </h3>
                                        {onReset && (
                                            <Button class="ap-native-button" variant="muted-textonly" size="icon-sm"
                                                {...{ type: 'button', title: t('nodePreview.reset'), onClick: onReset }}
                                                aria-label={t('nodePreview.reset')}
                                            >
                                                <span aria-hidden="true">↶</span>
                                            </Button>
                                        )}
                                    </div>
                                    {parameters}
                                    {(Boolean(details?.length) || status) && (
                                        <dl>
                                            {details?.map(({ label, value }) => (
                                                <div class="ap-inspector-value" key={label}>
                                                    <dt>{label}</dt>
                                                    <dd>{value}</dd>
                                                </div>
                                            ))}
                                            {status && (
                                                <>
                                                    <dt>{t('nodePreview.status')}</dt>
                                                    <dd role="status">{status}</dd>
                                                </>
                                            )}
                                        </dl>
                                    )}
                                </section>
                                </SplitterPanel>
                            </SplitterGroup>
                            </SplitterPanel>
                        </SplitterGroup>
                    </dialog>
                </Teleport>
            );
        };
    },
    {
        props: [
            'preview',
            'singleImage',
            'title',
            'description',
            'details',
            'parameters',
            'imageEditor',
            'status',
            'onRefresh',
            'refreshLabel',
            'refreshDisabled',
            'onReset',
            'onClose',
        ],
    },
);

export function InfoTip({ text }: { text: string }) {
    return (
        <TooltipProvider delayDuration={0}>
            <Tooltip>
                <TooltipTrigger asChild>
                    <span class="ap-inspector-help" role="img" tabindex={0} aria-label={text}>
                        <i class="icon-[lucide--info]" aria-hidden="true" />
                    </span>
                </TooltipTrigger>
                <TooltipContent class="ap-inspector-tooltip">{text}</TooltipContent>
            </Tooltip>
        </TooltipProvider>
    );
}
