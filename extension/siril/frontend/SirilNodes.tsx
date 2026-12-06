import { notifyHost } from '../../../frontend/src/host/notify';
import { computed, defineComponent, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import type { FrontendBundle } from '../../../frontend/src/bundles/types';
import { mountWidget } from '../../../frontend/src/host/mountWidget';
import { normalizeLocale } from '../../../frontend/src/i18n';
import { watchLocale } from '../../../frontend/src/host/locale';
import { attachNodeResultScope } from '../../../frontend/src/host/nodeResultScope';
import { mountSingleImagePreview } from './SingleImagePreview';
import { mountCommonNodePreview } from './CommonNodePreview';
import { sirilOptionLabel } from './optionLabels';
import { previewFields, updateNodeParameters, type PreviewField } from '../../../frontend/src/features/nodes/preview/nodeParameters';
import { cropRegionWidget } from './CropRegion';
import { trackDomWidget } from '../../../frontend/src/host/domWidgetMounts';
import { displayError, isRecord, requestJson } from '../../../frontend/src/api/client';
import { ComfySingleSelect } from '../../../frontend/src/shared/ComfySingleSelect';
import { canvasPreviewWidth, previewFactorLabels } from '../../../frontend/src/features/nodes/preview/settings';
import { useStorageAction } from '../../../frontend/src/features/storage/useStorageAction';
import {
    collectFormalOutput,
    getCommands,
    type SirilCommand,
    renderCandidate,
    validatePreview,
    type Parameters as SirilParameters,
    type Preview,
} from './api';
import { InfoTip, Inspector } from '../../../frontend/src/features/nodes/preview/Inspector';
import { usePreviewFactor } from './previewFactor';
import { useDisplaySettings } from '../../../frontend/src/features/nodes/preview/sessionSettings';
import { NodePreview } from '../../../frontend/src/features/nodes/preview/NodePreview';
import { Button, Input, Switch } from '../../../frontend/src/shared/designSystem';

type Extension = Parameters<ComfyApp['registerExtension']>[0];
type Node = Parameters<NonNullable<Extension['nodeCreated']>>[0];
type Formal = { asset: string; path: string; key: string; receiptSource: string; observedSource: string; verifiedSource?: string; mono?: boolean };
const executionResults = new WeakMap<Node, Formal>();
const formalOutputs = new WeakMap<Node, string[]>();
const descriptors = new WeakMap<Node, SirilCommand>();
const currentScopes = new WeakMap<Node, string>();
const previewActions = new WeakMap<Node, () => void>();
const pendingPreviewActions = new WeakSet<Node>();
const COMMAND_RETRY_MS = 1000;
const COMMAND_RETRY_MAX_MS = 10000;
export function requestSirilPreview(node: Node) {
    if (node.comfyClass !== 'AstroPhotoSirilAutoStretch') return;
    const run = previewActions.get(node);
    if (run) run();
    else pendingPreviewActions.add(node);
}
export function updateBadPixelOutputLabels(node: Node, locale: 'zh' | 'en') {
    const single = !!node.getInputLink(0);
    const batch = !!node.getInputLink(1);
    if (node.comfyClass === 'AstroPhotoSirilBadPixelRepair' || node.comfyClass === 'AstroPhotoSirilCalibration') {
        const calibration = node.comfyClass === 'AstroPhotoSirilCalibration';
        const inputLabels = calibration
            ? (locale === 'zh' ? ['待校准 · 文件路径', '待校准 · 文件夹路径'] : ['To calibrate · File path', 'To calibrate · Folder path'])
            : (locale === 'zh' ? ['待修复 · 文件路径', '待修复 · 文件夹路径'] : ['To repair · File path', 'To repair · Folder path']);
        const outputLabels = calibration
            ? (locale === 'zh' ? ['校准结果 · 文件路径', '校准结果 · 文件夹路径'] : ['Calibrated · File path', 'Calibrated · Folder path'])
            : (locale === 'zh' ? ['修复结果 · 文件路径', '修复结果 · 文件夹路径'] : ['Repaired · File path', 'Repaired · Folder path']);
        const unavailable = locale === 'zh' ? '（不可用）' : ' (unavailable)';
        const conflict = locale === 'zh' ? '（请只连接一个输入）' : ' (connect only one input)';
        for (const index of [0, 1]) {
            const otherConnected = index === 0 ? batch : single;
            if (node.inputs?.[index]) node.inputs[index].label = inputLabels[index] + (single && batch ? conflict : otherConnected ? unavailable : '');
            if (node.outputs?.[index]) node.outputs[index].label = outputLabels[index] + (otherConnected ? unavailable : '');
        }
        node.setDirtyCanvas(true, true);
        return;
    }
}
type CliOutput = { paths: (string | null)[]; graphKey: string };
const cliOutputs = new WeakMap<Node, CliOutput>();
function cliState(node: Node) {
    const visited = new Set<Node>();
    function state(current: Node): unknown {
        if (visited.has(current)) return null;
        visited.add(current);
        return [current.id, current.comfyClass, current.widgets?.filter(widget => !widget.name.startsWith('astrophoto_'))
            .map(widget => [widget.name, widget.value]),
        (current.inputs ?? []).map((_, index) => {
            const input = current.getInputNode(index);
            return input ? [current.getInputLink(index)?.origin_slot, state(input), cliOutputs.get(input)?.paths[current.getInputLink(index)?.origin_slot ?? -1]] : null;
        })];
    }
    return JSON.stringify(state(node));
}

function previewOwner() {
    const values = crypto.getRandomValues(new Uint8Array(16));
    values[6] = (values[6] & 15) | 64;
    values[8] = (values[8] & 63) | 128;
    const hex = Array.from(values, (byte) => byte.toString(16).padStart(2, '0')).join('');
    return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-');
}

function values(node: Node, command: SirilCommand): SirilParameters | null {
    const result: SirilParameters = {};
    for (const parameter of command.parameters) {
        const widget = node.widgets?.find(item => item.name === parameter.name);
        const value = widget ? widget.value : parameter.default;
        if (typeof parameter.default === 'boolean') {
            if (typeof value !== 'boolean') return null;
        } else if (typeof value !== 'number' || !Number.isFinite(value) ||
            (parameter.min !== null && value < parameter.min) ||
            (parameter.max !== null && value > parameter.max) ||
            (command.id === 'gauss' && parameter.name === 'sigma' && value === 0)) return null;
        result[parameter.name] = value as number | boolean;
    }
    return result;
}

function parameterKey(command: SirilCommand, parameters: SirilParameters, mono = false) {
    return JSON.stringify(Object.fromEntries(command.parameters.map(parameter => [
        parameter.name, mono && parameter.rgb_only ? false : parameters[parameter.name],
    ])));
}

function sourceId(node: Node, visited = new Set<Node>()): string {
    if (visited.has(node)) return '';
    visited.add(node);
    const input = node.getInputNode(0);
    if (input?.comfyClass === 'AstroPhotoFileSource' && node.getInputLink(0)?.origin_slot === 0)
        return String(input.widgets?.find(widget => widget.name === 'source')?.value || '');
    const cliOutput = input && cliOutputs.get(input);
    if (cliOutput) {
        const current = cliState(input);
        if (current === cliOutput.graphKey) return cliOutput.paths[node.getInputLink(0)?.origin_slot ?? -1] ?? "";
    }
    const command = input && descriptors.get(input);
    if (input && command?.preview) {
        const result = executionResults.get(input);
        const parameters = values(input, command);
        if (
            result?.verifiedSource &&
            parameters && result.key === parameterKey(command, parameters, result.mono) &&
            result.verifiedSource === sourceId(input, visited)
        )
            return result.path;
    }
    return '';
}

export function inspectSirilInput(node: Node) {
    const command = descriptors.get(node);
    const source = sourceId(node);
    const result = executionResults.get(node);
    const parameters = command ? values(node, command) : {};
    if (!parameters) throw new Error('INVALID_SIRIL_PARAMETERS');
    return { source, parameters, formal_id: result?.asset, provenance: [], resultScope: currentScopes.get(node),
        supported: node.comfyClass === 'AstroPhotoSirilAutoStretch' };
}

function release(preview?: Preview, keep?: Preview) {
    if (preview?.before && preview.before !== keep?.before) URL.revokeObjectURL(preview.before);
    if (preview?.after && preview.after !== keep?.after) URL.revokeObjectURL(preview.after);
}

type PreviewProps = { node: Node; command: SirilCommand; execution: EventTarget; canvas: () => ComfyApp['canvas'] };
const SirilPreview = defineComponent(
    (props: PreviewProps) => {
        const { locale, t } = useI18n();
        const { node, command, execution, canvas } = props;
        const defaults = Object.fromEntries(command.parameters.map(parameter => [parameter.name, parameter.default]));
        const reset = command.parameters.length ? () => updateParameters(defaults) : undefined;
        const owner = currentScopes.get(node) ?? previewOwner();
        const expanded = ref(command.id !== 'autostretch');
        const resolutionSetting = usePreviewFactor(node, canvas);
        const displaySettings = useDisplaySettings(node);
        const inspector = ref(false);
        const refresh = ref(0);
        const manualPreview = command.id === 'autostretch';
        const initialParameters = values(node, command);
        const data = shallowRef({
            asset: '',
            key: initialParameters ? parameterKey(command, initialParameters) : null as string | null,
            formal: '',
            connected: false,
        });
        const preview = shallowRef<Preview>();
        const retained = shallowRef<{ asset: string; result: Preview }>();
        const provisional = shallowRef<{ asset: string; result: Preview }>();
        let recent: { asset: string; result: Preview } | undefined;
        const clearProvisional = (keep?: Preview) => {
            release(provisional.value?.result, keep);
            provisional.value = undefined;
        };
        const clearImages = () => {
            clearProvisional();
            release(retained.value?.result);
            release(recent?.result);
            retained.value = undefined;
            recent = undefined;
        };
        onUnmounted(clearImages);
        watch(() => preview.value?.error, code => {
            if (code && code !== 'INVALID_SIRIL_PARAMETERS') notifyHost('error', t('siril.states.' + code, t('errors.unknown')));
        });
        const frameInfo = shallowRef<{ asset: string; channels?: number }>();
        const previewKey = ref('');
        const pending = ref(false);
        const outputs = shallowRef<string[]>();
        const collected = shallowRef(new Set<string>());
        const collect = useStorageAction();
        watch(collect.error, code => { if (code) notifyHost('error', t('siril.states.' + code, t('errors.unknown'))); });
        const reload = () => {
            refresh.value += 1;
        };

        const scan = () => {
            // nodeCreated can run before LiteGraph attaches a new node to a graph.
            if (!node.graph) return;
            const asset = sourceId(node);
            outputs.value = manualPreview ? undefined : formalOutputs.get(node);
            const parameters = values(node, command);
            const key = parameters ? parameterKey(command, parameters) : null;
            const result = executionResults.get(node);
            const monoSource = frameInfo.value?.asset === asset && frameInfo.value?.channels === 1;
            const formalKey = monoSource && parameters ? parameterKey(command, parameters, true) : key;
            const formal = !manualPreview && asset && key !== null && (result?.key === key || result?.key === formalKey) &&
                (result.receiptSource === asset || result.observedSource === asset)
                ? result.asset
                : '';
            const connected = node.isInputConnected(0);
            const previous = data.value;
            if (previous.asset !== asset || previous.key !== key || previous.formal !== formal || previous.connected !== connected) {
                data.value = { asset, key, formal, connected };
            }
        };
        watch(
            () => props.node,
            (_, __, onCleanup) => {
                const timer = window.setInterval(scan, 200);
                execution.addEventListener('changed', scan);
                scan();
                onCleanup(() => {
                    clearInterval(timer);
                    execution.removeEventListener('changed', scan);
                });
            },
            { immediate: true },
        );

        const requestKey = computed(() => {
            const { asset, key, formal } = data.value;
            return JSON.stringify([asset, key, formal, refresh.value, resolutionSetting.factor.value,
                ...(manualPreview ? [displaySettings.factor.value, displaySettings.linked.value] : [])]);
        });
        const runPreview = () => {
            scan();
            if (!data.value.asset || data.value.key === null) return;
            if (manualPreview) expanded.value = true;
            reload();
        };
        if (manualPreview) {
            previewActions.set(node, runPreview);
            if (pendingPreviewActions.delete(node)) void nextTick(() => {
                if (previewActions.get(node) === runPreview) runPreview();
            });
            onUnmounted(() => {
                if (previewActions.get(node) === runPreview) previewActions.delete(node);
            });
        }
        const shown = computed(() => (previewKey.value === requestKey.value ? preview.value : undefined));
        watch(
            [requestKey, () => !manualPreview || expanded.value || inspector.value],
            ([nextKey, active], _, onCleanup) => {
                const { asset, key, formal } = data.value;
                if (!manualPreview && retained.value && retained.value.asset !== asset) clearImages();
                preview.value = undefined;
                pending.value = false;
                if (key === null) {
                    pending.value = false;
                    preview.value = { state: 'failed', error: 'INVALID_SIRIL_PARAMETERS' };
                    previewKey.value = nextKey;
                    return;
                }
                if (!asset) return;
                if (!active) return;
                pending.value = true;
                const controller = new AbortController();
                let earlyResult: Preview | undefined;
                const submit = () => {
                    void renderCandidate(
                        command.id,
                        asset,
                        owner,
                        JSON.parse(key) as SirilParameters,
                        controller.signal,
                        manualPreview ? 1 : resolutionSetting.factor.value,
                        formal || undefined,
                        false,
                        manualPreview ? id => [retained.value, recent].find(entry =>
                            entry?.asset === asset && entry.result.jobId === id)?.result : undefined,
                        manualPreview ? result => {
                            clearProvisional();
                            earlyResult = result;
                            provisional.value = { asset, result };
                            preview.value = result;
                            previewKey.value = nextKey;
                            pending.value = false;
                        } : undefined,
                        manualPreview ? { display_factor: displaySettings.factor.value, display_linked: displaySettings.linked.value } : undefined,
                    ).then(
                        (result) => {
                            if (controller.signal.aborted) {
                                if (result !== retained.value?.result && result !== recent?.result) {
                                    release(result, provisional.value?.result);
                                }
                                return;
                            }
                            const receipt = executionResults.get(node);
                            if (command.id === 'autostretch' && result.state === 'ready' && result.imagePath && result.jobId) {
                                executionResults.set(node, {
                                    asset: result.jobId, path: result.imagePath, key,
                                    receiptSource: asset, observedSource: asset, verifiedSource: asset,
                                });
                            }
                            if (formal && receipt?.asset === formal) {
                                // Only a server-verified formal result can feed a chained preview.
                                if (result.formal) {
                                    receipt.verifiedSource = asset;
                                    receipt.mono = result.channels === 1;
                                    receipt.key = parameterKey(command, JSON.parse(key) as SirilParameters, receipt.mono);
                                }
                                else if (result.error === 'PREVIEW_STALE') {
                                    release(result);
                                    executionResults.delete(node);
                                    execution.dispatchEvent(new Event('changed'));
                                    return;
                                }
                            }
                            if (result.state === 'ready' && result.after) {
                                clearProvisional(result);
                                const previous = retained.value;
                                if (previous?.result !== result) {
                                    if (recent?.result !== result) release(recent?.result);
                                    recent = manualPreview ? previous : undefined;
                                    if (!manualPreview) release(previous?.result);
                                    retained.value = { asset, result };
                                }
                            } else {
                                release(result, provisional.value?.result);
                                if (earlyResult && provisional.value?.result === earlyResult) clearProvisional();
                            }
                            preview.value = result;
                            previewKey.value = nextKey;
                            pending.value = false;
                            frameInfo.value = { asset, channels: result.channels };
                        },
                        (error) => {
                            if (controller.signal.aborted) return;
                            if (earlyResult && provisional.value?.result === earlyResult) clearProvisional();
                            preview.value = {
                                state: 'failed',
                                error: displayError(error).code,
                            };
                            previewKey.value = nextKey;
                            pending.value = false;
                        },
                    );
                };
                const timer = manualPreview ? window.setTimeout(submit, 150) : undefined;
                if (!manualPreview) submit();
                onCleanup(() => {
                    if (timer !== undefined) clearTimeout(timer);
                    controller.abort();
                });
            },
            { immediate: true },
        );

        watch([shown, () => expanded.value || inspector.value], ([current, active], _, onCleanup) => {
            if (!current?.jobId || !current.before || !active) return;
            const id = current.jobId;
            const controller = new AbortController();
            const interval = window.setInterval(() => {
                if (document.hidden) return;
                void validatePreview(id, controller.signal).catch((error) => {
                    if (controller.signal.aborted || preview.value?.jobId !== id) return;
                    preview.value = {
                        state: 'failed',
                        error: displayError(error).code,
                    };
                });
            }, 8000);
            onCleanup(() => {
                clearInterval(interval);
                controller.abort();
            });
        });

        const mono = computed(
            () => frameInfo.value?.asset === data.value.asset && frameInfo.value?.channels === 1,
        );
        watch(
            mono,
            (disabled, _, onCleanup) => {
                const rgb = command.parameters.find(parameter => parameter.rgb_only);
                const linked = rgb && node.widgets?.find(widget => widget.name === rgb.name);
                if (!linked) return;
                const previous = linked.disabled;
                linked.disabled = disabled;
                if (node.graph) node.setDirtyCanvas(true, true);
                onCleanup(() => {
                    linked.disabled = previous;
                });
            },
            { immediate: true },
        );

        function updateParameters(changes: Partial<SirilParameters>) {
            updateNodeParameters(node, canvas(), changes);
            if (manualPreview) scan();
        }

        function addToAssets(id: string) {
            void collect.run(async (signal) => {
                await collectFormalOutput(id, signal);
                if (!signal.aborted) collected.value = new Set([...collected.value, id]);
            });
        }

        return () => {
            const { asset, key, connected } = data.value;
            const receipts = outputs.value ?? [];
            const result = shown.value;
            const display = result?.after ? result
                : provisional.value?.result ?? retained.value?.result;
            const resolution = display?.inputFactor && display.width && display.height
                ? `${t(previewFactorLabels[display.inputFactor])} · ${display.width} × ${display.height}`
                : undefined;
            const status = key === null
                ? t('siril.states.INVALID_SIRIL_PARAMETERS')
                : !asset
                ? t(connected ? 'siril.upstream' : 'siril.noInput')
                : pending.value
                  ? t('siril.rendering')
                  : !result
                    ? t(manualPreview ? 'siril.previewRequired' : 'siril.rendering')
                  : result.error
                    ? t('siril.states.' + result.error, t('errors.unknown'))
                    : t(command.id === 'autostretch' ? 'siril.current' : result.formal ? 'siril.formal' : 'siril.candidate');
            const params = key === null ? null : JSON.parse(key) as SirilParameters;
            return (
                <>
                    <NodePreview
                        expanded={expanded.value}
                        factor={manualPreview ? undefined : resolutionSetting.factor.value}
                        factorDisabled={!!(canvas()?.read_only || canvas()?.selectOnly)}
                        onFactorChange={manualPreview ? undefined : resolutionSetting.change}
                        displayFactor={manualPreview ? displaySettings.factor.value : undefined}
                        onDisplayFactorChange={manualPreview ? value => { displaySettings.factor.value = value; } : undefined}
                        displayLinked={manualPreview ? displaySettings.linked.value : undefined}
                        onDisplayLinkedChange={manualPreview ? value => { displaySettings.linked.value = value; } : undefined}
                        images={display ?? result}
                        status={status}
                        imageClassName="ap-siril-main"
                        badge={pending.value && resolution ? `${status} · ${resolution}` : resolution ?? (result && !result.error ? status : manualPreview && display && !result && !pending.value
                            ? t('siril.previewPending') : undefined)}
                        onToggle={() => {
                            if (!expanded.value) scan();
                            expanded.value = !expanded.value;
                        }}
                        onCompare={() => {
                            scan();
                            inspector.value = true;
                        }}
                        onReset={reset}
                    />
                    {inspector.value && (
                        <Inspector
                            preview={display ?? result}
                            details={resolution ? [{ label: t('environment.previewResolution'), value: resolution }] : undefined}
                            status={pending.value || result?.error || (manualPreview && !result) ? status : undefined}
                            title={node.title || command.title}
                            description={locale.value === 'zh' ? command.description_zh ?? command.description : command.description}
                            onReset={reset}
                            parameters={
                                <div class="ap-inspector-fields">
                                    {params && command.parameters.map(parameter => {
                                        const key = 'siril.commands.' + command.id + '.' + parameter.name;
                                        const label = t(key, parameter.label);
                                        const help = t(key + 'Help', parameter.help);
                                        const disabled = parameter.rgb_only && mono.value;
                                        return typeof parameter.default === 'number' ? (
                                            <NumberParameter key={parameter.name} label={label} help={help}
                                                value={Number(params[parameter.name])}
                                                min={parameter.min ?? undefined} max={parameter.max ?? undefined}
                                                onChange={value => updateParameters({ [parameter.name]: value })} />
                                        ) : (
                                            <label key={parameter.name} class="ap-inspector-toggle">
                                                <span>{label} <InfoTip text={help} /></span>
                                                <Switch class="ap-native-button" aria-label={label}
                                                    modelValue={Boolean(params[parameter.name]) && !disabled}
                                                    disabled={disabled}
                                                    {...{ title: disabled ? t('siril.mono') : help }}
                                                    onUpdate:modelValue={(value: boolean) => updateParameters({
                                                        [parameter.name]: value,
                                                    })} />
                                            </label>
                                        );
                                    })}
                                    {receipts.map((id) => (
                                        <Button {...{ type: 'button', title: id, onClick: () => addToAssets(id) }} key={id} class="ap-native-button" variant="secondary" size="md"
                                            disabled={collect.pending.value || collected.value.has(id)}>
                                            {collected.value.has(id) ? t('siril.addedToAssets') : t('siril.addToAssets')}
                                            {receipts.length > 1 && ' · ' + id.slice(0, 8)}
                                        </Button>
                                    ))}
                                    {collect.error.value && (
                                        <small role="alert">{t('siril.states.' + collect.error.value, t('errors.unknown'))}</small>
                                    )}
                                </div>
                            }
                            onClose={() => {
                                inspector.value = false;
                            }}
                        />
                    )}
                </>
            );
        };
    },
    { props: ['node', 'command', 'execution', 'canvas'] },
);

type NumberProps = {
    label: string;
    help: string;
    value: number;
    min?: number;
    max?: number;
    onChange: (value: number) => void;
};
const NumberParameter = defineComponent(
    (props: NumberProps) => {
        const draft = ref<string>();
        return () => (
            <label>
                <span>
                    {props.label} <InfoTip text={props.help} />
                </span>
                <Input class="ap-native-input" modelValue={draft.value ?? props.value} {...{
                    type: 'number', min: props.min, max: props.max, step: 0.01,
                    onBlur: () => {
                        draft.value = undefined;
                    },
                    onInput: (event: Event) => {
                        const input = event.currentTarget as HTMLInputElement;
                        const number = input.valueAsNumber;
                        draft.value = input.value;
                        if (
                            Number.isFinite(number) &&
                            (props.min === undefined || number >= props.min) &&
                            (props.max === undefined || number <= props.max)
                        ) {
                            props.onChange(number);
                        }
                    } }}
                />
            </label>
        );
    },
    { props: ['label', 'help', 'value', 'min', 'max', 'onChange'] },
);

function mountPreview(host: ComfyApp, bundles: readonly FrontendBundle[], node: Node, command: SirilCommand) {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-siril-widget ap-siril-preview-widget';
    const content = document.createElement('div');
    content.className = 'ap-siril-preview-content';
    element.append(content);
    let height = 264;
    const widget = node.addDOMWidget('astrophoto_preview', 'astrophoto-scientific-preview', element, {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => height,
        getMaxHeight: () => height,
    });
    widget.serialize = false;
    trackDomWidget(widget);
    // Measure the inner content, independent of the height allocated by the host.
    const resize = new ResizeObserver(() => {
        if (!node.graph) return;
        const measured = content.offsetHeight;
        if (!measured || measured === height) return;
        height = measured;
        node.setSize([node.size[0], node.computeSize()[1]]);
        node.setDirtyCanvas(true, true);
    });
    const events = new EventTarget();
    const previous = node.onExecuted;
    const onExecuted: NonNullable<Node['onExecuted']> = function (this: Node, output) {
        previous?.call(this, output);
        const result = output as unknown as {
            astrophoto_image_path?: string[];
            astrophoto_output?: string[];
            astrophoto_source?: string[];
            astrophoto_parameters?: SirilParameters[];
        };
        if (command.id === 'autostretch') {
            // A queued result is the current result a chained preview can read.
            const paths = (output as unknown as { astrophoto_paths?: (string | null)[] }).astrophoto_paths;
            if (paths) cliOutputs.set(node, { paths, graphKey: cliState(node) });
            return;
        }
        if (result.astrophoto_output?.length) formalOutputs.set(node, result.astrophoto_output);
        const ids = result.astrophoto_output;
        executionResults.delete(node);
        if (
            ids?.length === 1 && ids[0] &&
            result.astrophoto_source?.[0] &&
            result.astrophoto_parameters?.[0]
        ) {
            executionResults.set(node, {
                asset: ids[0],
                path: result.astrophoto_image_path?.[0] ?? "",
                receiptSource: result.astrophoto_source[0],
                observedSource: sourceId(node),
                key: parameterKey(command, result.astrophoto_parameters[0]),
            });
        }
        events.dispatchEvent(new Event('changed'));
    };
    node.onExecuted = onExecuted;
    const dispose = mountWidget(
        host,
        content,
        SirilPreview,
        { node, command, execution: events, canvas: () => host.canvas },
        bundles,
    );
    resize.observe(content, { box: 'border-box' });
    const remove = widget.onRemove;
    widget.onRemove = () => {
        resize.disconnect();
        if (node.onExecuted === onExecuted) node.onExecuted = previous;
        dispose();
        executionResults.delete(node);
        formalOutputs.delete(node);
        remove?.call(widget);
    };
    // Leave room for the configured preview width, content padding, and host widget margins.
    const defaultWidth = canvasPreviewWidth() + 8 + 2 * widget.margin;
    node.setSize([Math.max(node.size[0], defaultWidth), Math.max(node.size[1], 395)]);
}

function trackResultPaths(host: ComfyApp, node: Node) {
    const previous = node.onExecuted;
    node.onExecuted = function (output) {
        previous?.call(this, output);
        const paths = (output as unknown as { astrophoto_paths?: (string | null)[] }).astrophoto_paths;
        if (paths) cliOutputs.set(node, { paths, graphKey: cliState(node) });
        else cliOutputs.delete(node);
        const batch = (output as unknown as { astrophoto_batch?: { total: number; failed: number; single_reference?: boolean }[] }).astrophoto_batch?.[0];
        if (batch?.failed) {
            const { total, failed } = batch;
            const locale = normalizeLocale(host.extensionManager.setting.get('Comfy.Locale') || navigator.language);
            notifyHost('warning', locale === 'zh'
                ? `批处理完成：${total - failed} 张成功，${failed} 张失败`
                : `Batch finished: ${total - failed} succeeded, ${failed} failed`);
        }
        if (batch?.single_reference) {
            const locale = normalizeLocale(host.extensionManager.setting.get('Comfy.Locale') || navigator.language);
            notifyHost('warning', locale === 'zh' ? '仅有一颗比较星可用，测光结果可能不稳定。' : 'Only one comparison star is available; photometry may be less stable.');
        }
    };
}

function mountRegistrationStatus(host: ComfyApp, node: Node) {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-siril-widget';
    element.setAttribute('role', 'status');
    const widget = node.addDOMWidget('astrophoto_registration_status', 'astrophoto-registration-status', element,
        { serialize: false, hideOnZoom: false, getMinHeight: () => 32, getMaxHeight: () => 32 });
    widget.serialize = false;
    let locale: 'zh' | 'en' = 'en';
    let report: { total: number; registered: number; failed: number } | undefined;
    let stale = false;
    const render = () => {
        element.textContent = !report ? '' : locale === 'zh'
            ? `${stale ? '上次结果：' : '配准完成：'}${report.registered} / ${report.total}${report.failed ? `，${report.failed} 张未完成` : ''}`
            : `${stale ? 'Previous result: ' : 'Registered: '}${report.registered} / ${report.total}${report.failed ? `, ${report.failed} not completed` : ''}`;
        element.title = report?.failed ? (locale === 'zh' ? '未能可靠确定失败文件的名称和原因。' : 'Failed file names and reasons are unavailable.') : '';
    };
    const oldExecuted = node.onExecuted;
    node.onExecuted = function (output) {
        oldExecuted?.call(this, output);
        report = (output as unknown as { astrophoto_registration?: typeof report[] }).astrophoto_registration?.[0];
        stale = false;
        render();
        if (report?.failed) notifyHost('warning', locale === 'zh' ? `部分图像配准失败：${report.failed} 张未完成` : `Registration incomplete: ${report.failed} images failed`);
    };
    const refresh = () => {
        const mode = node.widgets?.find(item => item.name === 'mode')?.value;
        const referenceMode = node.widgets?.find(item => item.name === 'reference_mode')?.value;
        const interp = node.widgets?.find(item => item.name === 'interp')?.value;
        for (const item of node.widgets ?? []) {
            if (item.name === 'interp') item.disabled = mode === 'Drizzle';
            if (item.name === 'clamp') item.disabled = mode === 'Drizzle' || !['cubic', 'lanczos4'].includes(String(interp));
            if (item.name === 'pixfrac' || item.name === 'kernel') item.disabled = mode !== 'Drizzle';
            if (item.name === 'reference_file') item.disabled = referenceMode !== 'Manual';
        }
    };
    for (const item of node.widgets ?? []) {
        if (!['reference_mode', 'reference_file', 'transform', 'layer', 'minpairs', 'maxstars', 'scale', 'mode', 'interp', 'clamp', 'pixfrac', 'kernel'].includes(item.name)) continue;
        const previous = item.callback;
        item.callback = function (...args) { previous?.apply(this, args); if (report) stale = true; render(); refresh(); };
    }
    const oldConnections = node.onConnectionsChange;
    node.onConnectionsChange = function (...args) { oldConnections?.apply(this, args); if (report) stale = true; render(); };
    const stopLocale = watchLocale(host, document.documentElement, value => { locale = value; render(); });
    const oldRemove = widget.onRemove;
    widget.onRemove = () => { stopLocale(); oldRemove?.call(widget); };
    refresh();
}

function mountStackControls(node: Node) {
    const refresh = () => {
        const value = (name: string) => node.widgets?.find(item => item.name === name)?.value;
        const method = value('method');
        const mean = method === 'mean';
        const normalized = ['add', 'mul', 'addscale', 'mulscale'].includes(String(value('normalization')));
        for (const item of node.widgets ?? []) {
            if (['rejection', 'weight', 'feather'].includes(item.name)) item.disabled = !mean;
            if (['low', 'high', 'maps'].includes(item.name)) item.disabled = !mean || value('rejection') === 'none';
            if (item.name === 'normalization') item.disabled = !mean && method !== 'median';
            if (['fastnorm', 'rgb_equal'].includes(item.name)) item.disabled = (!mean && method !== 'median') || !normalized;
            if (item.name === 'overlap') item.disabled = !mean || !value('maximize');
            if (['maximize', 'upscale'].includes(item.name)) item.disabled = method === 'median';
            if (item.name === 'output_norm') item.disabled = !mean && method !== 'median';
        }
        node.setDirtyCanvas(true, true);
    };
    for (const item of node.widgets ?? []) {
        if (!['method', 'rejection', 'normalization', 'maximize'].includes(item.name)) continue;
        const previous = item.callback;
        item.callback = function (...args) { previous?.apply(this, args); refresh(); };
    }
    refresh();
}

function mountPccControls(node: Node) {
    const mode = node.widgets?.find(item => item.name === 'mag_mode');
    const magnitude = node.widgets?.find(item => item.name === 'magnitude');
    const refresh = () => { if (magnitude) magnitude.disabled = mode?.value === 'auto'; node.setDirtyCanvas(true, true); };
    if (mode) {
        const previous = mode.callback;
        mode.callback = function (...args) { previous?.apply(this, args); refresh(); };
    }
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    refresh();
}

function mountICCControls(node: Node) {
    const operation = node.widgets?.find(item => item.name === 'operation');
    const profile = node.widgets?.find(item => item.name === 'profile');
    const intent = node.widgets?.find(item => item.name === 'intent');
    const refresh = () => {
        if (profile) profile.disabled = operation?.value === 'iccRemove';
        if (intent) intent.disabled = operation?.value !== 'iccConvert';
        node.setDirtyCanvas(true, true);
    };
    if (operation) {
        const previous = operation.callback;
        operation.callback = function (...args) { previous?.apply(this, args); refresh(); };
    }
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    refresh();
}

function mountCorrectionControls(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    const refresh = () => {
        updateBadPixelOutputLabels(node, locale);
        if (node.comfyClass === 'AstroPhotoSirilCalibration') {
            const correction = node.widgets?.find(widget => widget.name === 'correction')?.value;
            for (const widget of node.widgets ?? []) {
                if (widget.name === 'cold_sigma' || widget.name === 'hot_sigma') widget.disabled = correction !== 'Dark';
                if (widget.name === 'cfa') widget.disabled = correction === 'Off';
            }
        }
    };
    if (node.comfyClass === 'AstroPhotoSirilCalibration') {
        const widget = node.widgets?.find(item => item.name === 'correction');
        if (widget) {
            const previousCallback = widget.callback;
            widget.callback = function (...args) { previousCallback?.apply(this, args); refresh(); };
        }
    }
    const connections = node.onConnectionsChange;
    node.onConnectionsChange = function (...args) { connections?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stopLocale = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stopLocale(); removed?.call(this); };
}

function mountExtractionControls(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    const refresh = () => {
        const single = !!node.getInputLink(0);
        const batch = !!node.getInputLink(1);
        const unavailable = locale === 'zh' ? '（不可用）' : ' (unavailable)';
        const conflict = locale === 'zh' ? '（请只连接一个输入）' : ' (connect only one input)';
        const matrix = node.comfyClass === 'AstroPhotoSiril_ccm';
        const banding = node.comfyClass === 'AstroPhotoSiril_fixbanding';
        const deconvolution = ['AstroPhotoSiril_wiener', 'AstroPhotoSiril_sb', 'AstroPhotoSiril_rl'].includes(node.comfyClass ?? '');
        const cfaSplit = node.comfyClass === 'AstroPhotoSiril_split_cfa';
        const stars = node.comfyClass === 'AstroPhotoSiril_starnet';
        const plate = node.comfyClass === 'AstroPhotoSiril_platesolve';
        const stretch = ['AstroPhotoSiril_ght', 'AstroPhotoSiril_mtf', 'AstroPhotoSiril_modasinh', 'AstroPhotoSiril_linstretch'].includes(node.comfyClass ?? '');
        const inputs = plate ? (locale === 'zh' ? ['待解析 · 文件路径', '待解析 · 文件夹路径'] : ['To solve · File path', 'To solve · Folder path']) : stars ? (locale === 'zh' ? ['待分离 · 文件路径', '待分离 · 文件夹路径'] : ['To separate · File path', 'To separate · Folder path']) : deconvolution ? (locale === 'zh' ? ['待复原 · 文件路径', '待复原 · 文件夹路径'] : ['To restore · File path', 'To restore · Folder path']) : cfaSplit ? (locale === 'zh' ? ['待分解 · 文件路径', '待分解 · 文件夹路径'] : ['To split · File path', 'To split · Folder path']) : matrix ? (locale === 'zh' ? ['待转换 · 文件路径', '待转换 · 文件夹路径'] : ['To convert · File path', 'To convert · Folder path']) : banding ? (locale === 'zh' ? ['待修正 · 文件路径', '待修正 · 文件夹路径'] : ['To correct · File path', 'To correct · Folder path']) : stretch ? (locale === 'zh' ? ['待拉伸 · 文件路径', '待拉伸 · 文件夹路径'] : ['To stretch · File path', 'To stretch · Folder path']) : (locale === 'zh' ? ['待提取 · 文件路径', '待提取 · 文件夹路径'] : ['To extract · File path', 'To extract · Folder path']);
        const dual = node.comfyClass === 'AstroPhotoSiril_extract_HaOIII';
        const green = node.comfyClass === 'AstroPhotoSiril_extract_Green';
        const outputs = plate ? (locale === 'zh' ? ['解析结果 · 文件路径', '解析结果 · 文件夹路径'] : ['Solved · File path', 'Solved · Folder path']) : stars ? (locale === 'zh' ? ['无星结果 · 文件路径', '星点结果 · 文件路径', '无星结果 · 文件夹路径', '星点结果 · 文件夹路径'] : ['Starless · File path', 'Stars · File path', 'Starless · Folder path', 'Stars · Folder path']) : cfaSplit ? [...Array.from({length: 4}, (_, i) => `CFA${i} · ${locale === 'zh' ? '文件路径' : 'File path'}`), ...Array.from({length: 4}, (_, i) => `CFA${i} · ${locale === 'zh' ? '文件夹路径' : 'Folder path'}`)] : deconvolution ? (locale === 'zh' ? ['复原结果 · 文件路径', '复原结果 · 文件夹路径'] : ['Restored · File path', 'Restored · Folder path']) : matrix ? (locale === 'zh' ? ['转换结果 · 文件路径', '转换结果 · 文件夹路径'] : ['Converted · File path', 'Converted · Folder path']) : banding ? (locale === 'zh' ? ['修正结果 · 文件路径', '修正结果 · 文件夹路径'] : ['Corrected · File path', 'Corrected · Folder path']) : stretch ? (locale === 'zh' ? ['拉伸结果 · 文件路径', '拉伸结果 · 文件夹路径'] : ['Stretched · File path', 'Stretched · Folder path']) : dual
            ? (locale === 'zh' ? ['Hα 信号 · 文件路径', 'OIII 信号 · 文件路径', 'Hα 信号 · 文件夹路径', 'OIII 信号 · 文件夹路径'] : ['Hα signal · File path', 'OIII signal · File path', 'Hα signal · Folder path', 'OIII signal · Folder path'])
            : green
                ? (locale === 'zh' ? ['绿色信号 · 文件路径', '绿色信号 · 文件夹路径'] : ['Green signal · File path', 'Green signal · Folder path'])
                : (locale === 'zh' ? ['Hα 信号 · 文件路径', 'Hα 信号 · 文件夹路径'] : ['H-alpha · File path', 'H-alpha · Folder path']);
        for (const index of [0, 1]) {
            const otherConnected = index === 0 ? batch : single;
            if (node.inputs?.[index]) node.inputs[index].label = inputs[index] + (single && batch ? conflict : otherConnected ? unavailable : '');
        }
        outputs.forEach((label, index) => {
            const otherConnected = cfaSplit ? (index < 4 ? batch : single) : dual || stars ? (index < 2 ? batch : single) : (index === 0 ? batch : single);
            const disabledMask = stars && (index === 1 || index === 3) && node.widgets?.find(w => w.name === 'starmask')?.value === false;
            if (node.outputs?.[index]) node.outputs[index].label = label + (otherConnected || disabledMask ? unavailable : '');
        });
        node.setDirtyCanvas(true, true);
    };
    const connections = node.onConnectionsChange;
    node.onConnectionsChange = function (...args) { connections?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stopLocale = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stopLocale(); removed?.call(this); };
    const mask = node.widgets?.find(widget => widget.name === 'starmask');
    if (mask) { const previous = mask.callback; mask.callback = function (...args) { previous?.apply(this, args); refresh(); }; }
}

function mountBackgroundControls(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    const refresh = () => {
        const single = !!node.graph && !!node.getInputLink(0), batch = !!node.graph && !!node.getInputLink(1);
        const unavailable = locale === 'zh' ? '（不可用）' : ' (unavailable)';
        const conflict = locale === 'zh' ? '（请只连接一个输入）' : ' (connect only one input)';
        const inputs = locale === 'zh' ? ['待提取 · 文件路径', '待提取 · 文件夹路径'] : ['To extract · File path', 'To extract · Folder path'];
        const outputs = locale === 'zh' ? ['提取结果 · 文件路径', '提取结果 · 文件夹路径'] : ['Extracted · File path', 'Extracted · Folder path'];
        for (const index of [0, 1]) {
            const other = index === 0 ? batch : single;
            if (node.inputs?.[index]) node.inputs[index].label = inputs[index] + (single && batch ? conflict : other ? unavailable : '');
            if (node.outputs?.[index]) node.outputs[index].label = outputs[index] + (other ? unavailable : '');
        }
        const model = node.widgets?.find(widget => widget.name === 'model')?.value;
        for (const widget of node.widgets ?? []) {
            if (widget.name === 'degree') widget.disabled = model !== 'Polynomial';
            if (widget.name === 'smooth') widget.disabled = model !== 'RBF';
        }
        node.setDirtyCanvas(true, true);
    };
    const model = node.widgets?.find(widget => widget.name === 'model');
    if (model) { const previous = model.callback; model.callback = function (...args) { previous?.apply(this, args); refresh(); }; }
    const connections = node.onConnectionsChange;
    node.onConnectionsChange = function (...args) { connections?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stop = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stop(); removed?.call(this); };
    refresh();
}

function mountRGBCompositionControls(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    const refresh = () => {
        const channels = [0, 1, 2].some(index => !!node.getInputLink(index));
        const color = !!node.getInputLink(3);
        const names = locale === 'zh'
            ? ['红色通道 · 文件路径', '绿色通道 · 文件路径', '蓝色通道 · 文件路径', '彩色图像 · 文件路径', '亮度通道 · 文件路径']
            : ['Red channel · File path', 'Green channel · File path', 'Blue channel · File path', 'RGB image · File path', 'Luminance · File path'];
        const unavailable = locale === 'zh' ? '（不可用）' : ' (unavailable)';
        const conflict = locale === 'zh' ? '（输入冲突）' : ' (input conflict)';
        for (let index = 0; index < names.length; index++) {
            const other = index < 3 ? color : index === 3 && channels;
            if (node.inputs?.[index]) node.inputs[index].label = names[index] + (other ? (color && channels ? conflict : unavailable) : '');
        }
        node.setDirtyCanvas(true, true);
    };
    const connections = node.onConnectionsChange;
    node.onConnectionsChange = function (...args) { connections?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stop = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stop(); removed?.call(this); };
    refresh();
}

const singleImagePreviews: Partial<Record<string, string>> = {
    AstroPhotoSiril_rmgreen: 'rmgreen',
    AstroPhotoSiril_satu: 'satu',
    AstroPhotoSiril_ccm: 'ccm',
    AstroPhotoSiril_asinh: 'asinh',
    AstroPhotoSiril_autoghs: 'autoghs',
    AstroPhotoSiril_clahe: 'clahe',
    AstroPhotoSiril_ght: 'ght',
    AstroPhotoSiril_mtf: 'mtf',
    AstroPhotoSiril_modasinh: 'modasinh',
    AstroPhotoSiril_linstretch: 'linstretch',
    AstroPhotoSiril_denoise: 'denoise',
    AstroPhotoSiril_epf: 'epf',
    AstroPhotoSiril_fixbanding: 'fixbanding',
    AstroPhotoSiril_fmedian: 'fmedian',
    AstroPhotoSiril_unpurple: 'unpurple',
    AstroPhotoSiril_gauss: 'gauss',
    AstroPhotoSiril_wavelet: 'wavelet',
    AstroPhotoSiril_rgradient: 'rgradient',
    AstroPhotoSiril_unsharp: 'unsharp',
    AstroPhotoSiril_wiener: 'wiener',
    AstroPhotoSiril_sb: 'sb',
    AstroPhotoSiril_rl: 'rl',
    AstroPhotoSiril_arithmetic: 'arithmetic',
    AstroPhotoSiril_fill: 'fill',
    AstroPhotoSiril_limit: 'limit',
    AstroPhotoSiril_thresh: 'threshold',
    AstroPhotoSiril_linear_match: 'linear_match',
    AstroPhotoSiril_background: 'background',
    AstroPhotoSiril_flip: 'flip',
    AstroPhotoSiril_rotate: 'rotate',
    AstroPhotoSiril_resample: 'resample',
};

function mountGreenReductionControls(node: Node) {
    const refresh = () => {
        const method = node.widgets?.find(widget => widget.name === 'method')?.value;
        const amount = node.widgets?.find(widget => widget.name === 'amount');
        if (amount) amount.disabled = !['maximum_mask', 'additive_mask'].includes(String(method));
        node.setDirtyCanvas(true, true);
    };
    const method = node.widgets?.find(widget => widget.name === 'method');
    if (method) { const previous = method.callback; method.callback = function (...args) { previous?.apply(this, args); refresh(); }; }
    const changed = node.onWidgetChanged;
    node.onWidgetChanged = function (...args) { changed?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    refresh();
}

function mountParameterConditions(node: Node) {
    const refresh = () => {
        const value = (name: string) => node.widgets?.find(widget => widget.name === name)?.value;
        for (const widget of node.widgets ?? []) {
            if (node.comfyClass === 'AstroPhotoSiril_wavelet' && /^weight[1-6]$/.test(widget.name))
                widget.disabled = Number(widget.name.slice(-1)) > Number(value('layers'));
            if (node.comfyClass === 'AstroPhotoSiril_denoise' && ['iterations', 'rho'].includes(widget.name))
                widget.disabled = value('mode') !== 'sos';
            if (node.comfyClass === 'AstroPhotoSiril_epf' && widget.name === 'spatial')
                widget.disabled = value('mode') !== 'bilateral';
            if (node.comfyClass === 'AstroPhotoSiril_rl') {
                if (widget.name === 'step') widget.disabled = value('method') !== 'gradient';
                if (widget.name === 'alpha') widget.disabled = value('regularization') === 'none';
                if (widget.name === 'stop') widget.disabled = !value('stop_enabled');
            }
            if (node.comfyClass === 'AstroPhotoSiril_makepsf') {
                const modes: Record<string, string[]> = { symmetric: ['stars'], fwhm: ['gaussian', 'moffat', 'disc'], angle: ['gaussian', 'moffat'], ratio: ['gaussian', 'moffat'], beta: ['moffat'], diameter: ['airy'], focal_length: ['airy'], wavelength: ['airy'], pixel_size: ['airy'], obstruction: ['airy'], kernel_size: ['gaussian', 'moffat', 'disc', 'airy', 'blind_l0'], multiscale: ['blind_l0'], regularization: ['blind_l0'] };
                if (modes[widget.name]) widget.disabled = !modes[widget.name].includes(String(value('mode')));
            }
            if (node.comfyClass === 'AstroPhotoSiril_addwcs' && widget.name === 'flip') widget.disabled = value('mode') !== 'copy';
            if (node.comfyClass === 'AstroPhotoSiril_platesolve') {
                if (widget.name === 'catalog') widget.disabled = value('solver') !== 'siril';
                if (['blind_position', 'blind_resolution'].includes(widget.name)) widget.disabled = value('solver') !== 'local_asnet';
            }
            if (node.comfyClass === 'AstroPhotoSiril_arithmetic') {
                if (widget.name === 'scalar') widget.disabled = !['multiply', 'scaled_divide'].includes(String(value('operation')));
                if (widget.name === 'offset') widget.disabled = value('operation') !== 'offset';
            }
            if (node.comfyClass === 'AstroPhotoSiril_light_curve') {
                if (['inner', 'outer'].includes(widget.name)) widget.disabled = value('annulus') !== 'manual';
                if (widget.name === 'aperture') widget.disabled = value('aperture_mode') !== 'fixed';
                if (widget.name === 'dynamic_ratio') widget.disabled = value('aperture_mode') !== 'dynamic';
                if (['target_x', 'target_y', 'references'].includes(widget.name)) widget.disabled = value('star_source') !== 'manual';
                if (['target_name', 'catalog', 'field', 'delta_mag', 'delta_color'].includes(widget.name)) widget.disabled = value('star_source') !== 'online';
                if (widget.name === 'magnitude_error') widget.disabled = value('star_source') !== 'online' || value('catalog') !== 'apass';
            }
            if (node.comfyClass === 'AstroPhotoSiril_thresh') {
                if (widget.name === 'low') widget.disabled = value('mode') === 'upper';
                if (widget.name === 'high') widget.disabled = value('mode') === 'lower';
            }
            if (node.comfyClass === 'AstroPhotoSiril_export') {
                const formats: Record<string, string[]> = { tiff_depth: ['tiff'], astro: ['tiff'], deflate: ['tiff'], jpeg_quality: ['jpeg'], checksum: ['fits'], jxl_effort: ['jxl'], jxl_8bit: ['jxl'] };
                if (formats[widget.name]) widget.disabled = !formats[widget.name].includes(String(value('format')));
            }
        }
        node.setDirtyCanvas(true, true);
    };
    const changed = node.onWidgetChanged;
    node.onWidgetChanged = function (...args) { changed?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    for (const widget of node.widgets ?? []) if (['layers', 'mode', 'method', 'regularization', 'stop_enabled', 'operation', 'solver', 'annulus', 'aperture_mode', 'format', 'star_source', 'catalog'].includes(widget.name)) {
        const previous = widget.callback;
        widget.callback = function (...args) { previous?.apply(this, args); refresh(); };
    }
    refresh();
}

function mountGuideStatus(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    const refresh = () => {
        const active = node.widgets?.find(widget => widget.name === 'mode')?.value === 'guided';
        if (node.inputs?.[1]) node.inputs[1].label = (locale === 'zh' ? '引导图 · 文件路径' : 'Guide · File path') + (active ? '' : (locale === 'zh' ? '（不可用）' : ' (unavailable)'));
        node.setDirtyCanvas(true, true);
    };
    const mode = node.widgets?.find(widget => widget.name === 'mode');
    if (mode) { const previous = mode.callback; mode.callback = function (...args) { previous?.apply(this, args); refresh(); }; }
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stop = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stop(); removed?.call(this); };
    refresh();
}

function mountFourierControls(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    const refresh = () => {
        const inverse = node.widgets?.find(widget => widget.name === 'direction')?.value === 'inverse';
        const suffix = locale === 'zh' ? '（不可用）' : ' (unavailable)';
        const inputs = locale === 'zh' ? ['图像 · 文件路径', '幅值 · 文件路径', '相位 · 文件路径'] : ['Image · File path', 'Modulus · File path', 'Phase · File path'];
        const outputs = locale === 'zh' ? ['幅值 · 文件路径', '相位 · 文件路径', '重建结果 · 文件路径'] : ['Modulus · File path', 'Phase · File path', 'Reconstructed · File path'];
        inputs.forEach((label, i) => { if (node.inputs?.[i]) node.inputs[i].label = label + ((i === 0 ? inverse : !inverse) ? suffix : ''); });
        outputs.forEach((label, i) => { if (node.outputs?.[i]) node.outputs[i].label = label + ((i < 2 ? inverse : !inverse) ? suffix : ''); });
        node.setDirtyCanvas(true, true);
    };
    const direction = node.widgets?.find(widget => widget.name === 'direction');
    if (direction) { const previous = direction.callback; direction.callback = function (...args) { previous?.apply(this, args); refresh(); }; }
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stop = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stop(); removed?.call(this); };
    refresh();
}

function mountSpccReferences(host: ComfyApp, bundles: readonly FrontendBundle[], node: Node) {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-siril-widget';
    const widget = node.addDOMWidget('astrophoto_spcc_references', 'astrophoto-spcc-references', element, { serialize: false });
    widget.serialize = false;
    trackDomWidget(widget);
    const fields: Record<string, string> = { monosensor: 'monosensor', rfilter: 'redfilter', gfilter: 'greenfilter', bfilter: 'bluefilter', oscsensor: 'oscsensor', oscfilter: 'oscfilter', osclpf: 'osclpf', whiteref: 'whiteref' };
    const View = defineComponent(() => {
        const { locale } = useI18n();
        const lists = shallowRef<Record<string, string[]>>();
        const status = ref('');
        const tick = ref(0);
        const changed = node.onWidgetChanged;
        node.onWidgetChanged = function (...args) { changed?.apply(this, args); tick.value++; };
        let request: AbortController | undefined;
        onUnmounted(() => request?.abort());
        const tr = (zh: string, en: string) => locale.value === 'zh' ? zh : en;
        async function load() {
            request?.abort();
            const controller = new AbortController();
            request = controller;
            status.value = tr('正在读取光谱数据库…', 'Loading spectral database…');
            try {
                const data = await requestJson('/astrophoto/v1/siril/spcc-references', 'GET', undefined, controller.signal, 120000);
                if (controller.signal.aborted) return;
                if (!isRecord(data) || Object.values(fields).some(key => !Array.isArray(data[key]) || !(data[key] as unknown[]).every(v => typeof v === 'string'))) throw new Error('invalid lists');
                lists.value = data as Record<string, string[]>;
                status.value = '';
            } catch { if (!controller.signal.aborted) status.value = tr('无法读取 Siril 光谱数据库。', 'Unable to read the Siril spectral database.'); }
        }
        return () => <div class="ap-inspector-fields">
            <Button {...{ type: 'button', onClick: () => void load() }} variant="secondary" size="md">{tr('选择光谱条目', 'Choose spectral references')}</Button>
            {status.value && <small role="status">{status.value}</small>}
            {lists.value && Object.entries(fields).map(([name, key]) => {
                void tick.value;
                const item = node.widgets?.find(w => w.name === name);
                if (!item) return null;
                const mode = node.widgets?.find(w => w.name === 'sensor_type')?.value;
                if (name !== 'whiteref' && (mode === 'mono' ? !['monosensor', 'rfilter', 'gfilter', 'bfilter'].includes(name) : !['oscsensor', 'oscfilter', 'osclpf'].includes(name))) return null;
                const label = tr(({ monosensor: '单色传感器', rfilter: '红色滤镜', gfilter: '绿色滤镜', bfilter: '蓝色滤镜', oscsensor: '彩色传感器', oscfilter: '彩色滤镜', osclpf: '低通滤镜', whiteref: '白参考' } as Record<string, string>)[name], name);
                return <label key={name}><span>{label}</span><ComfySingleSelect id={'spcc-' + node.id + '-' + name} label={label} value={String(item.value ?? '')}
                    options={(lists.value?.[key] ?? []).map(value => ({ value, label: value }))}
                    disabled={!!(host.canvas?.read_only || host.canvas?.selectOnly)} onChange={value => { updateNodeParameters(node, host.canvas, { [name]: value }); tick.value++; }} /></label>;
            })}
        </div>;
    });
    const dispose = mountWidget(host, element, View, {}, bundles);
    const observer = new ResizeObserver(() => { if (node.graph) node.setSize([node.size[0], node.computeSize()[1]]); });
    observer.observe(element);
    const removed = node.onRemoved;
    node.onRemoved = function () { observer.disconnect(); dispose(); removed?.call(this); };
}

function mountResizeControls(host: ComfyApp, node: Node) {
    let locale: 'zh' | 'en' = 'en';
    let previousMode: unknown;
    const refresh = () => {
        const single = !!node.getInputLink(0), batch = !!node.getInputLink(1);
        const modeWidget = node.widgets?.find(item => item.name === 'mode');
        if (batch && modeWidget && previousMode === undefined) {
            previousMode = modeWidget.value;
            modeWidget.value = 'scale';
        } else if (!batch && modeWidget && previousMode !== undefined) {
            modeWidget.value = previousMode;
            previousMode = undefined;
        }
        const mode = modeWidget?.value;
        const interp = node.widgets?.find(item => item.name === 'interpolation')?.value;
        const inputs = locale === 'zh' ? ['待缩放 · 文件路径', '待缩放 · 文件夹路径'] : ['To resize · File path', 'To resize · Folder path'];
        const outputs = locale === 'zh' ? ['缩放结果 · 文件路径', '缩放结果 · 文件夹路径'] : ['Resized · File path', 'Resized · Folder path'];
        const unavailable = locale === 'zh' ? '（不可用）' : ' (unavailable)';
        const conflict = locale === 'zh' ? '（请只连接一个输入）' : ' (connect only one input)';
        for (const i of [0, 1]) {
            const other = i === 0 ? batch : single;
            if (node.inputs?.[i]) node.inputs[i].label = inputs[i] + (single && batch ? conflict : other ? unavailable : '');
            if (node.outputs?.[i]) node.outputs[i].label = outputs[i] + (other ? unavailable : '');
        }
        for (const item of node.widgets ?? []) {
            if (item.name === 'mode') item.disabled = batch;
            if (item.name === 'scale') item.disabled = !batch && mode !== 'scale';
            if (item.name === 'size') item.disabled = batch || mode === 'scale';
            if (item.name === 'clamp') item.disabled = batch || !['cubic', 'lanczos4'].includes(String(interp));
        }
        node.setDirtyCanvas(true, true);
    };
    for (const item of node.widgets ?? []) if (['mode', 'interpolation'].includes(item.name)) {
        const previous = item.callback;
        item.callback = function (...args) { previous?.apply(this, args); refresh(); };
    }
    const connections = node.onConnectionsChange;
    node.onConnectionsChange = function (...args) { connections?.apply(this, args); refresh(); };
    const configured = node.onConfigure;
    node.onConfigure = function (data) { configured?.call(this, data); refresh(); };
    const stop = watchLocale(host, document.documentElement, value => { locale = value; refresh(); });
    const removed = node.onRemoved;
    node.onRemoved = function () { stop(); removed?.call(this); };
    refresh();
}

export function registerSirilNodes(host: ComfyApp, bundles: readonly FrontendBundle[]) {
    const singleImageFields = new Map<string, PreviewField[]>();
    const interactions: Record<string, (node: Node) => void> = {
        AstroPhotoSiril_rgbcomp: node => mountRGBCompositionControls(host, node),
        AstroPhotoSiril_rmgreen: mountGreenReductionControls,
        AstroPhotoSiril_pcc: mountPccControls,
        AstroPhotoSiril_background: node => mountBackgroundControls(host, node),
        AstroPhotoSiril_register: node => mountRegistrationStatus(host, node),
        AstroPhotoSiril_resample: node => mountResizeControls(host, node),
        AstroPhotoSiril_stack: mountStackControls,
        AstroPhotoSiril_icc: mountICCControls,
        AstroPhotoSirilBadPixelRepair: node => mountCorrectionControls(host, node),
        AstroPhotoSirilCalibration: node => mountCorrectionControls(host, node),
        AstroPhotoSiril_extract_Green: node => mountExtractionControls(host, node),
        AstroPhotoSiril_split_cfa: node => mountExtractionControls(host, node),
        AstroPhotoSiril_starnet: node => mountExtractionControls(host, node),
        AstroPhotoSiril_platesolve: node => { mountExtractionControls(host, node); mountParameterConditions(node); },
        AstroPhotoSiril_ccm: node => mountExtractionControls(host, node),
        AstroPhotoSiril_ght: node => mountExtractionControls(host, node),
        AstroPhotoSiril_mtf: node => mountExtractionControls(host, node),
        AstroPhotoSiril_modasinh: node => mountExtractionControls(host, node),
        AstroPhotoSiril_linstretch: node => mountExtractionControls(host, node),
        AstroPhotoSiril_fixbanding: node => mountExtractionControls(host, node),
        AstroPhotoSiril_wiener: node => mountExtractionControls(host, node),
        AstroPhotoSiril_sb: node => mountExtractionControls(host, node),
        AstroPhotoSiril_rl: node => { mountExtractionControls(host, node); mountParameterConditions(node); },
        AstroPhotoSiril_denoise: mountParameterConditions,
        AstroPhotoSiril_epf: node => { mountParameterConditions(node); mountGuideStatus(host, node); },
        AstroPhotoSiril_wavelet: mountParameterConditions,
        AstroPhotoSiril_makepsf: mountParameterConditions,
        AstroPhotoSiril_addwcs: mountParameterConditions,
        AstroPhotoSiril_arithmetic: mountParameterConditions,
        AstroPhotoSiril_light_curve: mountParameterConditions,
        AstroPhotoSiril_thresh: mountParameterConditions,
        AstroPhotoSiril_export: mountParameterConditions,
        AstroPhotoSiril_fft: node => mountFourierControls(host, node),
        AstroPhotoSiril_spcc: node => mountSpccReferences(host, bundles, node),
        AstroPhotoSirilExtractHa: node => mountExtractionControls(host, node),
        AstroPhotoSiril_extract_HaOIII: node => mountExtractionControls(host, node),
    };
    host.registerExtension({
        name: 'AstroPhoto.Siril',
        getCustomWidgets: () => ({ ASTRO_CROP_RECT: cropRegionWidget(host, previewOwner) }),
        beforeRegisterNodeDef(_type, definition) {
            if (singleImagePreviews[definition.name]) singleImageFields.set(definition.name, previewFields(definition));
        },
        async nodeCreated(node) {
            const id = node.comfyClass;
            if (['AstroPhotoFileSource', 'AstroPhotoFolderSource', 'AstroPhotoAggregate', 'AstroPhotoExtractFiles', 'AstroPhotoCollectResult'].includes(id ?? '')) {
                mountCommonNodePreview(host, node);
            }
            if (!id?.startsWith('AstroPhotoSiril')) return;
            const combos = (node.widgets ?? []).filter(widget => widget.type === 'combo');
            if (combos.length) {
                const stop = watchLocale(host, document.documentElement, locale => {
                    for (const widget of combos) {
                        widget.options = { ...widget.options,
                            getOptionLabel: (value?: string | null) => value == null ? '' : sirilOptionLabel(id, widget.name, value, locale) };
                    }
                    node.setDirtyCanvas(true, true);
                });
                const removed = node.onRemoved;
                node.onRemoved = function () { stop(); removed?.call(this); };
            }
            const preview = id === 'AstroPhotoSirilAutoStretch';
            if (!preview) trackResultPaths(host, node);
            if (preview || node.widgets?.some(widget => widget.name === 'astrophoto_result_scope')) {
                currentScopes.set(node, attachNodeResultScope(node, previewOwner()));
            }
            interactions[id]?.(node);
            const single = singleImagePreviews[id];
            const scope = currentScopes.get(node);
            const fields = singleImageFields.get(id);
            if (single && scope && fields)
                mountSingleImagePreview(host, bundles, node, scope, single, fields, () => cliState(node));
            if (!preview) return;

            const previous = node.onRemoved;
            let removed = false;
            let retry: ReturnType<typeof setTimeout> | undefined;
            const onRemoved = function (this: Node) {
                removed = true;
                if (retry !== undefined) clearTimeout(retry);
                previous?.call(this);
            };
            node.onRemoved = onRemoved;
            // The catalogue needs an open library. Keep retrying while this node exists.
            let delay = COMMAND_RETRY_MS;
            const mount = async () => {
                const command = await getCommands().then(rows => rows.find(row => row.node_id === id), () => undefined);
                if (!command && !removed) {
                    retry = setTimeout(() => { delay = Math.min(delay * 2, COMMAND_RETRY_MAX_MS); void mount(); }, delay);
                    return;
                }
                if (node.onRemoved === onRemoved) node.onRemoved = previous;
                if (!command || removed) return;
                descriptors.set(node, command);
                mountPreview(host, bundles, node, command);
            };
            await mount();
        },
    });
}
