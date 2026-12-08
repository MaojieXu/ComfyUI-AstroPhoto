import { defineComponent, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { isRecord, requestJson } from '../../../frontend/src/api/client';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { trackDomWidget } from '../../../frontend/src/host/domWidgetMounts';
import { mountWidget } from '../../../frontend/src/host/mountWidget';
import { nodeResultKey, sourcePath } from '../../../frontend/src/host/runFileNode';
import { Button } from '../../../frontend/src/shared/designSystem';
import { ImagePreview } from './ImagePreview';
import { PointSelect } from './PointSelect';
import { RectangleSelect } from './RectangleSelect';
import type { ImageSize, Point, Rectangle } from './coordinates';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
export type NodeWidget = {
  node_type: string; mode: 'input' | 'output'; port: string;
  rectangle: string | null; point: string | null;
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
  if (config.mode === 'output') {
    node.onExecuted = function (output) {
      executed?.call(this, output);
      result.value = outputPreviewUrl(host, output);
    };
  }
  const mountedExecuted = node.onExecuted;
  const View = defineComponent(() => {
    const { t } = useI18n();
    const image = shallowRef<ImageSize & { src: string }>();
    const state = ref('');
    const selectionMode = ref(config.rectangle ? 'rectangle' : 'point');
    const rectangle = shallowRef<Rectangle>();
    const point = shallowRef<Point>();

    function write(name: string, value: Point | Rectangle) {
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

    if (config.mode === 'input') {
      const source = shallowRef<{ node: Node; slot: number; value: unknown }>();
      const scan = () => {
        const index = node.inputs?.findIndex(input => input.name === config.port) ?? -1;
        const link = index < 0 || !node.graph ? null : node.getInputLink(index);
        const upstream = link && node.getInputNode(index);
        if (!upstream || !link) { source.value = undefined; return; }
        const output = host.nodeOutputs?.[nodeResultKey(host, upstream)];
        const value = upstream.widgets?.find(item => item.name === 'source')?.value ?? output;
        const previous = source.value;
        if (previous?.node !== upstream || previous.slot !== link.origin_slot || previous.value !== value)
          source.value = { node: upstream, slot: link.origin_slot, value };
      };
      const timer = window.setInterval(scan, 250);
      onUnmounted(() => clearInterval(timer));
      watch(source, async (linked, _, cleanup) => {
        image.value = undefined;
        if (!linked) { state.value = ''; return; }
        state.value = 'loading';
        const controller = new AbortController();
        cleanup(() => controller.abort());
        try {
          const path = await sourcePath(host, linked.node, 'IMAGE_PATH', linked.slot, controller.signal);
          const response = await requestJson('/astrophoto/v1/node-components/fits-preview', 'POST',
            { image_path: path }, controller.signal);
          if (controller.signal.aborted) return;
          if (!isRecord(response) || typeof response.png !== 'string' ||
              typeof response.width !== 'number' || typeof response.height !== 'number') throw new Error('Invalid preview');
          image.value = { src: 'data:image/png;base64,' + response.png, width: response.width, height: response.height };
          restoreSelection();
          state.value = '';
        } catch {
          if (!controller.signal.aborted) state.value = 'failed';
        }
      });
    } else {
      // The host may restore execution outputs when it restores a workflow.
      const timer = requestAnimationFrame(() => {
        if (node.graph && !result.value) result.value = outputPreviewUrl(host, host.nodeOutputs?.[nodeResultKey(host, node)]);
      });
      onUnmounted(() => cancelAnimationFrame(timer));
    }

    return () => {
      const frame = image.value;
      const src = frame?.src ?? result.value;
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
