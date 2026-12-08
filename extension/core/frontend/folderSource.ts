import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { browseDirectory } from '../../../frontend/src/api/storage';
import { sourcePath } from '../../../frontend/src/host/runFileNode';
import { mountCommonNodePreview, type LGraphNode } from './CommonNodePreview';

export function mountFolderSource(host: ComfyApp, node: LGraphNode) {
  mountCommonNodePreview(host, node, async signal => {
    const path = await sourcePath(host, node, 'FOLDER_PATH', 0, signal);
    const listing = await browseDirectory(path, true, signal);
    return listing.files.map(file => ({ label: file.name, source: file.path }));
  }, true);
}
