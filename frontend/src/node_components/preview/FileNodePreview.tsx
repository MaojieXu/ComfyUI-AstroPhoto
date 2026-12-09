import { computed, defineComponent, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ComfyApp } from '@/host/comfy';
import { nodeResultKey, sourceWidget } from '@/host/runFileNode';
import { cacheNode, workflowCache } from '@/host/workflowCache';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { NodePreview } from './NodePreview';
import { Inspector } from './Inspector';
import { ParameterControls, type ParametersState } from './previewParameters';
import { analysisRows } from './inspectorSections';
import { ApiError, isRecord } from '@/api/client';
import { errorText } from '@/i18n/errorText';
import { defaultPreviewFactor, isDisplayFactor, type DisplayFactor } from './settings';
import { canPreviewFile, renderFitsPreview, stretchModes, type StretchMode } from './fitsPreview';
import type { FileNodeWidget } from '../bindings';
import { connectedFiles, outputFiles, type PreviewFile } from './inputFiles';
import './fileNodePreview.css';

type StatusKey = '' | 'reading' | 'noFits' | 'unreadable' | 'generating' | 'checking' | 'cancelled' | 'failed';
const STATUS_KEYS: Record<Exclude<StatusKey, ''>, string> = {
  reading: 'nodePreview.readingFiles',
  noFits: 'nodePreview.noFits',
  unreadable: 'nodePreview.unreadable',
  generating: 'nodePreview.generating',
  checking: 'nodePreview.checking',
  cancelled: 'nodePreview.cancelled',
  failed: 'nodePreview.failed',
};
export type LGraphNode = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

/** A display-only FITS preview. It never changes a node's workflow outputs. */
export function mountFileNodePreview(host: ComfyApp, node: LGraphNode, config: FileNodeWidget) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui ap-core-preview-widget';
  let height = 40;
  const widget = node.addDOMWidget('astrophoto_common_preview', 'astrophoto-common-preview', element, {
    serialize: false, hideOnZoom: false, getMinHeight: () => height, getMaxHeight: () => height,
  });
  widget.serialize = false;
  trackDomWidget(widget);
  const previous = node.onExecuted;
  const version = ref(0);
  let result = '';
  const executedNode: NonNullable<LGraphNode['onExecuted']> = function (this: LGraphNode, output) {
    previous?.call(this, output);
    if (config.result_key && isRecord(output)) {
      const values = output[config.result_key];
      result = Array.isArray(values) && typeof values[0] === 'string' ? values[0] : '';
    }
    version.value++;
  };
  node.onExecuted = executedNode;

  async function loadFiles(signal: AbortSignal): Promise<PreviewFile[]> {
    if (config.origin === 'result') {
      return result ? [{ label: '', source: result, registeredAsset: true }] : [];
    }
    if (config.origin === 'source') {
      const slot = config.source_slot;
      return slot === null ? [] : outputFiles(host, node, String(node.outputs?.[slot]?.type), slot, signal);
    }
    const inputs = node.inputs ?? [];
    if (config.port) {
      const index = inputs.findIndex(input => input.name === config.port);
      if (index < 0) return [];
      return connectedFiles(host, node, index, signal);
    }
    const files: PreviewFile[] = [];
    for (const [index] of inputs.entries()) {
      try {
        files.push(...await connectedFiles(host, node, index, signal));
      } catch {
        signal.throwIfAborted();
        // Other inputs can still be previewed when an upstream result is unavailable.
      }
    }
    return files;
  }

  const View = defineComponent(() => {
    const { t } = useI18n();
    const readMode = () => stretchModes.find(mode => mode === node.properties?.astrophoto_preview_stretch_mode)
      ?? (node.properties?.astrophoto_preview_auto_stretch === false ? 'none' : 'normal');
    const stretchMode = ref<StretchMode>(readMode());
    const linked = ref(node.properties?.astrophoto_preview_linked !== false);
    const configure = node.onConfigure;
    node.onConfigure = function (serialized) {
      configure?.call(this, serialized);
      stretchMode.value = readMode();
      linked.value = node.properties?.astrophoto_preview_linked !== false;
      override.value = isDisplayFactor(node.properties?.astrophoto_preview_factor)
        ? node.properties.astrophoto_preview_factor : undefined;
    };
    function setStretchMode(mode: StretchMode) {
      if (!node.graph || host.canvas?.read_only || host.canvas?.selectOnly) return;
      (node.properties ??= {}).astrophoto_preview_stretch_mode = mode;
      stretchMode.value = mode;
      node.graph.change();
    }
    function setLinked(value: boolean) {
      if (!node.graph || host.canvas?.read_only || host.canvas?.selectOnly) return;
      (node.properties ??= {}).astrophoto_preview_linked = value;
      linked.value = value;
      node.graph.change();
    }
    const readonly = computed(() => Boolean(host.canvas?.read_only || host.canvas?.selectOnly));
    const declared = config.inspector ?? { analysis: [], parameters: [] };
    const parameters = declared.parameters;
    // A node-level choice wins; otherwise the node follows the library default resolution.
    const override = ref<DisplayFactor | undefined>(
        isDisplayFactor(node.properties?.astrophoto_preview_factor) ? node.properties.astrophoto_preview_factor : undefined);
    const factor = computed<DisplayFactor>(() => override.value ?? defaultPreviewFactor.value);
    function setFactor(next: DisplayFactor) {
        if (!node.graph || host.canvas?.read_only || host.canvas?.selectOnly) return;
        (node.properties ??= {}).astrophoto_preview_factor = next;
        override.value = next;
        node.graph.change();
    }
    const state: ParametersState = {
        stretchMode, linked, factor, setStretchMode, setLinked, setFactor,
        get readonly() { return readonly.value; },
    };
    const expanded = ref(false), inspector = ref(false), selected = ref('');
    const before = ref('');
    let beforeKey = '';
    const choices = shallowRef<PreviewFile[]>([]), image = ref(''), statusKey = ref<StatusKey>(''), statusCode = ref('');
    const metadata = shallowRef<{ width?: number; height?: number; channels?: number; bitpix?: number;
      sourceWidth?: number; sourceHeight?: number }>();
    const refresh = ref(0);
    const cache = workflowCache(host);
    let lastKey = '';
    const status = computed(() => statusCode.value ? errorText(t, statusCode.value)
      : statusKey.value ? t(STATUS_KEYS[statusKey.value]) : '');
    const clearImage = () => { if (image.value) URL.revokeObjectURL(image.value); image.value = ''; };
    const clearBefore = () => { if (before.value) URL.revokeObjectURL(before.value); before.value = ''; beforeKey = ''; };
    const inputChoices = async (signal: AbortSignal) => {
      if (!node.graph) return [];
      const files = await loadFiles(signal);
      const items = files.filter(file => file.registeredAsset || canPreviewFile(file.source));
      const unique = [...new Map(items.map(item => [item.source, item])).values()];
      const counts = new Map<string, number>();
      for (const item of unique) counts.set(item.label, (counts.get(item.label) ?? 0) + 1);
      return unique.map(item => counts.get(item.label)! > 1 ? { ...item, label: `${item.label} — ${item.source}` } : item);
    };
    const invalidate = () => { clearImage(); choices.value = []; statusCode.value = ''; statusKey.value = 'reading'; refresh.value++; };
    const scan = (force = false): boolean => {
      if (!force && !expanded.value && !inspector.value) return false;
      const key = JSON.stringify([node.widgets?.map(item => [item.name, item.value]),
        node.graph ? node.inputs?.map((_, index) => {
          const link = node.getInputLink(index), upstream = link && node.getInputNode(index);
          return [link?.origin_slot, upstream?.id, upstream?.widgets?.map(item => [item.name, item.value]), upstream && host.nodeOutputs?.[nodeResultKey(host, upstream)]];
        }) : null, version.value]);
      if (key !== lastKey) { lastKey = key; invalidate(); return true; }
      return false;
    };
    const timer = window.setInterval(scan, 400);
    const executed = (event: CustomEvent) => {
      if (!node.graph || (!expanded.value && !inspector.value)) return;
      const eventId = host.extensionManager.workflow.executionIdToCurrentId(String(event.detail?.node));
      if (eventId !== undefined && node.inputs?.some((_, index) => String(node.getInputNode(index)?.id) === eventId)) {
        queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
      }
    };
    const executing = (event: CustomEvent) => {
      if (!node.graph || (!expanded.value && !inspector.value)) return;
      const id = host.extensionManager.workflow.executionIdToCurrentId(String(typeof event.detail === 'string' ? event.detail : event.detail?.node));
      if (id === undefined) return;
      if (config.origin === 'source' && id === String(node.id)) {
        queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
      }
      else if (node.inputs?.some((_, index) => {
        const upstream = node.getInputNode(index);
        return upstream && String(upstream.id) === id && sourceWidget(upstream);
      })) queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
    };
    host.api.addEventListener('executed', executed);
    host.api.addEventListener('executing', executing);
    onUnmounted(() => { clearInterval(timer); host.api.removeEventListener('executed', executed); host.api.removeEventListener('executing', executing); clearImage(); clearBefore(); });
    let resolvedRevision = -1;
    let renderedKey = '';
    let recoveredSource = '';
    watch([() => expanded.value || inspector.value, refresh], async ([open, revision], _, cleanup) => {
      if (!open) return;
      if (revision === resolvedRevision && image.value) return;
      const controller = new AbortController();
      cleanup(() => controller.abort());
      statusKey.value = 'reading'; statusCode.value = '';
      try {
        const next = await inputChoices(controller.signal);
        if (controller.signal.aborted) return;
        resolvedRevision = revision;
        choices.value = next;
        if (!next.some(item => item.source === selected.value)) selected.value = next[0]?.source ?? '';
        if (!next.length) { clearImage(); statusKey.value = 'noFits'; }
        else statusKey.value = '';
      } catch { if (!controller.signal.aborted) { choices.value = []; clearImage(); statusKey.value = 'unreadable'; } }
    });
    watch([choices, selected, () => expanded.value || inspector.value, factor, stretchMode, linked,
      () => config.cached ? cache?.generation.value : undefined], async ([list, value, open, factor, mode, linkChannels], _, cleanup) => {
      if (!open) return;
      const item = list.find(choice => choice.source === value);
      if (!item) return;
      const key = JSON.stringify([refresh.value, item.source, factor, mode, linkChannels, cache?.generation.value]);
      if (key === renderedKey && image.value) return;
      const controller = new AbortController();
      cleanup(() => controller.abort());
      clearImage();
      statusKey.value = 'generating'; statusCode.value = '';
      let after: string | undefined;
      try {
        const scope = config.cached ? await cacheNode(host, node) : undefined;
        if (config.cached && !scope) throw new Error('NODE_UNAVAILABLE');
        const result = await renderFitsPreview(item.source, factor, linkChannels, mode, controller.signal,
          scope ? { ...scope, node_type: config.node_type } : undefined);
        after = result.after;
        if (!controller.signal.aborted) { image.value = after; after = undefined; metadata.value = result; renderedKey = key; recoveredSource = ''; statusKey.value = ''; statusCode.value = ''; }
      } catch (error) {
        if (!controller.signal.aborted) {
          clearImage();
          const code = error instanceof ApiError ? error.code : '';
          if (code === 'OPERATION_CANCELLED' && cache && recoveredSource !== item.source) {
            recoveredSource = item.source;
            cache.resync();
            return;
          }
          statusKey.value = !code ? 'failed' : code === 'PREVIEW_CANCELLED' ? 'cancelled' : '';
          statusCode.value = statusKey.value ? '' : code;
        }
      } finally {
        if (after) URL.revokeObjectURL(after);
      }
    });
    watch([() => inspector.value, selected, factor, stretchMode,
      () => config.cached ? cache?.generation.value : undefined], async ([open, value, factor, mode], _, cleanup) => {
      if (!open || mode === 'none') return clearBefore();
      const item = choices.value.find(choice => choice.source === value);
      if (!item) return;
      const comparisonKey = JSON.stringify([item.source, factor]);
      if (beforeKey === comparisonKey) return;
      const controller = new AbortController();
      cleanup(() => controller.abort());
      const scope = config.cached ? await cacheNode(host, node) : undefined;
      try {
        const unstretched = await renderFitsPreview(item.source, factor, linked.value, 'none', controller.signal,
          scope ? { ...scope, node_type: config.node_type } : undefined);
        if (controller.signal.aborted) { URL.revokeObjectURL(unstretched.after); return; }
        clearBefore();
        before.value = unstretched.after;
        beforeKey = comparisonKey;
      } catch { /* the comparison pane stays empty when the unstretched render fails */ }
    });
    function openInspector() {
      inspector.value = true;
      if (!expanded.value) scan(true);
    }
    return () => <>
      <NodePreview expanded={expanded.value} images={image.value ? { after: image.value } : undefined}
        stretchMode={parameters.includes('stretch_mode') ? stretchMode.value : undefined}
        onStretchModeChange={parameters.includes('stretch_mode') ? setStretchMode : undefined}
        displayLinked={parameters.includes('linked') ? linked.value : undefined}
        onDisplayLinkedChange={parameters.includes('linked') && metadata.value?.channels === 3 ? setLinked : undefined}
        badge={metadata.value?.width && metadata.value.height ? `${metadata.value.width} × ${metadata.value.height}` : undefined}
        imageAlt={t('nodeComponents.filePreview')}
        files={choices.value.map(item => ({ value: item.source, label: item.label }))}
        fileValue={selected.value} filesId={`common-preview-${node.id}`} onFileChange={value => { selected.value = value; }}
        status={status.value || t('nodePreview.chooseFile')}
        onToggle={() => { expanded.value = !expanded.value; if (expanded.value && !scan(true)) invalidate(); }}
        onCompare={config.inspector ? openInspector : undefined} />
      {inspector.value && config.inspector && <Inspector title={node.title}
        preview={{ before: stretchMode.value === 'none' ? undefined : before.value || undefined, after: image.value,
          aligned: true, width: metadata.value?.width, height: metadata.value?.height }}
        analysis={declared.analysis.length ? <dl>{analysisRows(declared.analysis, {
          sourceLabel: choices.value.find(item => item.source === selected.value)?.label ?? selected.value,
          width: metadata.value?.sourceWidth, height: metadata.value?.sourceHeight,
          channels: metadata.value?.channels, bitpix: metadata.value?.bitpix,
          stretchMode: stretchMode.value, factor: factor.value,
        }, t).map(row => <div class="ap-inspector-value" key={row.label}><dt>{row.label}</dt><dd>{row.value}</dd></div>)}</dl> : undefined}
        files={choices.value.map(item => ({ value: item.source, label: item.label }))}
        fileValue={selected.value} onFileChange={value => { selected.value = value; }}
        tools={parameters.length ? <ParameterControls kinds={parameters} state={state} inline
          linkable={metadata.value?.channels === 3} /> : undefined}
        status={status.value}
        refreshLabel={t('actions.refresh')}
        refreshDisabled={statusKey.value === 'reading' || statusKey.value === 'generating'}
        onRefresh={() => { if (!scan(true)) invalidate(); }}
        onClose={() => { inspector.value = false; }} />}
    </>;
  });
  const dispose = mountWidget(host, element, View, {});
  const observer = new ResizeObserver(() => {
    if (!node.graph || !element.offsetHeight || height === element.offsetHeight) return;
    height = element.offsetHeight;
    node.setSize([node.size[0], node.computeSize()[1]]);
    node.setDirtyCanvas(true, true);
  });
  observer.observe(element);
  const remove = widget.onRemove;
  widget.onRemove = () => {
    if (node.onExecuted === executedNode) node.onExecuted = previous;
    observer.disconnect();
    dispose();
    remove?.call(widget);
  };
}
