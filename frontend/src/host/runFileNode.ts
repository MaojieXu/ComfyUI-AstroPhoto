import type { LGraphNode, NodeExecutionId } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from './comfy';
import { getJson, isRecord } from '../api/client';

const isId = (value: string) => /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(value);

export function nodeResultKey(host: ComfyApp, node: LGraphNode): string {
  return host.extensionManager.workflow.nodeToNodeLocatorId(node);
}

export async function sourcePath(host: ComfyApp, source: LGraphNode, type: string, slot: number): Promise<string> {
  if (source.comfyClass === 'AstroPhotoFileSource' || source.comfyClass === 'AstroPhotoFolderSource') {
    const value = source.widgets?.find(widget => widget.name === 'source')?.value;
    if (typeof value !== 'string' || !value) throw new Error('SOURCE_UNAVAILABLE');
    if (!isId(value)) return value;
    const path = source.comfyClass === 'AstroPhotoFolderSource'
      ? '/astrophoto/v1/storage/collection-folder/' : '/astrophoto/v1/assets/';
    const response = await getJson(path + encodeURIComponent(value) + (type === 'IMAGE_PATH' ? '/path' : ''));
    if (isRecord(response) && typeof response.path === 'string' && response.path) return response.path;
    throw new Error('SOURCE_UNAVAILABLE');
  }
  const result = host.nodeOutputs?.[nodeResultKey(host, source)];
  const paths = result?.astrophoto_paths;
  const path = Array.isArray(paths) ? paths[slot] : undefined;
  if (typeof path === 'string' && path) return path;
  throw new Error('SOURCE_UNAVAILABLE');
}

/** Submit only this node with the already available values of its connected inputs. */
export async function runFileNode(host: ComfyApp, node: LGraphNode) {
  const connected = (node.inputs ?? []).flatMap((input, index) => {
    const link = node.getInputLink(index);
    const source = link && node.getInputNode(index);
    return source && link && (input.type === 'IMAGE_PATH' || input.type === 'FOLDER_PATH')
      ? [{ input, source, slot: link.origin_slot }] : [];
  });
  if (!connected.length) throw new Error('SOURCE_UNAVAILABLE');
  const resolved = await Promise.all(connected.map(async ({ input, source, slot }) => ({
    name: input.name, value: await sourcePath(host, source, String(input.type), slot),
  })));
  const prompt = await host.graphToPrompt();
  const nodeId = String(node.id);
  const target = prompt.output[nodeId];
  if (!target || !isRecord(target.inputs)) throw new Error('NODE_UNAVAILABLE');
  for (const { name, value } of resolved) {
    const key = Object.keys(target.inputs).find(input => input === name || input.endsWith('.' + name));
    if (!key) throw new Error('NODE_UNAVAILABLE');
    target.inputs[key] = value;
  }
  await host.api.queuePrompt(0, { workflow: prompt.workflow, output: { [nodeId]: target } },
    { partialExecutionTargets: [nodeId as NodeExecutionId] });
}
