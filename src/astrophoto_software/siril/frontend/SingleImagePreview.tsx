import { computed, defineComponent, onUnmounted, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import type { FrontendBundle } from '../../../frontend/src/bundles/types';
import { mountWidget } from '../../../frontend/src/host/mountWidget';
import { trackDomWidget } from '../../../frontend/src/host/domWidgetMounts';
import { sourcePath } from '../../../frontend/src/host/runFileNode';
import { canvasPreviewWidth, previewFactorLabels } from '../../../frontend/src/node_components/preview/settings';
import { ApiError, displayError } from '../../../frontend/src/api/client';
import { NodePreview } from '../../../frontend/src/node_components/preview/NodePreview';
import { useDisplaySettings } from '../../../frontend/src/node_components/preview/sessionSettings';
import { InfoTip, Inspector } from '../../../frontend/src/node_components/preview/Inspector';
import { updateNodeParameters, type ParameterValue, type PreviewField } from '../../../frontend/src/node_components/preview/nodeParameters';
import { loadNodeTranslations, nodeInputLabel, nodeInputTooltip } from '../../../frontend/src/i18n/nodeDefinitions';
import { usePreviewFactor } from '../../../frontend/src/node_components/preview/previewFactor';
import { sirilOptionLabel } from './optionLabels';
import { ComfySingleSelect } from '../../../frontend/src/shared/ComfySingleSelect';
import { Input, Switch } from '../../../frontend/src/shared/designSystem';
import { cancelPreview, renderSingleImagePreview, validatePreview, type Preview } from './api';
import { notifyHost } from '../../../frontend/src/host/notify';
import { errorText } from '../../../frontend/src/i18n/errorText';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

export function mountSingleImagePreview(
    host: ComfyApp, bundles: readonly FrontendBundle[], node: Node, owner: string,
    operation: string, fields: readonly PreviewField[], fingerprint: () => string,
) {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-siril-widget ap-siril-preview-widget';
    const content = document.createElement('div');
    content.className = 'ap-siril-preview-content';
    element.append(content);
    let height = 40;
    const widget = node.addDOMWidget('astrophoto_preview', 'astrophoto-single-image-preview', element, {
        serialize: false, hideOnZoom: false, getMinHeight: () => height, getMaxHeight: () => height,
    });
    widget.serialize = false;
    trackDomWidget(widget);

    const View = defineComponent(() => {
        const { locale, t } = useI18n();
        const id = useId();
        const expanded = ref(false);
        const resolution = usePreviewFactor(node, () => host.canvas);
        const displaySettings = useDisplaySettings(node);
        const isPilot = operation === 'asinh';
        const inspector = ref(false);
        const preview = shallowRef<Preview>();
        const status = ref<'empty' | 'invalid' | 'loading' | 'failed' | 'cancelled' | 'ready'>('empty');
        const shownKey = ref('');
        const currentKey = ref('');
        const refreshVersion = ref(0);
        const values = shallowRef<Record<string, unknown>>({});
        const defaults = Object.fromEntries(fields.map(field => [field.name, field.defaultValue]));
        let pending: AbortController | undefined;
        let validation: AbortController | undefined;
        let cancelRequest: AbortController | undefined;
        const activeJob = ref('');
        const cancelling = ref(false);
        const locked = () => !node.graph || !!(host.canvas?.read_only || host.canvas?.selectOnly);
        const scan = () => {
            currentKey.value = node.graph ? fingerprint() : '';
            const next = Object.fromEntries(fields.map(field => {
                const widget = node.widgets?.find(item => item.name === field.name);
                return [field.name, widget ? widget.value : field.defaultValue];
            }));
            if (fields.some(field => !Object.is(next[field.name], values.value[field.name]))) values.value = next;
        };
        const timer = window.setInterval(() => { if (expanded.value || inspector.value) scan(); }, 250);
        const validationTimer = window.setInterval(() => {
            const id = preview.value?.jobId;
            if ((!expanded.value && !inspector.value) || status.value !== 'ready' || !id || validation) return;
            const controller = new AbortController();
            validation = controller;
            void validatePreview(id, controller.signal).catch(error => {
                if (!controller.signal.aborted && error instanceof ApiError && ['PREVIEW_STALE', 'PREVIEW_NOT_FOUND', 'SOURCE_NOT_FOUND', 'SOURCE_UNREADABLE', 'SOURCE_CHANGED'].includes(error.code)) {
                    status.value = 'loading';
                    refreshVersion.value++;
                }
            }).finally(() => { if (validation === controller) validation = undefined; });
        }, 2000);
        function release(result?: Preview) {
            if (result?.before) URL.revokeObjectURL(result.before);
            if (result?.after) URL.revokeObjectURL(result.after);
        }
        onUnmounted(() => { clearInterval(timer); clearInterval(validationTimer); pending?.abort(); validation?.abort(); cancelRequest?.abort(); release(preview.value); });

        function update(changes: Record<string, ParameterValue>) {
            updateNodeParameters(node, host.canvas, changes);
            scan();
        }
        const reset = fields.length ? () => update(defaults) : undefined;
        const stale = computed(() => !!preview.value && shownKey.value !== currentKey.value);

        async function refresh() {
            pending?.abort();
            scan();
            const input = node.graph && node.getInputNode(0);
            const link = node.graph && node.getInputLink(0);
            if (!input || !link) { status.value = 'empty'; return; }
            const hasReference = ['linear_match', 'epf', 'sb', 'wiener', 'rl', 'arithmetic'].includes(operation);
            const referenceSlot = ['sb', 'wiener', 'rl'].includes(operation) ? 2 : 1;
            const reference = hasReference && node.graph ? node.getInputNode(referenceSlot) : null;
            const referenceLink = hasReference && node.graph ? node.getInputLink(referenceSlot) : null;
            if (['linear_match', 'rl'].includes(operation) && (!reference || !referenceLink)) { status.value = 'empty'; return; }
            if (operation === 'arithmetic' && ['add_image', 'sub_image', 'mul_image', 'div_image', 'scaled_divide'].includes(String(values.value.operation)) && (!reference || !referenceLink)) { status.value = 'empty'; return; }
            const parameters: Record<string, ParameterValue> = {};
            for (const field of fields) {
                const value = values.value[field.name];
                if (typeof value !== typeof field.defaultValue ||
                    (typeof value === 'number' && !Number.isFinite(value)) ||
                    (field.options && !field.options.includes(value as string))) {
                    status.value = 'invalid';
                    return;
                }
                parameters[field.name] = value as ParameterValue;
            }
            if (operation === 'fill') {
                parameters.rectangle = String(node.widgets?.find(item => item.name === 'rectangle')?.value ?? '[]');
            }
            const controller = new AbortController();
            pending = controller;
            activeJob.value = '';
            cancelling.value = false;
            const key = currentKey.value;
            const factor = isPilot ? 1 : resolution.factor.value;
            const displayFactor = displaySettings.factor.value;
            const displayLinked = displaySettings.linked.value;
            status.value = 'loading';
            try {
                const path = await sourcePath(host, input, 'IMAGE_PATH', link.origin_slot);
                const useReference = (operation !== 'arithmetic' || ['add_image', 'sub_image', 'mul_image', 'div_image', 'scaled_divide'].includes(String(values.value.operation))) &&
                    (operation !== 'epf' || values.value.mode === 'guided');
                const referencePath = useReference && reference && referenceLink ? await sourcePath(host, reference, 'IMAGE_PATH', referenceLink.origin_slot) : undefined;
                if (controller.signal.aborted) return;
                const result = await renderSingleImagePreview(operation, path, owner, parameters, controller.signal, factor, referencePath,
                    isPilot ? { display_factor: displayFactor, display_linked: displayLinked } : undefined,
                    id => { if (!controller.signal.aborted) activeJob.value = id; });
                scan();
                if (result.state === 'cancelled') {
                    release(result);
                    release(preview.value);
                    preview.value = undefined;
                    activeJob.value = '';
                    cancelling.value = false;
                    status.value = 'cancelled';
                    return;
                }
                activeJob.value = '';
                cancelling.value = false;
                if (controller.signal.aborted || key !== currentKey.value || (!isPilot && factor !== resolution.factor.value) ||
                    (isPilot && (displayFactor !== displaySettings.factor.value || displayLinked !== displaySettings.linked.value)) || result.state !== 'ready' || !result.after) {
                    release(result);
                    if (!controller.signal.aborted && key === currentKey.value) status.value = 'failed';
                    return;
                }
                release(preview.value);
                preview.value = result;
                shownKey.value = key;
                status.value = 'ready';
            } catch (error) {
                if (!controller.signal.aborted) {
                    activeJob.value = '';
                    cancelling.value = false;
                    status.value = error instanceof ApiError && error.code === 'PREVIEW_CANCELLED' ? 'cancelled' : 'failed';
                }
            }
        }
        async function cancelCurrent() {
            const id = activeJob.value;
            if (!id || cancelling.value) return;
            cancelling.value = true;
            const controller = new AbortController();
            cancelRequest = controller;
            try {
                const result = await cancelPreview(id, controller.signal);
                if (result.state === 'ready' || result.state === 'failed') {
                    cancelling.value = false;
                    return;
                }
                if (!result.cancel_requested) {
                    cancelling.value = false;
                    notifyHost('warning', t('nodePreview.cancelUnconfirmed'), { description: t('nodePreview.cancelUnconfirmedHint') });
                }
            } catch (error) {
                if (!controller.signal.aborted) {
                    cancelling.value = false;
                    notifyHost('warning', t('nodePreview.cancelUnconfirmed'), { description: errorText(t, displayError(error)) });
                }
            } finally {
                if (cancelRequest === controller) cancelRequest = undefined;
            }
        }

        watch([expanded, inspector, currentKey, resolution.factor, displaySettings.factor, displaySettings.linked, refreshVersion], ([canvasOpen, inspectorOpen], _, onCleanup) => {
            pending?.abort();
            if (inspectorOpen) void loadNodeTranslations();
            if ((!canvasOpen && !inspectorOpen) || !currentKey.value) return;
            const timer = window.setTimeout(() => void refresh(), 500);
            onCleanup(() => clearTimeout(timer));
        });

        return () => {
            const lang = locale.value === 'zh' ? 1 : 0;
            const tr = (zh: string, en: string) => lang ? zh : en;
            const message = status.value === 'loading' ? tr('正在生成预览', 'Generating preview')
                : status.value === 'cancelled' ? t('nodePreview.cancelled')
                    : status.value === 'failed' ? tr('预览失败，请检查上游结果。', 'Preview failed. Check the upstream result.')
                    : status.value === 'invalid' ? errorText(t, 'INVALID_SIRIL_PARAMETERS')
                    : status.value === 'empty' ? tr('请连接可用的上游图像。', 'Connect an available upstream image.')
                        : stale.value ? tr('正在更新预览', 'Updating preview') : '';
            const result = preview.value;
            const dimensions = result?.inputFactor && result.width && result.height
                ? `${t(previewFactorLabels[result.inputFactor])} · ${result.width} × ${result.height}` : '';
            const badge = [preview.value && status.value !== 'ready' ? tr('上次预览', 'Previous preview') : message, dimensions]
                .filter(Boolean).join(' · ');
            const parameters = fields.length ? <div class="ap-inspector-fields">{fields.map(field => {
                const fieldLocked = locked() || (operation === 'background' && ((field.name === 'degree' && values.value.model !== 'Polynomial') || (field.name === 'smooth' && values.value.model !== 'RBF'))) ||
                    (operation === 'rmgreen' && field.name === 'amount' && !['maximum_mask', 'additive_mask'].includes(String(values.value.method))) ||
                    (operation === 'denoise' && ['iterations', 'rho'].includes(field.name) && values.value.mode !== 'sos') ||
                    (operation === 'epf' && field.name === 'spatial' && values.value.mode !== 'bilateral') ||
                    (operation === 'wavelet' && /^weight[1-6]$/.test(field.name) && Number(field.name.slice(-1)) > Number(values.value.layers)) ||
                    (operation === 'rl' && ((field.name === 'step' && values.value.method !== 'gradient') || (field.name === 'alpha' && values.value.regularization === 'none') || (field.name === 'stop' && !values.value.stop_enabled))) ||
                    (operation === 'arithmetic' && ((field.name === 'scalar' && !['multiply', 'scaled_divide'].includes(String(values.value.operation))) || (field.name === 'offset' && values.value.operation !== 'offset'))) ||
                    (operation === 'threshold' && ((field.name === 'low' && values.value.mode === 'upper') || (field.name === 'high' && values.value.mode === 'lower')));
                const label = nodeInputLabel(node.comfyClass ?? '', field.name, locale.value, field.label);
                const help = nodeInputTooltip(node.comfyClass ?? '', field.name, locale.value, field.tooltip);
                const heading = <span>{label}{help && <> <InfoTip text={help} /></>}</span>;
                const value = values.value[field.name];
                if (field.options) return <label key={field.name}>
                    {heading}
                    <ComfySingleSelect id={id + '-' + field.name} label={label} value={String(value)} disabled={fieldLocked}
                        options={field.options.map(option => ({ value: option, label: sirilOptionLabel(node.comfyClass ?? '', field.name, option, lang ? 'zh' : 'en') }))}
                        onChange={next => update({ [field.name]: next })} />
                </label>;
                if (typeof field.defaultValue === 'boolean') return <label class="ap-inspector-toggle" key={field.name}>
                    {heading}
                    <Switch aria-label={label} modelValue={Boolean(value)} disabled={fieldLocked}
                        onUpdate:modelValue={(next: boolean) => update({ [field.name]: next })} />
                </label>;
                return <label key={field.name}>{heading}
                    <Input {...{ 'aria-label': label, type: 'number', step: 'any', disabled: fieldLocked }} modelValue={String(value)}
                        onUpdate:modelValue={(next: string | number | undefined) => {
                            if (next !== '' && next !== undefined && Number.isFinite(Number(next))) update({ [field.name]: Number(next) });
                        }} />
                </label>;
            })}</div> : undefined;
            return <>
                <NodePreview expanded={expanded.value} images={preview.value} status={message} badge={badge || undefined}
                    factor={isPilot ? undefined : resolution.factor.value} factorDisabled={locked()} onFactorChange={isPilot ? undefined : resolution.change}
                    displayFactor={isPilot ? displaySettings.factor.value : undefined}
                    onDisplayFactorChange={isPilot ? value => { displaySettings.factor.value = value; } : undefined}
                    displayLinked={isPilot ? displaySettings.linked.value : undefined}
                    onDisplayLinkedChange={isPilot ? value => { displaySettings.linked.value = value; } : undefined}
                    imageClassName="ap-siril-main" onToggle={() => {
                        expanded.value = !expanded.value;
                        if (expanded.value) scan();
                    }}
                    onCompare={() => { if (preview.value) { scan(); inspector.value = true; } }}
                    onCancel={status.value === 'loading' && activeJob.value ? cancelCurrent : undefined}
                    cancelling={cancelling.value}
                    onReset={reset} />
                {inspector.value && <Inspector preview={preview.value} title={node.title} status={message || undefined}
                    parameters={parameters} onReset={reset} onClose={() => { inspector.value = false; }} />}
            </>;
        };
    });
    const dispose = mountWidget(host, content, View, {}, bundles);
    const resize = new ResizeObserver(() => {
        if (!node.graph || !content.offsetHeight || height === content.offsetHeight) return;
        height = content.offsetHeight;
        node.setSize([node.size[0], node.computeSize()[1]]);
        node.setDirtyCanvas(true, true);
    });
    resize.observe(content, { box: 'border-box' });
    const remove = widget.onRemove;
    widget.onRemove = () => { resize.disconnect(); dispose(); remove?.call(widget); };
    node.setSize([Math.max(node.size[0], canvasPreviewWidth() + 8 + 2 * widget.margin), node.size[1]]);
}
