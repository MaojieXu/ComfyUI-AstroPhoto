import { defineComponent, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { FrontendBundle } from '../../../../frontend/src/bundles/types';
import type { ComfyApp } from '../../../../frontend/src/host/comfy';
import { getJson, isRecord, requestJson } from '../../../../frontend/src/api/client';
import { NodePreview } from './NodePreview';
import { Inspector } from './Inspector';
import { useDisplaySettings } from './sessionSettings';
import { mountWidget } from '../../../../frontend/src/host/mountWidget';
import { trackDomWidget } from '../../../../frontend/src/host/domWidgetMounts';
import { sourcePath } from '../../../../frontend/src/host/runFileNode';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
type Capability = { node_type: string; trigger: string; source_input: string; parameters: string[] };

/** Attach common previews only to capabilities explicitly offered by the host. */
export function registerDeclaredPreviews(host: ComfyApp, bundles: readonly FrontendBundle[]) {
    let capabilities: Promise<Capability[]> | undefined;
    const load = () => capabilities ??= getJson('/astrophoto/v1/previews/nodes').then(value => {
        if (!isRecord(value) || !Array.isArray(value.nodes)) throw new Error('Invalid preview capabilities');
        return value.nodes.filter((item: unknown): item is Capability => isRecord(item) &&
            typeof item.node_type === 'string' && item.trigger === 'parameter_change' &&
            typeof item.source_input === 'string' && Array.isArray(item.parameters) &&
            item.parameters.every((name: unknown) => typeof name === 'string'));
    });
    host.registerExtension({
        name: 'AstroPhoto.DeclaredPreviews',
        async nodeCreated(node) {
            if (!node.comfyClass?.startsWith('AstroPhoto')) return;
            let capability: Capability | undefined;
            try { capability = (await load()).find(item => item.node_type === node.comfyClass); }
            catch (error) { console.error('Could not load node preview capabilities', error); capabilities = undefined; return; }
            if (!capability) return;
            mountDeclaredPreview(host, node, capability, bundles);
        },
    });
}

function mountDeclaredPreview(host: ComfyApp, node: Node, capability: Capability, bundles: readonly FrontendBundle[]) {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-declared-preview-widget';
    let height = 40;
    const widget = node.addDOMWidget('astrophoto_declared_preview', 'astrophoto-declared-preview', element, {
        serialize: false, hideOnZoom: false, getMinHeight: () => height, getMaxHeight: () => height,
    });
    widget.serialize = false;
    trackDomWidget(widget);
    const View = defineComponent(() => {
        const { t } = useI18n();
        const options = useDisplaySettings(node);
        const expanded = ref(false);
        const inspector = ref(false);
        const state = ref('');
        const fingerprint = ref('');
        const refresh = ref(0);
        const images = shallowRef<{ before: string; after: string }>();
        let pending: AbortController | undefined;
        const scan = () => {
            const slot = (node.inputs ?? []).findIndex(input => input.name === capability.source_input);
            const source = slot < 0 || !node.graph ? null : node.getInputNode(slot);
            const link = slot < 0 || !node.graph ? null : node.getInputLink(slot);
            const values = capability.parameters.map(name => node.widgets?.find(item => item.name === name)?.value);
            fingerprint.value = JSON.stringify([source?.id, link?.origin_slot, source?.widgets?.map(item => item.value),
                source && host.nodeOutputs?.[host.extensionManager.workflow.nodeToNodeLocatorId(source)], values]);
        };
        const timer = window.setInterval(() => { if (expanded.value || inspector.value) scan(); }, 250);
        onUnmounted(() => { clearInterval(timer); pending?.abort(); });
        watch([expanded, inspector, fingerprint, options.factor, options.linked, refresh], ([open, inspect], _, cleanup) => {
            pending?.abort();
            if (!open && !inspect) return;
            const controller = new AbortController();
            pending = controller;
            const run = window.setTimeout(async () => {
                try {
                    const slot = (node.inputs ?? []).findIndex(input => input.name === capability.source_input);
                    const source = slot < 0 ? null : node.getInputNode(slot);
                    const link = slot < 0 ? null : node.getInputLink(slot);
                    if (!source || !link) { images.value = undefined; state.value = t('nodePreview.noImage'); return; }
                    state.value = t('nodePreview.loading');
                    const path = await sourcePath(host, source, 'IMAGE_PATH', link.origin_slot);
                    const parameters = Object.fromEntries(capability.parameters.map(name => [name, node.widgets?.find(item => item.name === name)?.value]));
                    const response = await requestJson('/astrophoto/v1/previews/nodes/' + encodeURIComponent(capability.node_type),
                        'POST', { image_path: path, parameters, display_factor: options.factor.value, display_linked: options.linked.value }, controller.signal, null);
                    if (controller.signal.aborted) return;
                    if (!isRecord(response) || typeof response.before_png !== 'string' || typeof response.after_png !== 'string') throw new Error('Invalid preview');
                    images.value = { before: `data:image/png;base64,${response.before_png}`, after: `data:image/png;base64,${response.after_png}` };
                    state.value = '';
                } catch {
                    if (!controller.signal.aborted) { images.value = undefined; state.value = t('nodePreview.failed'); }
                }
            }, 500);
            cleanup(() => { clearTimeout(run); controller.abort(); });
        });
        return () => <>
            <NodePreview expanded={expanded.value} images={images.value} status={state.value} badge={state.value || undefined}
                displayFactor={options.factor.value} onDisplayFactorChange={value => { options.factor.value = value; }}
                displayLinked={options.linked.value} onDisplayLinkedChange={value => { options.linked.value = value; }}
                onToggle={() => { expanded.value = !expanded.value; if (expanded.value) scan(); }}
                onRefresh={() => { scan(); refresh.value++; }}
                onCompare={() => { inspector.value = true; scan(); }} />
            {inspector.value && <Inspector preview={images.value} title={node.title} onClose={() => { inspector.value = false; }} />}
        </>;
    });
    const dispose = mountWidget(host, element, View, {}, bundles);
    const observer = new ResizeObserver(() => {
        height = Math.max(40, element.scrollHeight);
        node.setSize?.(node.computeSize());
        host.canvas?.setDirty(true, true);
    });
    observer.observe(element);
    const remove = widget.onRemove;
    widget.onRemove = () => { observer.disconnect(); dispose(); remove?.call(widget); };
}
