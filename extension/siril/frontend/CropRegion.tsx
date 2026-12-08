import { defineComponent, watch, onScopeDispose, ref, shallowRef } from 'vue';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { mountWidget } from '../../../frontend/src/host/mountWidget';
import { trackDomWidget } from '../../../frontend/src/host/domWidgetMounts';
import { retireNodeResultScope } from '../../../frontend/src/host/nodeResultScope';
import { watchLocale } from '../../../frontend/src/host/locale';
import { sourcePath } from '../../../frontend/src/host/runFileNode';
import { isRecord, requestJson } from '../../../frontend/src/api/client';
import { Button } from '../../../frontend/src/shared/designSystem';
import { ComfySingleSelect } from '../../../frontend/src/shared/ComfySingleSelect';
import { NodePreview } from '../../../frontend/src/node_components/preview/NodePreview';
import { Inspector } from '../../../frontend/src/node_components/preview/Inspector';
import { usePreviewFactor } from '../../../frontend/src/node_components/preview/previewFactor';
import { renderCandidate, type Preview as DisplayPreview } from './api';
import './cropRegion.css';

type WidgetFactory = NonNullable<Awaited<ReturnType<NonNullable<
    Parameters<ComfyApp['registerExtension']>[0]['getCustomWidgets']>>>>[string];
type Region = [number, number, number, number];
type Preview = { width: number; height: number; period: number; url: string; frames: string[]; frame: string; maxRegion?: number };

export function pointInImage(clientX: number, clientY: number, bounds: Pick<DOMRect, 'left' | 'top' | 'width' | 'height'>,
                             width: number, height: number) {
    return [(clientX - bounds.left) * width / bounds.width, (clientY - bounds.top) * height / bounds.height];
}

function valid(region: Region, image: Preview) {
    const [x, y, w, h] = region;
    return region.every(v => Number.isSafeInteger(v) && v % image.period === 0)
        && x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= image.width && y + h <= image.height
        && (!image.maxRegion || (w <= image.maxRegion && h <= image.maxRegion));
}

export const cropRegionWidget = (host: ComfyApp, newPreviewOwner: () => string): WidgetFactory => (node, name) => {
    const region = shallowRef<Region>();
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-crop';
    let height = 65;
    const widget = node.addDOMWidget(name, 'astrophoto-crop', element, {
        getMinHeight: () => height,
        getHeight: () => height,
        getValue: () => JSON.stringify(region.value ?? []),
        setValue: value => {
            try {
                const parsed: unknown = JSON.parse(String(value));
                region.value = Array.isArray(parsed) && parsed.length === 4 && parsed.every(Number.isSafeInteger)
                    ? parsed as Region : undefined;
            } catch { region.value = undefined; }
        },
    });
    trackDomWidget(widget);
    const View = defineComponent(() => {
        const locale = ref<'zh' | 'en'>('en');
        const tr = (zh: string, en: string) => locale.value === 'zh' ? zh : en;
        const stop = watchLocale(host, element, value => { locale.value = value; });
        const image = shallowRef<Preview>();
        const expanded = ref(true);
        const resolution = usePreviewFactor(node, () => host.canvas);
        const owner = newPreviewOwner();
        const inspector = ref(false);
        const status = ref<'idle' | 'loading' | 'missing' | 'failed'>('idle');
        let pending: AbortController | undefined;
        let displayPreview: DisplayPreview | undefined;
        const release = (preview?: DisplayPreview) => {
            if (preview?.before) URL.revokeObjectURL(preview.before);
            if (preview?.after) URL.revokeObjectURL(preview.after);
        };
        let activeDrag: { start: number[]; region: Region; handle: string } | undefined;
        const locked = () => !!(host.canvas?.read_only || host.canvas?.selectOnly);
        const update = (next: Region, commit = true) => {
            if (locked()) return;
            region.value = next;
            if (commit) node.graph?.change();
        };
        const fullRegion = ({ width, height, period, maxRegion }: Preview): Region => {
            if (maxRegion) {
                const w = Math.min(width, maxRegion), h = Math.min(height, maxRegion);
                return [Math.floor((width - w) / 2), Math.floor((height - h) / 2), w, h];
            }
            return [0, 0, width - width % period, height - height % period];
        };
        async function reload(frame?: string, preserveImage = false) {
            pending?.abort();
            activeDrag = undefined;
            const controller = new AbortController();
            pending = controller;
            if (!preserveImage) {
                image.value = undefined;
                release(displayPreview);
                displayPreview = undefined;
            }
            const connections = [0, 1].flatMap(index => {
                const link = node.getInputLink(index);
                const upstream = link && node.getInputNode(index);
                return upstream && link ? [{ upstream, index, slot: link.origin_slot }] : [];
            });
            if (connections.length !== 1) { status.value = 'idle'; return; }
            status.value = 'loading';
            const { upstream, index, slot } = connections[0];
            const kind = index === 0 ? 'file' : 'folder';
            try {
                const source = await sourcePath(host, upstream, index === 0 ? 'IMAGE_PATH' : 'FOLDER_PATH', slot);
                const data = await requestJson('/astrophoto/v1/siril/crop-preview', 'POST',
                    { source, kind, ...(frame ? { frame } : {}) }, controller.signal);
                if (controller.signal.aborted) return;
                if (!isRecord(data) || typeof data.width !== 'number' || typeof data.height !== 'number'
                    || typeof data.cfa_period !== 'number' || typeof data.path !== 'string'
                    || typeof data.frame !== 'string' || !Array.isArray(data.frames)) throw new Error('preview');
                const result = await renderCandidate('autostretch', data.path, owner, {}, controller.signal, resolution.factor.value, undefined, true);
                if (controller.signal.aborted || result.state !== 'ready' || !result.after) {
                    release(result);
                    if (!controller.signal.aborted) throw new Error('preview failed');
                    return;
                }
                release(displayPreview);
                displayPreview = result;
                const starRegion = node.comfyClass === 'AstroPhotoSiril_star_psf';
                const period = starRegion || node.comfyClass === 'AstroPhotoSiril_fill' ? 1 : data.cfa_period;
                image.value = { width: data.width, height: data.height, period, url: result.after,
                    frames: data.frames, frame: data.frame, ...(starRegion ? { maxRegion: 300 } : {}) };
                if (!region.value) update(fullRegion(image.value));
                status.value = 'idle';
            } catch (error) {
                if (!controller.signal.aborted)
                    status.value = error instanceof Error && error.message === 'SOURCE_UNAVAILABLE' ? 'missing' : 'failed';
            }
        }
        const connectionsChanged = node.onConnectionsChange;
        node.onConnectionsChange = function (...args) {
            connectionsChanged?.apply(this, args);
            queueMicrotask(() => { void reload(); });
        };
        const configured = node.onConfigure;
        node.onConfigure = function (...args) {
            configured?.apply(this, args);
            queueMicrotask(() => { void reload(); });
        };
        const executed = (event: CustomEvent) => {
            if ([0, 1].some(index => String(node.getInputNode(index)?.id) === String(event.detail?.node)))
                queueMicrotask(() => { void reload(image.value?.frame && image.value.frames.length ? image.value.frame : undefined); });
        };
        host.api.addEventListener('executed', executed);
        let inputKey = '';
        const timer = window.setInterval(() => {
            const key = [0, 1].map(index => {
                const upstream = node.getInputNode(index);
                const link = node.getInputLink(index);
                return upstream && link ? `${upstream.id}:${link.origin_slot}:${(upstream.widgets ?? []).map(item => {
                    try { return JSON.stringify(item.value); } catch { return String(item.value); }
                }).join('|')}` : '';
            }).join(';');
            if (key !== inputKey) { inputKey = key; void reload(); }
        }, 500);
        onScopeDispose(() => {
            clearInterval(timer);
            pending?.abort();
            release(displayPreview);
            retireNodeResultScope(owner);
            stop();
            host.api.removeEventListener('executed', executed);
        });
        const onPointer = (event: PointerEvent, latest: Preview) => {
            if (event.type !== 'pointerdown' && !activeDrag) return;
            const surface = event.currentTarget as HTMLElement;
            const point = pointInImage(event.clientX, event.clientY, surface.getBoundingClientRect(), latest.width, latest.height);
            if (event.type === 'pointerdown') {
                if (locked() || !region.value || !valid(region.value, latest) || event.button !== 0) return;
                const handle = (event.target as HTMLElement).dataset.handle;
                if (!handle) return;
                activeDrag = { start: point, region: region.value, handle };
                surface.setPointerCapture(event.pointerId);
                event.preventDefault();
            } else if (activeDrag && event.type === 'pointermove') {
                const { start, region: original, handle } = activeDrag;
                const p = latest.period;
                const dx = Math.round((point[0] - start[0]) / p) * p;
                const dy = Math.round((point[1] - start[1]) / p) * p;
                const maxX = latest.width - latest.width % p, maxY = latest.height - latest.height % p;
                const limit = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));
                let [x, y, w, h] = original;
                if (handle === 'move') {
                    x = limit(x + dx, 0, maxX - w);
                    y = limit(y + dy, 0, maxY - h);
                } else {
                    if (handle.includes('w')) { const left = limit(x + dx, 0, x + w - p); w += x - left; x = left; }
                    if (handle.includes('n')) { const top = limit(y + dy, 0, y + h - p); h += y - top; y = top; }
                    if (handle.includes('e')) w = limit(w + dx, p, maxX - x);
                    if (handle.includes('s')) h = limit(h + dy, p, maxY - y);
                }
                update([x, y, w, h], false);
            } else if (activeDrag && event.type === 'pointerup') {
                activeDrag = undefined;
                node.graph?.change();
            } else if (activeDrag && event.type === 'pointercancel') {
                update(activeDrag.region, false);
                activeDrag = undefined;
            }
            event.stopPropagation();
        };
        const badge = () => {
            const result = displayPreview;
            if (!result?.inputFactor || !result.width || !result.height) return undefined;
            const label = result.inputFactor === 1 ? tr('原图', 'Original') : '1/' + result.inputFactor;
            return [status.value === 'loading' ? tr('正在更新预览', 'Updating preview') : '', label,
                result.width + ' × ' + result.height].filter(Boolean).join(' · ');
        };
        watch(resolution.factor, () => {
            const current = image.value;
            void reload(current?.frames.length ? current.frame : undefined, true);
        });

        return () => {
            const current = image.value;
            const box = region.value;
            const isValid = current && box && valid(box, current);
            const surface = (large = false) => current ? <div class={`ap-crop-surface${large ? ' ap-crop-editor' : ''}`} style={{ aspectRatio: `${current.width} / ${current.height}`,
                '--ap-crop-max-width': `${280 * current.width / current.height}px`, '--ap-crop-dialog-width': `${100 * current.width / current.height}cqh` }}
                onPointerdown={e => onPointer(e, current)} onPointermove={e => onPointer(e, current)}
                onPointerup={e => onPointer(e, current)} onPointercancel={e => onPointer(e, current)}>
                <img src={current.url} draggable={false} alt={node.comfyClass === 'AstroPhotoSiril_star_psf' ? tr('选择星点的图像', 'Image for star selection') : node.comfyClass === 'AstroPhotoSiril_fill' ? tr('待填充图像', 'Image to fill') : tr('待裁剪图像', 'Image to crop')} />
                {isValid && box && <div class="ap-crop-box" data-handle="move" style={{
                    left: `${box[0] / current.width * 100}%`, top: `${box[1] / current.height * 100}%`,
                    width: `${box[2] / current.width * 100}%`, height: `${box[3] / current.height * 100}%`,
                }}>{['n', 's', 'e', 'w', 'nw', 'ne', 'sw', 'se'].map(handle =>
                    <span key={handle} data-handle={handle} class={`ap-crop-handle ap-crop-${handle}`} />)}</div>}
            </div> : undefined;
            const coordinates = () => current && box && <div class="ap-crop-coordinates">
                {['X', 'Y', tr('宽度', 'Width'), tr('高度', 'Height')].map((label, index) => <label key={index}>
                    {label}<input type="number" value={box[index]} step={current.period} disabled={locked()}
                        onChange={event => {
                            const value = (event.currentTarget as HTMLInputElement).valueAsNumber;
                            if (!Number.isSafeInteger(value)) return;
                            const next: Region = [...box]; next[index] = value; update(next);
                        }} />
                </label>)}
            </div>;
            const frameSelect = (location: string) => !!current?.frames.length && <ComfySingleSelect id={`crop-frame-${node.id}-${location}`}
                label={tr('预览参考帧', 'Preview frame')} value={current.frame}
                options={current.frames.map(frame => ({ value: frame, label: frame }))}
                onChange={frame => void reload(frame)} />;
            const message = status.value === 'loading' ? tr('正在加载预览…', 'Loading preview…')
                : status.value === 'missing' ? tr('请先运行上游节点', 'Run the upstream node first')
                : status.value === 'failed' ? tr('无法读取 FITS 预览', 'Could not load the FITS preview')
                : tr('连接一个文件或文件夹', 'Connect one file or folder');
            return <>
                {frameSelect('canvas')}
                <NodePreview expanded={expanded.value} status={message} content={surface()}
                    factor={resolution.factor.value} factorDisabled={locked()} onFactorChange={resolution.change}
                    badge={badge()}
                    onToggle={() => { expanded.value = !expanded.value; }}
                    onCompare={() => { if (current) inspector.value = true; }}
                    onReset={current ? () => update(fullRegion(current)) : undefined} />
                {coordinates()}
                {inspector.value && current && <Inspector title={node.title} preview={{ width: current.width, height: current.height }}
                    imageEditor={surface(true)} parameters={<div class="ap-crop-dialog-parameters">{frameSelect('dialog')}{coordinates()}
                        {current.period > 1 && <small>{tr(`CFA 选区按 ${current.period} 像素对齐`, `CFA crop aligns to ${current.period} pixels`)}</small>}
                        {box && !isValid && <small role="status">{tr('请调整选区，使其符合图像边界和像素网格', 'Adjust the crop to fit the image and pixel grid')}</small>}
                    </div>}
                    onReset={() => update(fullRegion(current))} onClose={() => { inspector.value = false; }} />}
                {current && current.period > 1 && <small>{tr(`CFA 选区按 ${current.period} 像素对齐`, `CFA crop aligns to ${current.period} pixels`)}</small>}
                {current && box && !isValid && <div role="status">
                    {tr('请调整选区，使其符合图像边界和像素网格', 'Adjust the crop to fit the image and pixel grid')}
                    <Button variant="secondary" size="sm" disabled={locked()} {...{ onClick: () => update(fullRegion(current)) }}>
                        {tr('重置选区', 'Reset region')}
                    </Button>
                </div>}
            </>;
        };
    });
    const dispose = mountWidget(host, element, View, {});
    const observer = new ResizeObserver(() => {
        const next = Math.max(65, element.scrollHeight);
        if (height !== next && node.graph) {
            height = next;
            node.setSize([node.size[0], node.computeSize()[1]]);
        }
    });
    observer.observe(element);
    const removed = widget.onRemove;
    widget.onRemove = () => { observer.disconnect(); dispose(); removed?.call(widget); };
    return { widget };
};
