import { ApiError, requestBinary } from '@/api/client';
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
  const { blob, headers } = await requestBinary('/astrophoto/v1/node-components/fits-preview', 'POST', {
    image_path: source, ...options,
  }, signal, null);
  const declared = (name: string) => {
    const value = headers.get(name);
    return value === null ? Number.NaN : Number(value);
  };
  const channels = declared('X-Preview-Channels');
  const width = declared('X-Preview-Width');
  const height = declared('X-Preview-Height');
  const bitpix = declared('X-Preview-Bitpix');
  if (!blob.size || blob.type !== 'image/png' || ![channels, width, height].every(Number.isFinite)) {
    throw new ApiError('schema');
  }
  signal.throwIfAborted();
  return { blob, width, height, channels, bitpix: Number.isFinite(bitpix) ? bitpix : undefined };
}

export async function renderFitsPreview(source: string, factor: number, linked: boolean, mode: StretchMode, signal: AbortSignal,
  cacheNode?: CacheNode & { node_type: string }) {
  const reply = await requestFitsPreview(source, signal, {
    display_factor: factor, display_linked: linked, display_stretch_mode: mode,
    ...(cacheNode ? { cache_node: cacheNode } : {}),
  });
  const image = await createImageBitmap(reply.blob);
  const width = image.width;
  const height = image.height;
  image.close();
  signal.throwIfAborted();
  return { after: URL.createObjectURL(reply.blob), width, height, channels: reply.channels, bitpix: reply.bitpix,
    sourceWidth: reply.width, sourceHeight: reply.height };
}
