import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from './comfy';
import { getJson, isRecord } from '../api/client';

export const isManagedSource = (value: string) => /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(value);

export function nodeResultKey(host: ComfyApp, node: LGraphNode): string {
  return host.extensionManager.workflow.nodeToNodeLocatorId(node);
}

export function sourceWidget(node: LGraphNode) {
  return node.widgets?.find(widget => widget.type === 'astrophoto-source');
}

export async function sourcePath(host: ComfyApp, source: LGraphNode, type: string, slot: number, signal?: AbortSignal): Promise<string> {
  const widget = sourceWidget(source);
  if (widget) {
    const value = widget.value;
    if (typeof value !== 'string' || !value) throw new Error('SOURCE_UNAVAILABLE');
    if (!isManagedSource(value)) return value;
    const path = type === 'FOLDER_PATH'
      ? '/astrophoto/v1/storage/collection-folder/' : '/astrophoto/v1/assets/';
    const response = await getJson(path + encodeURIComponent(value) + (type === 'IMAGE_PATH' ? '/path' : ''), signal);
    if (isRecord(response) && typeof response.path === 'string' && response.path) return response.path;
    throw new Error('SOURCE_UNAVAILABLE');
  }
  const result = host.nodeOutputs?.[nodeResultKey(host, source)];
  const paths = result?.astrophoto_paths;
  const path = Array.isArray(paths) ? paths[slot] : undefined;
  if (typeof path === 'string' && path) return path;
  throw new Error('SOURCE_UNAVAILABLE');
}
