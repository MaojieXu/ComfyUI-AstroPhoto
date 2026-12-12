import type { ComfyApp } from '@/host/comfy';
import { browseDirectory } from '@/api/storage';
import { sourcePath } from '@/host/runFileNode';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';

export type PreviewFile = { label: string; source: string; registeredAsset?: boolean };

export async function outputFiles(host: ComfyApp, node: LGraphNode, type: string, slot: number, signal: AbortSignal): Promise<PreviewFile[]> {
  if (type !== 'IMAGE_PATH' && type !== 'FOLDER_PATH') return [];
  const source = await sourcePath(host, node, type, slot, signal);
  if (type === 'IMAGE_PATH') return [{ label: source.split(/[\\/]/).pop() || source, source }];
  const listing = await browseDirectory(source, true, signal);
  return listing.files.map(file => ({ label: file.name, source: file.path }));
}

export async function connectedFiles(host: ComfyApp, node: LGraphNode, index: number, signal: AbortSignal): Promise<PreviewFile[]> {
  const link = node.getInputLink(index);
  const upstream = link && node.getInputNode(index);
  // A multi-type input reports every accepted type; the link's own output decides the source.
  const type = link ? upstream?.outputs?.[link.origin_slot]?.type ?? node.inputs[index].type : node.inputs[index].type;
  return link && upstream ? outputFiles(host, upstream, String(type), link.origin_slot, signal) : [];
}
