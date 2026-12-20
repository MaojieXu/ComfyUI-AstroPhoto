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
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';
import './inspector.css';

export type ComparisonImages = {
    placeholder?: VNodeChild;
    labels?: { before: string; after: string };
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

const MIN_SIZE = { width: 480, height: 360 };
type Size = { width: number; height: number };

function clampSize(size: Size): Size {
    return {
        width: Math.round(clamp(size.width, MIN_SIZE.width, window.innerWidth * 0.96)),
        height: Math.round(clamp(size.height, MIN_SIZE.height, window.innerHeight * 0.94)),
    };
}

function defaultSize(): Size {
    return clampSize({ width: window.innerWidth * 0.96, height: window.innerHeight * 0.94 });
}

type Props = {
    preview?: ComparisonImages;
    singleImage?: boolean;
    title: string;
    description?: string;
    details?: { label: string; value: string }[];
    parameters?: VNodeChild;
    tools?: VNodeChild;
    analysis?: VNodeChild;
    files?: { value: string; label: string }[];
    fileValue?: string;
    onFileChange?: (value: string) => void;
    imageEditor?: VNodeChild;
    cropLayer?: (side:'before'|'after',mode:Mode,zoom:number)=>VNodeChild;
    cropSide?: 'before'|'after';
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
        const size = ref<Size>(defaultSize());
        const resized = ref(false);
        const resetSize = () => { resized.value = false; size.value = defaultSize(); };
        const keepSizeInView = () => { size.value = resized.value ? clampSize(size.value) : defaultSize(); };
        window.addEventListener('resize', keepSizeInView);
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
        const panning = ref(false);
        const releasePan = () => { panning.value = false; };
        const keyUp = (event: KeyboardEvent) => { if (event.code==='Space') releasePan(); };
        window.addEventListener('keyup',keyUp);
        window.addEventListener('blur',releasePan);
        onUnmounted(()=>{
            window.removeEventListener('keyup',keyUp);
            window.removeEventListener('blur',releasePan);
        });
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
            window.removeEventListener('resize', keepSizeInView);
            if (previous?.isConnected) previous.focus();
        });
        function resizeBy(axis: 'x' | 'y' | 'both') {
            let start: { x: number; y: number; size: Size } | undefined;
            const move = (event: PointerEvent) => {
                if (!start) return;
                size.value = clampSize({
                    width: axis === 'y' ? start.size.width : start.size.width + event.clientX - start.x,
                    height: axis === 'x' ? start.size.height : start.size.height + event.clientY - start.y,
                });
            };
            const stop = () => { start = undefined; };
            return {
                onPointerdown: (event: PointerEvent) => {
                    if (event.button !== 0) return;
                    event.preventDefault();
                    start = { x: event.clientX, y: event.clientY, size: { ...size.value } };
                    resized.value = true;
                    // A programmatic pointer id has nothing to capture; the drag still tracks the pointer.
                    try { (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId); }
                    catch { /* no active pointer */ }
                },
                onPointermove: move,
                onPointerup: stop,
                ...{ onLostpointercapture: stop },
            };
        }
        return () => {
            const { preview, title, description, details, parameters, tools, analysis, imageEditor, status, onRefresh, onReset, onClose } =
                props;
            const canWipe = Boolean(preview?.before && preview.after && (preview.aligned || props.cropLayer));
            const label = (side: 'before' | 'after') => preview?.labels?.[side] ?? t('nodePreview.' + side);
            const singleOnly = props.singleImage || !preview?.before;
            const activeMode = singleOnly ? 'single' : mode.value === 'wipe' && !canWipe ? 'side' : mode.value;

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
            const scale = (factor: number) => setZoom(clamp(zoom.value * factor, 0.1, 50));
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
                    <div class={`ap-inspector-layer${props.cropLayer || (imageEditor && side === 'after') ? ' ap-inspector-editor-layer' : ''}`} style={transform} data-native={native.value}>
                        {props.cropLayer ? props.cropLayer(side,activeMode,zoom.value) : imageEditor && side === 'after' ? imageEditor : url ? (
                            <img key={url} src={url} alt={label(side)} draggable={false} />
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
                        {!imageEditor && <span class="ap-inspector-label">{label(side)}{side === 'after' && status && <span role="status"> · {status}</span>}</span>}
                    </div>
                );
            }
            return (
                <Teleport to="body">
                    <dialog
                        ref={dialog}
                        class="astrophoto-ui ap-inspector" data-panning={panning.value}
                        style={{ width: size.value.width + 'px', height: size.value.height + 'px' }}
                        aria-label={t('nodePreview.compare')}
                        {...{ onCancel: onClose }}
                        onKeydown={(event) => {
                            event.stopPropagation();
                            if (props.cropLayer && event.code==='Space' && !(event.target as Element).closest('input,button,textarea')) {
                                event.preventDefault();
                                panning.value=true;
                            }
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
                            <Button variant="muted-textonly" size="icon" asChild>
                            <button
                                ref={close}
                                type="button"
                                title={t('nodePreview.close')}
                                aria-label={t('nodePreview.close')}
                                onClick={onClose}
                            >
                                <i class="icon-[lucide--x] size-4" aria-hidden="true" />
                            </button>
                            </Button>
                        </header>
                        <SplitterGroup class="ap-inspector-layout" direction={narrow.value ? 'vertical' : 'horizontal'} keyboardResizeBy={3}
                            onLayout={(sizes: number[]) => {
                                if (!narrow.value && sizes[0] !== undefined) wideShare = sizes[0];
                            }}>
                            <SplitterPanel ref={viewPanel} defaultSize={narrow.value ? 58 : 73} minSize={40} maxSize={80}>
                            <section id={panelId + '-view'} class="ap-inspector-view">
                                <div class="ap-inspector-toolbar">
                                    {props.files && props.files.length > 1 && props.onFileChange && (
                                        <div class="ap-inspector-files">
                                            <ComfySingleSelect id={panelId + '-files'} label={t('nodeComponents.previewFile')}
                                                value={props.fileValue ?? ''} options={props.files} compact
                                                onChange={value => props.onFileChange?.(value)} />
                                        </div>
                                    )}
                                    {!imageEditor && !props.singleImage && <div class="ap-inspector-modes">
                                        {modes.map((item) => (
                                            <Button
                                                key={item}
                                                size="icon" variant={activeMode === item ? 'primary' : 'secondary'}
                                                {...{ type: 'button', title: t('nodePreview.' + item), onClick: () => setMode(item) }}
                                                aria-label={t('nodePreview.' + item)}
                                                aria-pressed={activeMode === item}
                                                disabled={(item === 'wipe' && !canWipe) || (item === 'side' && singleOnly)}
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
                                    <div class="ap-inspector-actions">
                                        {tools}
                                        {!props.cropLayer && !imageEditor && !singleOnly && activeMode === 'single' && (
                                            <Button variant="secondary" size="md"
                                                {...{ type: 'button', onClick: () => setSingle(single.value === 'before' ? 'after' : 'before') }}
                                            >
                                                {label(single.value === 'before' ? 'after' : 'before')}
                                            </Button>
                                        )}
                                        {onRefresh && (
                                            <Button variant="secondary" size="md" disabled={props.refreshDisabled}
                                                {...{ type: 'button', title: props.refreshLabel ?? t('actions.refresh'), onClick: onRefresh }}
                                                aria-label={props.refreshLabel ?? t('actions.refresh')}
                                            >
                                                <i class="icon-[lucide--refresh-cw] size-4" aria-hidden="true" />
                                                {props.refreshLabel}
                                            </Button>
                                        )}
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
                                    {preview?.placeholder}
                                    {imageEditor && panel('after')}
                                    {!imageEditor && activeMode === 'side' && (
                                        <>
                                            {panel('before')}
                                            {panel('after')}
                                        </>
                                    )}
                                    {!preview?.placeholder && !imageEditor && activeMode === 'single' && panel(singleOnly ? 'after' : props.cropSide ?? single.value)}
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
                                            <span class="ap-inspector-label">{label('before')}</span>
                                            <span class="ap-inspector-label ap-inspector-end">
                                                {label('after')}{status && <span role="status"> · {status}</span>}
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
                                <div class="ap-inspector-zoom-hud">
                                    <Button variant="secondary" size="icon"
                                        {...{ type: 'button', title: t('nodePreview.zoomOut'), onClick: () => scale(0.8) }}
                                        aria-label={t('nodePreview.zoomOut')}
                                    >
                                        −
                                    </Button>
                                    <Button variant={native.value ? 'primary' : 'secondary'} size="md"
                                        {...{ type: 'button', onClick: pixels }} aria-pressed={native.value}>
                                        {Math.round(zoom.value * 100) + '%'}
                                    </Button>
                                    <Button variant="secondary" size="icon"
                                        {...{ type: 'button', title: t('nodePreview.zoomIn'), onClick: () => scale(1.25) }}
                                        aria-label={t('nodePreview.zoomIn')}
                                    >
                                        +
                                    </Button>
                                    <Button variant="secondary" size="md" {...{ type: 'button', onClick: fit }}>
                                        {t('nodePreview.fit')}
                                    </Button>
                                </div>
                            </section>
                            </SplitterPanel>
                            <SplitterResizeHandle class="ap-inspector-splitter ap-inspector-splitter-x" disabled={narrow.value}
                                aria-label={t('nodePreview.adjustWidth')} />
                            <SplitterPanel defaultSize={narrow.value ? 42 : 27} minSize={20} maxSize={60}>
                            <SplitterGroup class="ap-inspector-info" direction="vertical" keyboardResizeBy={3}>
                                {analysis && <><SplitterPanel defaultSize={50} minSize={15} maxSize={75}>
                                <section id={panelId + '-analysis'}>
                                    <h3>{t('nodePreview.analysis')}</h3>
                                    {analysis}
                                </section>
                                </SplitterPanel>
                                <SplitterResizeHandle class="ap-inspector-splitter ap-inspector-splitter-y" aria-label={t('nodePreview.adjustHeight')} /></>}
                                <SplitterPanel defaultSize={analysis ? 50 : 100} minSize={25} maxSize={analysis ? 85 : 100}>
                                <section>
                                    <div class="ap-inspector-parameters-header">
                                        <h3>
                                            {t(parameters ? 'nodePreview.parameters' : 'nodePreview.status')}
                                        </h3>
                                        {onReset && (
                                            <Button variant="muted-textonly" size="icon-sm"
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
                        {!narrow.value && <>
                            <div class="ap-inspector-resize ap-inspector-resize-e" {...resizeBy('x')} />
                            <div class="ap-inspector-resize ap-inspector-resize-s" {...resizeBy('y')} />
                            <div class="ap-inspector-resize ap-inspector-resize-se" {...resizeBy('both')}
                                onDblclick={resetSize} />
                        </>}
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
            'tools',
            'analysis',
            'files',
            'fileValue',
            'onFileChange',
            'imageEditor',
            'cropLayer',
            'cropSide',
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
