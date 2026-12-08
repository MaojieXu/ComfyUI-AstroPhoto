import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { registerFileWidgets } from './fileWidgets';
import { mountFileSource } from './fileSource';
import { mountFolderSource } from './folderSource';
import { mountAggregate } from './aggregate';
import { mountExtractFiles } from './extractFiles';
import { mountCollectResult } from './collectResult';
import type { LGraphNode } from './CommonNodePreview';

const mountByNode: Partial<Record<string, (host: ComfyApp, node: LGraphNode) => void>> = {
  AstroPhotoFileSource: mountFileSource,
  AstroPhotoFolderSource: mountFolderSource,
  AstroPhotoAggregate: mountAggregate,
  AstroPhotoExtractFiles: mountExtractFiles,
  AstroPhotoCollectResult: mountCollectResult,
};

export function registerCoreNodes(host: ComfyApp) {
  registerFileWidgets(host);
  host.registerExtension({
    name: 'AstroPhoto.CoreNodes',
    nodeCreated(node) {
      mountByNode[node.comfyClass ?? '']?.(host, node);
    },
  });
}
