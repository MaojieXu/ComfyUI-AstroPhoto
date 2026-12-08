import { getJson, isRecord } from '../../../frontend/src/api/client';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { mountNodeWidgets, type NodeWidget } from './mountNodeWidgets';

export function registerNodeComponents(host: ComfyApp) {
  let widgets: Promise<Map<string, NodeWidget>> | undefined;
  const load = () => widgets ??= getJson('/astrophoto/v1/node-components/widgets').then(response => {
    if (!isRecord(response) || !Array.isArray(response.nodes)) throw new Error('Invalid node components');
    const entries = response.nodes.filter((value: unknown): value is NodeWidget => isRecord(value) &&
      typeof value.node_type === 'string' && typeof value.port === 'string' &&
      (value.mode === 'input' || value.mode === 'output') &&
      (value.rectangle === null || typeof value.rectangle === 'string') &&
      (value.point === null || typeof value.point === 'string'));
    return new Map(entries.map(entry => [entry.node_type, entry]));
  });
  host.registerExtension({
    name: 'AstroPhoto.NodeComponents',
    async nodeCreated(node) {
      if (!node.comfyClass) return;
      let config: NodeWidget | undefined;
      try { config = (await load()).get(node.comfyClass); }
      catch (error) { console.error('Could not load AstroPhoto node components', error); widgets = undefined; return; }
      if (config) mountNodeWidgets(host, node, config);
    },
  });
}
