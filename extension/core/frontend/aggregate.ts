import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { mountCommonNodePreview, type LGraphNode, type PreviewFile } from './CommonNodePreview';
import { connectedFiles } from './inputFiles';

export function mountAggregate(host: ComfyApp, node: LGraphNode) {
  mountCommonNodePreview(host, node, async signal => {
    const files: PreviewFile[] = [];
    for (let index = 0; index < (node.inputs?.length ?? 0); index++) {
      try {
        files.push(...await connectedFiles(host, node, index, signal));
      } catch {
        signal.throwIfAborted();
        // An unavailable input can coexist with readable inputs.
      }
    }
    return files;
  });
}
