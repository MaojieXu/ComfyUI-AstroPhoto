import { defineComponent, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { isRecord } from '@/api/client';
import type { ComfyApp } from '@/host/comfy';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { mountWidget } from '@/host/mountWidget';
import { nodeResultKey } from '@/host/runFileNode';
import { Button } from '@/shared/designSystem';
import { ImagePreview } from './ImagePreview';
import { PointSelect } from './PointSelect';
import { RectangleSelect } from './RectangleSelect';
import type { ImageSize, Point, Rectangle } from './coordinates';
import { requestFitsPreview } from './fitsPreview';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
export type NodeWidget = {
  node_type: string; mode: 'input' | 'output' | 'both'; port: string;
  rectangle: string | null; point: string | null;
  output_port?: string | null;
};

export function outputPreviewUrl(host: ComfyApp, output: unknown): string | undefined {
  if (!isRecord(output) || !Array.isArray(output.astrophoto_preview_images)) return;
  const file: unknown = output.astrophoto_preview_images[0];
  if (!isRecord(file) || typeof file.filename !== 'string' || typeof file.subfolder !== 'string' || file.type !== 'temp') return;
  return host.api.apiURL('/view?' + new URLSearchParams({
    filename: file.filename, subfolder: file.subfolder, type: file.type,
  }).toString());
}

export function mountNodeWidgets(host: ComfyApp, node: Node, config: NodeWidget) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui';
  let height = 24;
  const widget = node.addDOMWidget('astrophoto_node_components', 'astrophoto-node-components', element, {
    serialize: false, hideOnZoom: false, getMinHeight: () => height, getMaxHeight: () => height,
  });
  widget.serialize = false;
  trackDomWidget(widget);
  const result = shallowRef<string>();
  const executed = node.onExecuted;
  if (config.mode !== 'input') {
    node.onExecuted = function (output) {
      executed?.call(this, output);
      result.value = outputPreviewUrl(host, output);
    };
  }
  const mountedExecuted = node.onExecuted;
  const View = defineComponent(() => {
    const { t, locale } = useI18n();
    const image = shallowRef<ImageSize & { src: string }>();
    const state = ref('');
    const selectionMode = ref(config.rectangle ? 'rectangle' : 'point');
    const rectangle = shallowRef<Rectangle>();
    const point = shallowRef<Point>();
    const selectedPreview = ref<'input' | 'output'>(config.mode === 'output' ? 'output' : 'input');

    function write(name: string, value: Point | Rectangle) {
      if (host.canvas?.read_only || host.canvas?.selectOnly) return;
      const target = node.widgets?.find(item => item.name === name);
      if (!target) return;
      const serialized = JSON.stringify(value);
      target.value = serialized;
      target.callback?.(serialized, host.canvas, node, undefined, undefined);
      node.graph?.change();
    }

    function restoreSelection() {
      for (const [name, destination] of [[config.rectangle, rectangle], [config.point, point]] as const) {
        const value = node.widgets?.find(item => item.name === name)?.value;
        if (typeof value !== 'string' || !value) continue;
        try { destination.value = JSON.parse(value); }
        catch { destination.value = undefined; }
      }
    }

    if (config.mode !== 'output') {
      const source = shallowRef<{ node: Node; slot: number; value: unknown }>();
      const scan = () => {
        const index = node.inputs?.findIndex(input => input.name === config.port) ?? -1;
        const link = index < 0 || !node.graph ? null : node.getInputLink(index);
        const upstream = link && node.getInputNode(index);
        if (!upstream || !link) { source.value = undefined; return; }
        const output = host.nodeOutputs?.[nodeResultKey(host, upstream)];
        const value = output;
        const previous = source.value;
        if (previous?.node !== upstream || previous.slot !== link.origin_slot || previous.value !== value)
          source.value = { node: upstream, slot: link.origin_slot, value };
      };
      const timer = window.setInterval(scan, 250);
      onUnmounted(() => clearInterval(timer));
      const release = () => {
        if (image.value?.src.startsWith('blob:')) URL.revokeObjectURL(image.value.src);
      };
      onUnmounted(release);
      watch([source, selectedPreview], async ([linked, selected], _, cleanup) => {
        release();
        image.value = undefined;
        if (!linked || selected !== 'input') { state.value = ''; return; }
        state.value = 'loading';
        const controller = new AbortController();
        cleanup(() => controller.abort());
        try {
          const output = host.nodeOutputs?.[nodeResultKey(host, linked.node)];
          const paths = output?.astrophoto_paths;
          const path = Array.isArray(paths) ? paths[linked.slot] : undefined;
          if (typeof path !== 'string' || !path) throw new Error('SOURCE_UNAVAILABLE');
          const response = await requestFitsPreview(path, controller.signal);
          const src = URL.createObjectURL(response.blob);
          if (controller.signal.aborted) { URL.revokeObjectURL(src); return; }
          image.value = { src, width: response.width, height: response.height };
          restoreSelection();
          state.value = '';
        } catch {
          if (!controller.signal.aborted) state.value = 'failed';
        }
      });
    }
    if (config.mode !== 'input') {
      // The host may restore execution outputs when it restores a workflow.
      const timer = requestAnimationFrame(() => {
        if (node.graph && !result.value) result.value = outputPreviewUrl(host, host.nodeOutputs?.[nodeResultKey(host, node)]);
      });
      onUnmounted(() => cancelAnimationFrame(timer));
    }

    return () => {
      const frame = selectedPreview.value === 'input' ? image.value : undefined;
      const src = selectedPreview.value === 'input' ? frame?.src : result.value;
      const overlay = frame && (selectionMode.value === 'rectangle' && config.rectangle
        ? <RectangleSelect image={frame} value={rectangle.value} onSelect={value => {
          rectangle.value = value;
          write(config.rectangle!, value);
        }} />
        : config.point && <PointSelect image={frame} value={point.value} onSelect={value => {
          point.value = value;
          write(config.point!, value);
        }} />);
      return <>
        {config.mode === 'both' && <div>
          <Button size="sm" aria-pressed={selectedPreview.value === 'input'}
            {...{ type: 'button', onClick: () => { selectedPreview.value = 'input'; } }}>
            {locale.value === 'zh' ? '输入' : 'Input'}
          </Button>
          <Button size="sm" aria-pressed={selectedPreview.value === 'output'}
            {...{ type: 'button', onClick: () => { selectedPreview.value = 'output'; } }}>
            {locale.value === 'zh' ? '输出' : 'Output'}
          </Button>
        </div>}
        {frame && config.rectangle && config.point && <div>
          <Button size="sm" aria-pressed={selectionMode.value === 'rectangle'}
            {...{ type: 'button', onClick: () => { selectionMode.value = 'rectangle'; } }}>
            {t('nodeComponents.rectangle')}
          </Button>
          <Button size="sm" aria-pressed={selectionMode.value === 'point'}
            {...{ type: 'button', onClick: () => { selectionMode.value = 'point'; } }}>
            {t('nodeComponents.point')}
          </Button>
        </div>}
        <ImagePreview src={src} overlay={overlay || undefined}
          status={src ? undefined : t(state.value ? 'nodePreview.' + state.value : 'nodePreview.noImage')} />
      </>;
    };
  });
  const dispose = mountWidget(host, element, View, {});
  const observer = new ResizeObserver(() => {
    const next = Math.max(24, element.scrollHeight);
    if (next === height) return;
    height = next;
    if (node.graph) node.setSize([node.size[0], node.computeSize()[1]]);
  });
  observer.observe(element);
  const remove = widget.onRemove;
  widget.onRemove = () => {
    if (node.onExecuted === mountedExecuted) node.onExecuted = executed;
    observer.disconnect();
    dispose();
    remove?.call(widget);
  };
}
