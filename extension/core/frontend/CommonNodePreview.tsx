import { computed, defineComponent, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { nodeResultKey } from '../../../frontend/src/host/runFileNode';
import { cacheNode, workflowCache } from '../../../frontend/src/host/workflowCache';
import { mountWidget } from '../../../frontend/src/host/mountWidget';
import { trackDomWidget } from '../../../frontend/src/host/domWidgetMounts';
import { ComfySingleSelect } from '../../../frontend/src/shared/ComfySingleSelect';
import { NodePreview } from '../../node_components/frontend/preview/NodePreview';
import { Inspector } from '../../node_components/frontend/preview/Inspector';
import { ApiError } from '../../../frontend/src/api/client';
import { errorText } from '../../../frontend/src/i18n/errorText';
import { defaultPreviewFactor } from '../../node_components/frontend/preview/settings';
import { canPreviewFile, renderFitsPreview, stretchModes, type StretchMode } from '../../node_components/frontend/preview/fitsPreview';
import './corePreview.css';

export type PreviewFile = { label: string; source: string; registeredAsset?: boolean };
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
export function mountCommonNodePreview(host: ComfyApp, node: LGraphNode, loadFiles: (signal: AbortSignal) => Promise<PreviewFile[]>,
  watchesSource = false) {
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
  node.onExecuted = function (output) {
    previous?.call(this, output);
    version.value++;
  };

  const View = defineComponent(() => {
    const { locale, t } = useI18n();
    const readMode = () => stretchModes.find(mode => mode === node.properties?.astrophoto_preview_stretch_mode)
      ?? (node.properties?.astrophoto_preview_auto_stretch === false ? 'none' : 'normal');
    const stretchMode = ref<StretchMode>(readMode());
    const linked = ref(node.properties?.astrophoto_preview_linked !== false);
    const configure = node.onConfigure;
    node.onConfigure = function (serialized) {
      configure?.call(this, serialized);
      stretchMode.value = readMode();
      linked.value = node.properties?.astrophoto_preview_linked !== false;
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
    const expanded = ref(false), inspector = ref(false), selected = ref('');
    const choices = shallowRef<PreviewFile[]>([]), image = ref(''), statusKey = ref<StatusKey>(''), statusCode = ref('');
    const metadata = shallowRef<{ width?: number; height?: number; channels?: number }>();
    const refresh = ref(0);
    const cache = workflowCache(host);
    let lastKey = '';
    const zh = () => locale.value === 'zh';
    const status = computed(() => statusCode.value ? errorText(t, statusCode.value)
      : statusKey.value ? t(STATUS_KEYS[statusKey.value]) : '');
    const clearImage = () => { if (image.value) URL.revokeObjectURL(image.value); image.value = ''; };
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
      if (watchesSource && id === String(node.id)) {
        queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
      }
      else if (node.inputs?.some((_, index) => {
        const upstream = node.getInputNode(index);
        return String(upstream?.id) === id && (upstream?.comfyClass === 'AstroPhotoFileSource' || upstream?.comfyClass === 'AstroPhotoFolderSource');
      })) queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
    };
    host.api.addEventListener('executed', executed);
    host.api.addEventListener('executing', executing);
    onUnmounted(() => { clearInterval(timer); host.api.removeEventListener('executed', executed); host.api.removeEventListener('executing', executing); clearImage(); });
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
    watch([choices, selected, () => expanded.value || inspector.value, defaultPreviewFactor, stretchMode, linked,
      () => node.comfyClass === 'AstroPhotoFileSource' ? cache?.generation.value : undefined], async ([list, value, open, factor, mode, linkChannels], _, cleanup) => {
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
        const scope = node.comfyClass === 'AstroPhotoFileSource' ? await cacheNode(host, node) : undefined;
        if (node.comfyClass === 'AstroPhotoFileSource' && !scope) throw new Error('NODE_UNAVAILABLE');
        const result = await renderFitsPreview(item.source, factor, linkChannels, mode, controller.signal,
          scope ? { ...scope, node_type: 'AstroPhotoFileSource' } : undefined);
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
    function openInspector() {
      inspector.value = true;
      if (!expanded.value) scan(true);
    }
    return () => <>
      <NodePreview expanded={expanded.value} images={image.value ? { after: image.value } : undefined}
        stretchMode={stretchMode.value} onStretchModeChange={setStretchMode}
        displayLinked={linked.value} onDisplayLinkedChange={metadata.value?.channels === 3 ? setLinked : undefined}
        badge={metadata.value?.width && metadata.value.height ? `${metadata.value.width} × ${metadata.value.height}` : undefined}
        imageAlt={zh() ? '文件预览' : 'File preview'}
        status={status.value || t('nodePreview.chooseFile')}
        onToggle={() => { expanded.value = !expanded.value; if (expanded.value && !scan(true)) invalidate(); }}
        onCompare={openInspector} />
      {expanded.value && choices.value.length > 1 && <ComfySingleSelect id={`common-preview-${node.id}`} label={zh() ? '预览文件' : 'Preview file'}
        value={selected.value} options={choices.value.map(item => ({ value: item.source, label: item.label }))}
        onChange={value => { selected.value = value; }} />}
      {inspector.value && <Inspector title={node.title} singleImage preview={{ after: image.value }} status={status.value} onClose={() => { inspector.value = false; }} />}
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
  widget.onRemove = () => { observer.disconnect(); dispose(); remove?.call(widget); };
}
