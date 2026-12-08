import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { mountCommonNodePreview, type LGraphNode } from './CommonNodePreview';
import { connectedFiles } from './inputFiles';

export function mountExtractFiles(host: ComfyApp, node: LGraphNode) {
  mountCommonNodePreview(host, node, async signal => {
    const value = node.widgets?.find(widget => widget.name === 'selection')?.value;
    let selected: unknown;
    try { selected = JSON.parse(String(value)); }
    catch { return []; }
    if (!Array.isArray(selected) || !selected.length) return [];
    const names = new Set<unknown>(selected);
    const files = await connectedFiles(host, node, 0, signal);
    return files.filter(file => names.has(file.label));
  });
}
