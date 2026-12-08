import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { browseDirectory } from '../../../frontend/src/api/storage';
import { sourcePath } from '../../../frontend/src/host/runFileNode';
import type { LGraphNode, PreviewFile } from './CommonNodePreview';

export async function connectedFiles(host: ComfyApp, node: LGraphNode, index: number, signal: AbortSignal): Promise<PreviewFile[]> {
  const link = node.getInputLink(index);
  const upstream = link && node.getInputNode(index);
  const type = node.inputs[index].type;
  if (!link || !upstream || (type !== 'IMAGE_PATH' && type !== 'FOLDER_PATH')) return [];
  const source = await sourcePath(host, upstream, type, link.origin_slot, signal);
  if (type === 'IMAGE_PATH') return [{ label: source.split(/[\\/]/).pop() || source, source }];
  const listing = await browseDirectory(source, true, signal);
  return listing.files.map(file => ({ label: file.name, source: file.path }));
}
