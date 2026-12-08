import { ApiError, isRecord, requestJson } from '@/api/client';
import type { CacheNode } from '@/host/workflowCache';

export function canPreviewFile(path: string) {
  return /\.(fits?|fts)$/i.test(path);
}

export const stretchModes = ['none', 'normal', 'strong'] as const;
export type StretchMode = (typeof stretchModes)[number];

export async function requestFitsPreview(source: string, signal: AbortSignal, options: {
  display_factor?: number;
  display_linked?: boolean;
  display_stretch_mode?: StretchMode;
  cache_node?: CacheNode & { node_type: string };
} = {}) {
  const reply = await requestJson('/astrophoto/v1/node-components/fits-preview', 'POST', {
    image_path: source, ...options,
  }, signal, null);
  if (!isRecord(reply) || typeof reply.png !== 'string' || typeof reply.width !== 'number' ||
      typeof reply.height !== 'number' || typeof reply.channels !== 'number') throw new ApiError('schema');
  signal.throwIfAborted();
  return { png: reply.png, width: reply.width, height: reply.height, channels: reply.channels };
}

export async function renderFitsPreview(source: string, factor: number, linked: boolean, mode: StretchMode, signal: AbortSignal,
  cacheNode?: CacheNode & { node_type: string }) {
  const reply = await requestFitsPreview(source, signal, {
    display_factor: factor, display_linked: linked, display_stretch_mode: mode,
    ...(cacheNode ? { cache_node: cacheNode } : {}),
  });
  const bytes = Uint8Array.from(atob(reply.png), character => character.charCodeAt(0));
  const blob = new Blob([bytes], { type: 'image/png' });
  const image = await createImageBitmap(blob);
  const width = image.width;
  const height = image.height;
  image.close();
  signal.throwIfAborted();
  return { after: URL.createObjectURL(blob), width, height, channels: reply.channels };
}
