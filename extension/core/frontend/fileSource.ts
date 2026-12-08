import { sourcePath } from '../../../frontend/src/host/runFileNode';
import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { mountCommonNodePreview, type LGraphNode } from './CommonNodePreview';

export function mountFileSource(host: ComfyApp, node: LGraphNode) {
  mountCommonNodePreview(host, node, async signal => {
    const source = await sourcePath(host, node, 'IMAGE_PATH', 0, signal);
    return [{ label: source.split(/[\\/]/).pop() || source, source }];
  }, true);
}
