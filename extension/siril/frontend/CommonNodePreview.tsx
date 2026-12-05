import { defineComponent, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { browseDirectory } from '../../../frontend/src/api/storage';
import { nodeResultKey, sourcePath } from '../../../frontend/src/host/runFileNode';
import { mountWidget } from '../../../frontend/src/host/mountWidget';
import { trackDomWidget } from '../../../frontend/src/host/domWidgetMounts';
import { ComfySingleSelect } from '../../../frontend/src/shared/ComfySingleSelect';
import { NodePreview } from '../../../frontend/src/features/nodes/preview/NodePreview';
import { Inspector } from '../../../frontend/src/features/nodes/preview/Inspector';
import { retireNodeResultScope } from '../../../frontend/src/host/nodeResultScope';
import { renderCandidate, validatePreview } from './api';
import { ApiError } from '../../../frontend/src/api/client';

type Choice = { label: string; source: string };
type LGraphNode = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

/** A display-only FITS preview. It never changes a node's workflow outputs. */
export function mountCommonNodePreview(host: ComfyApp, node: LGraphNode) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui ap-siril-widget ap-siril-preview-widget';
  let height = 40;
  const widget = node.addDOMWidget('astrophoto_common_preview', 'astrophoto-common-preview', element, {
    serialize: false, hideOnZoom: false, getMinHeight: () => height, getMaxHeight: () => height,
  });
  widget.serialize = false;
  trackDomWidget(widget);
  let collected = '';
  const previous = node.onExecuted;
  const version = ref(0);
  const owner = crypto.randomUUID();
  node.onExecuted = function (output) {
    previous?.call(this, output);
    const ids = (output as unknown as { astrophoto_asset_id?: string[] }).astrophoto_asset_id;
    collected = ids?.[0] ?? '';
    version.value++;
  };

  const View = defineComponent(() => {
    const { locale } = useI18n();
    const expanded = ref(false), inspector = ref(false), selected = ref(''), checking = ref(false);
    const choices = shallowRef<Choice[]>([]), image = ref(''), status = ref('');
    const refresh = ref(0);
    let lastKey = '', lastJobId = '';
    let validation: AbortController | undefined;
    const zh = () => locale.value === 'zh';
    const clearImage = () => { if (image.value) URL.revokeObjectURL(image.value); image.value = ''; };
    const inputChoices = async (signal: AbortSignal): Promise<Choice[]> => {
      if (!node.graph) return [];
      const id = node.comfyClass;
      if (id === 'AstroPhotoCollectResult') return collected ? [{ label: zh() ? '入库结果' : 'Collected result', source: collected }] : [];
      if (id === 'AstroPhotoFileSource' || id === 'AstroPhotoFolderSource') {
        const source = await sourcePath(host, node, id === 'AstroPhotoFileSource' ? 'IMAGE_PATH' : 'FOLDER_PATH', 0);
        if (id === 'AstroPhotoFileSource') return /\.(fits?|fts)$/i.test(source) ? [{ label: source.split(/[\\/]/).pop() || source, source }] : [];
        const listing = await browseDirectory(source, true, signal);
        return listing.files.filter(file => /\.(fits?|fts)$/i.test(file.name)).map(file => ({ label: file.name, source: file.path }));
      }
      const items: Choice[] = [];
      for (let index = 0; index < (node.inputs?.length ?? 0); index++) {
        const link = node.getInputLink(index), upstream = link && node.getInputNode(index), type = node.inputs[index].type;
        if (!link || !upstream || (type !== 'IMAGE_PATH' && type !== 'FOLDER_PATH')) continue;
        try {
        const source = await sourcePath(host, upstream, String(type), link.origin_slot);
        if (type === 'IMAGE_PATH') { if (/\.(fits?|fts)$/i.test(source)) items.push({ label: source.split(/[\\/]/).pop() || source, source }); }
        else {
          const listing = await browseDirectory(source, true, signal);
          let names = listing.files.filter(file => /\.(fits?|fts)$/i.test(file.name)).map(file => file.name);
          if (id === 'AstroPhotoExtractFiles') {
            try {
              const value = node.widgets?.find(item => item.name === 'selection')?.value;
              const chosen: unknown = JSON.parse(String(value));
              names = Array.isArray(chosen) ? names.filter(name => chosen.includes(name)) : [];
            } catch { names = []; }
          }
          items.push(...listing.files.filter(file => names.includes(file.name)).map(file => ({ label: file.name, source: file.path })));
        }
        } catch (error) {
          if (signal.aborted || id !== 'AstroPhotoAggregate') throw error;
          // Other connected inputs may still contain usable FITS files.
        }
      }
      const unique = [...new Map(items.map(item => [item.source, item])).values()];
      const counts = new Map<string, number>();
      for (const item of unique) counts.set(item.label, (counts.get(item.label) ?? 0) + 1);
      return unique.map(item => counts.get(item.label)! > 1 ? { ...item, label: `${item.label} — ${item.source}` } : item);
    };
    const invalidate = () => { validation?.abort(); validation = undefined; checking.value = false; clearImage(); choices.value = []; status.value = zh() ? '正在读取文件…' : 'Loading files…'; refresh.value++; };
    const scan = (force = false): boolean => {
      if (!force && !expanded.value && !inspector.value) return false;
      const key = JSON.stringify([node.widgets?.map(item => [item.name, item.value]),
        node.graph ? node.inputs?.map((_, index) => {
          const link = node.getInputLink(index), upstream = link && node.getInputNode(index);
          return [link?.origin_slot, upstream?.id, upstream?.widgets?.map(item => [item.name, item.value]), upstream && host.nodeOutputs?.[nodeResultKey(host, upstream)]];
        }) : null, collected, version.value]);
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
      if ((node.comfyClass === 'AstroPhotoFileSource' || node.comfyClass === 'AstroPhotoFolderSource') && id === String(node.id)) {
        queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
      }
      else if (node.inputs?.some((_, index) => {
        const upstream = node.getInputNode(index);
        return String(upstream?.id) === id && (upstream?.comfyClass === 'AstroPhotoFileSource' || upstream?.comfyClass === 'AstroPhotoFolderSource');
      })) queueMicrotask(() => { if (expanded.value || inspector.value) { if (!scan(true)) invalidate(); } });
    };
    host.api.addEventListener('executed', executed);
    host.api.addEventListener('executing', executing);
    onUnmounted(() => { clearInterval(timer); validation?.abort(); host.api.removeEventListener('executed', executed); host.api.removeEventListener('executing', executing); clearImage(); });
    let resolvedRevision = -1;
    let renderedKey = '';
    watch([() => expanded.value || inspector.value, refresh], async ([open, revision], _, cleanup) => {
      if (!open) return;
      if (revision === resolvedRevision && image.value) return;
      const controller = new AbortController();
      cleanup(() => controller.abort());
      status.value = zh() ? '正在读取文件…' : 'Loading files…';
      try {
        const next = await inputChoices(controller.signal);
        if (controller.signal.aborted) return;
        resolvedRevision = revision;
        choices.value = next;
        if (!next.some(item => item.source === selected.value)) selected.value = next[0]?.source ?? '';
        if (!next.length) { clearImage(); status.value = zh() ? '没有可预览的 FITS 文件。' : 'No FITS file available to preview.'; }
        else status.value = '';
      } catch { if (!controller.signal.aborted) { choices.value = []; clearImage(); status.value = zh() ? '无法读取文件，请检查输入。' : 'Unable to read the input.'; } }
    });
    watch([choices, selected, () => expanded.value || inspector.value], async ([list, value, open], _, cleanup) => {
      if (!open) return;
      const item = list.find(choice => choice.source === value);
      if (!item) return;
      const key = JSON.stringify([refresh.value, item.source]);
      if (key === renderedKey && image.value) return;
      const controller = new AbortController();
      cleanup(() => controller.abort());
      clearImage();
      status.value = zh() ? '正在生成预览…' : 'Generating preview…';
      let before: string | undefined, after: string | undefined;
      try {
        const result = await renderCandidate('autostretch', item.source, owner, {}, controller.signal, 2, undefined, true);
        before = result.before; after = result.after;
        if (result.state !== 'ready' || !after) throw new ApiError(result.error || 'PREVIEW_FAILED');
        if (!controller.signal.aborted) { image.value = after; after = undefined; lastJobId = result.jobId ?? ''; renderedKey = key; status.value = ''; }
      } catch (error) {
        if (!controller.signal.aborted) {
          clearImage();
          const code = error instanceof ApiError ? error.code : '';
          status.value = code === 'SIRIL_DISABLED' ? (zh() ? 'Siril 已停用，请在设置中启用。' : 'Siril is disabled. Enable it in Settings.')
            : code === 'SIRIL_NOT_CONFIGURED' ? (zh() ? '尚未配置 Siril，请在设置中配置。' : 'Siril is not configured. Configure it in Settings.')
              : code === 'SIRIL_NOT_FOUND' ? (zh() ? '找不到 Siril，请在设置中重新选择。' : 'Siril was not found. Select it again in Settings.')
              : code === 'SIRIL_REVALIDATION_REQUIRED' || code === 'SIRIL_EXECUTABLE_INVALID' ? (zh() ? 'Siril 需要重新验证，请在设置中重新配置。' : 'Siril needs to be verified again in Settings.')
              : (zh() ? '预览失败，请检查文件。' : 'Preview failed. Check the file.');
        }
      } finally {
        if (before) URL.revokeObjectURL(before);
        if (after) URL.revokeObjectURL(after);
      }
    });
    async function openInspector() {
      if (!image.value || checking.value) return;
      const wasClosed = !expanded.value;
      inspector.value = true;
      if (!wasClosed || scan(true)) return;
      if (!lastJobId) { invalidate(); return; }
      const controller = new AbortController();
      validation?.abort(); validation = controller;
      const revision = refresh.value;
      checking.value = true;
      status.value = zh() ? '正在检查预览…' : 'Checking preview…';
      try {
        const [next] = await Promise.all([inputChoices(controller.signal), validatePreview(lastJobId, controller.signal)]);
        if (!controller.signal.aborted && revision === refresh.value) {
          if (JSON.stringify(next) !== JSON.stringify(choices.value)) invalidate();
          else status.value = '';
        }
      } catch {
        if (!controller.signal.aborted && revision === refresh.value) invalidate();
      } finally {
        if (validation === controller) { validation = undefined; checking.value = false; }
      }
    }
    return () => <>
      <NodePreview expanded={expanded.value} images={image.value && !checking.value ? { after: image.value } : undefined}
        imageAlt={zh() ? '文件预览' : 'File preview'}
        status={status.value || (zh() ? '选择文件以预览。' : 'Choose a file to preview.')}
        onToggle={() => { expanded.value = !expanded.value; if (expanded.value && !scan(true)) invalidate(); }}
        onCompare={() => { void openInspector(); }} />
      {expanded.value && choices.value.length > 1 && <ComfySingleSelect id={`common-preview-${node.id}`} label={zh() ? '预览文件' : 'Preview file'}
        value={selected.value} options={choices.value.map(item => ({ value: item.source, label: item.label }))}
        onChange={value => { selected.value = value; }} />}
      {inspector.value && <Inspector title={node.title} singleImage preview={{ after: checking.value ? '' : image.value }} status={status.value} onClose={() => { inspector.value = false; validation?.abort(); validation = undefined; checking.value = false; }} />}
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
  widget.onRemove = () => { observer.disconnect(); dispose(); retireNodeResultScope(owner); remove?.call(widget); };
}
