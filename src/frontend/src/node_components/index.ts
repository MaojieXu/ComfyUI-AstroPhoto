import type { ComfyApp } from '@/host/comfy';
import { mountDeclared } from './renderer';
import { nodeBindings } from './bindings';
import { registerFileWidgets } from './fileWidgets';
import { mountCollectLabels } from './nodeActions';
import { mountFileNodePreview } from './preview/FileNodePreview';
import { mountNodeWidgets } from './preview/mountNodeWidgets';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

export function registerNodeComponents(host: ComfyApp) {
  registerFileWidgets(host);
  const pending = new Map<Node, () => Promise<void>>();
  const registered = new WeakSet<Node>();
  let reconnects = 0;
  host.api.addEventListener('reconnected', () => {
    reconnects++;
    for (const retry of pending.values()) void retry();
  });
  host.registerExtension({
    name: 'AstroPhoto.NodeComponents',
    nodeCreated(node) {
      const type = node.comfyClass;
      if (!type || registered.has(node)) return;
      registered.add(node);
      const owner = node.graph;
      const previous = node.onRemoved;
      let loading = false;
      function finish() {
        pending.delete(node);
        if (node.onRemoved === removed) node.onRemoved = previous;
      }
      const removed = function (this: Node) {
        finish();
        previous?.call(this);
      };
      node.onRemoved = removed;

      const load = async (): Promise<void> => {
        if (loading || !pending.has(node)) return;
        loading = true;
        const started = reconnects;
        let bindings;
        try {
          bindings = await nodeBindings(host);
        } catch (error) {
          if (!pending.has(node)) return;
          console.error('Could not load AstroPhoto node components', error);
          loading = false;
          if (started !== reconnects) return load();
          return;
        }
        if (!pending.has(node)) return;
        finish();
        const config = bindings.get(type);
        if (!config || (owner && node.graph !== owner)) return;
        try {
          if (config.mode === 'declared') {
            if (config.definition.inputs.some(field=>field.prefix)) mountCollectLabels(host,node);
            mountDeclared(host, node, config, bindings);
          } else if (config.mode === 'files') {
            mountCollectLabels(host, node);
            mountFileNodePreview(host, node, config);
          } else {
            mountNodeWidgets(host, node, config);
          }
        } catch (error) {
          console.error('Could not mount AstroPhoto node components', error);
        }
      };
      pending.set(node, load);
      return load();
    },
  });
}
