import type { PreviewFactor } from '../../../frontend/src/node_components/preview/previewFactor';
import type { DisplayFactor } from '../../../frontend/src/node_components/preview/sessionSettings';
import { app } from '../../../frontend/src/host/comfy';
import { ApiError, getJson, httpError, isRecord, requestJson } from '../../../frontend/src/api/client';

export const SIRIL = '/astrophoto/v1/software/siril';
const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
const PREVIEW = '/astrophoto/v1/previews';
export type Parameters = Record<string, number | boolean>;
export type CommandParameter = {
  name: string; label: string; default: number | boolean; help: string;
  min: number | null; max: number | null; rgb_only: boolean;
};
export type SirilCommand = {
  id: string; usage: string; scriptable: boolean; requires: string[]; build_feature: string | null;
  category?: string; category_zh?: string; title_zh?: string; description_zh?: string;
  search_aliases?: string[];
  node_id: string | null; title: string; description: string; preview: boolean; parameters: CommandParameter[];
};
let commandsRequest: Promise<SirilCommand[]> | undefined;
export function getCommands(): Promise<SirilCommand[]> {
  commandsRequest ??= getJson(SIRIL + '/commands').then(value => {
    if (!isRecord(value) || value.version !== '1.4.5' || !Array.isArray(value.commands) ||
        value.commands.some(row => !isRecord(row) || typeof row.id !== 'string' ||
          typeof row.title !== 'string' || typeof row.usage !== 'string' || typeof row.description !== 'string' ||
          typeof row.preview !== 'boolean' || typeof row.scriptable !== 'boolean' ||
          ['category', 'category_zh', 'title_zh', 'description_zh'].some(key => row[key] !== undefined && typeof row[key] !== 'string') ||
          (row.search_aliases !== undefined && (!Array.isArray(row.search_aliases) || row.search_aliases.some(alias => typeof alias !== 'string'))) ||
          !(row.node_id === null || typeof row.node_id === 'string') ||
          !(row.build_feature === null || typeof row.build_feature === 'string') ||
          !Array.isArray(row.requires) || row.requires.some(item => typeof item !== 'string') ||
          !Array.isArray(row.parameters) || row.parameters.some(parameter => !isRecord(parameter) ||
            typeof parameter.name !== 'string' || typeof parameter.label !== 'string' ||
            typeof parameter.help !== 'string' || typeof parameter.rgb_only !== 'boolean' ||
            !['number', 'boolean'].includes(typeof parameter.default) ||
            !(parameter.min === null || typeof parameter.min === 'number') ||
            !(parameter.max === null || typeof parameter.max === 'number')))) throw new ApiError('schema');
    return value.commands as SirilCommand[];
  }).catch((error: unknown) => {
    commandsRequest = undefined;
    throw error;
  });
  return commandsRequest;
}
export type SoftwareStatus = { os: string; state: string; target_version: string; enabled: boolean; path?: string; version?: string; verified_at?: string };
export type Candidate = { path: string; origin: string; state: string; version?: string; detected?: string };
export type Preview = { state: string; before?: string; after?: string; version?: string; error?: string; aligned?: boolean;
  width?: number; height?: number; channels?: number; inputFactor?: number; formal?: boolean; jobId?: string; imagePath?: string };
export const validatePreview = (id: string, signal: AbortSignal) => getJson(PREVIEW + '/jobs/' + id + '/validate', signal);
export async function cancelPreview(id: string, signal: AbortSignal): Promise<{ state: string; cancel_requested: boolean }> {
  if (!uuid.test(id)) throw new ApiError('schema');
  const value = await requestJson(PREVIEW + '/jobs/' + id + '/cancel', 'POST', undefined, signal);
  if (!isRecord(value) || typeof value.state !== 'string' || typeof value.cancel_requested !== 'boolean') throw new ApiError('schema');
  return { state: value.state, cancel_requested: value.cancel_requested };
}
export async function collectFormalOutput(id: string, signal: AbortSignal) {
  if (!uuid.test(id)) throw new ApiError('schema');
  return requestJson('/astrophoto/v1/library/assets', 'POST', { output_id: id }, signal);
}

function softwareStatus(value: unknown): SoftwareStatus {
  if (!isRecord(value) || typeof value.os !== 'string' || typeof value.state !== 'string' || typeof value.enabled !== 'boolean' || value.target_version !== '1.4.5' ||
      value.state === 'ready' && (typeof value.path !== 'string' || value.version !== '1.4.5' || typeof value.verified_at !== 'string')) {
    throw new ApiError('schema');
  }
  return value as SoftwareStatus;
}
export const getSiril = async (signal: AbortSignal) => softwareStatus(await getJson(SIRIL, signal));
export const saveSiril = async (path: string, signal: AbortSignal) =>
  softwareStatus(await requestJson(SIRIL, 'PUT', { path }, signal, 30000));
export const clearSiril = async (signal: AbortSignal) => softwareStatus(await requestJson(SIRIL, 'DELETE', undefined, signal));
export const setSirilEnabled = async (enabled: boolean, signal: AbortSignal) =>
  softwareStatus(await requestJson(SIRIL + '/enabled', 'PUT', { enabled }, signal));
export async function discoverSiril(signal: AbortSignal): Promise<Candidate[]> {
  const value = await requestJson(SIRIL + '/discover', 'POST', undefined, signal, 195000);
  if (!isRecord(value) || !Array.isArray(value.candidates) || value.candidates.some(row =>
    !isRecord(row) || typeof row.path !== 'string' || typeof row.origin !== 'string' || typeof row.state !== 'string')) throw new ApiError('schema');
  return value.candidates as Candidate[];
}

async function image(root: string, side: string, signal: AbortSignal) {
  let response: Response;
  try {
    response = await app.api.fetchApi(root + '/' + side, { signal, headers: { 'X-AstroPhoto-Local': '1' } });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ApiError('network');
  }
  if (!response.ok) throw await httpError(response);
  if (response.headers.get('content-type')?.split(';')[0] !== 'image/png') throw new ApiError('schema');
  let blob: Blob;
  try { blob = await response.blob(); }
  catch (error) {
    if (signal.aborted) throw error;
    throw new ApiError('network');
  }
  return URL.createObjectURL(blob);
}

type DisplayOptions = { display_factor?: DisplayFactor; display_linked: boolean; display_auto_stretch?: boolean };

export function renderSingleImagePreview(operation: string, path: string, owner: string, parameters: Record<string, number | boolean | string>, signal: AbortSignal, inputFactor: PreviewFactor, referencePath?: string, display?: DisplayOptions, onJob?: (jobId: string) => void) {
  return renderPreview('/astrophoto/v1/siril/single-image-preview/' + encodeURIComponent(operation),
    { owner, image_path: path, parameters, input_factor: inputFactor, ...(referencePath ? { reference_path: referencePath } : {}), ...display }, signal, true, undefined, undefined, onJob);
}

type ReuseReadyPreview = (jobId: string) => Preview | undefined;

export function renderCandidate(command: string, asset: string, owner: string, parameters: Parameters, signal: AbortSignal,
  inputFactor: PreviewFactor, formal?: string, displayOnly = false, reuseReady?: ReuseReadyPreview, onDisplay?: (preview: Preview) => void, display?: DisplayOptions, onJob?: (jobId: string) => void) {
  return renderPreview(displayOnly ? '/astrophoto/v1/siril/result-preview' : PREVIEW + '/siril/' + encodeURIComponent(command),
    displayOnly ? { image_path: asset, owner, input_factor: inputFactor, ...display } : { ...(uuid.test(asset) ? { asset_id: asset } : { image_path: asset }), owner, parameters, input_factor: inputFactor, ...(formal ? { formal_id: formal } : {}), ...display },
    signal, command !== 'autostretch' || displayOnly, reuseReady, onDisplay, onJob);
}

async function renderPreview(endpoint: string, body: Record<string, unknown>, signal: AbortSignal,
  cancellable: boolean, reuseReady?: ReuseReadyPreview, onDisplay?: (preview: Preview) => void,
  onJob?: (jobId: string) => void): Promise<Preview> {
  const init = await requestJson(endpoint, 'POST', body);
  if (!isRecord(init) || typeof init.job_id !== 'string' || !uuid.test(init.job_id)) throw new ApiError('schema');
  onJob?.(init.job_id);
  if (init.state === 'ready' && reuseReady) {
    signal.throwIfAborted();
    const reused = reuseReady(init.job_id);
    if (reused) return reused;
  }
  const root = PREVIEW + '/jobs/' + init.job_id;
  let cancellationRequested = false;
  const cancel = () => {
    if (!cancellable) return; // The queue can be waiting on this shared result.
    if (cancellationRequested) return;
    cancellationRequested = true;
    void requestJson(root + '/cancel', 'POST').catch(error => {
      console.warn('AstroPhoto preview cancellation was not confirmed', error);
    });
  };
  let before: string | undefined;
  let after: string | undefined;
  let displayed: Preview | undefined;
  if (signal.aborted) {
    cancel();
    throw new DOMException('Aborted', 'AbortError');
  }
  signal.addEventListener('abort', cancel, { once: true });
  try {
    while (!signal.aborted) {
      const value = await getJson(root + (onDisplay && !displayed ? '?wait=1&display=1' : '?wait=1'), signal);
      if (!isRecord(value)) throw new ApiError('schema');
      const early = !!onDisplay && !displayed && value.state === 'running' && value.display_ready === true;
      if (!early && (value.state === 'queued' || value.state === 'running')) continue;
      if (!early && !['ready', 'failed', 'cancelled'].includes(String(value.state))) throw new ApiError('schema');
      if (displayed && (value.state !== 'ready' || value.replace_display === true)) {
        after = undefined;
      }
      const [beforeImage, afterImage] = await Promise.allSettled([
        !before && value.before === true ? image(root, 'before', signal) : before,
        !after && value.after === true && (early || !displayed || value.state === 'ready') ? image(root, 'after', signal) : after,
      ]);
      if (beforeImage.status === 'fulfilled') before = beforeImage.value;
      if (afterImage.status === 'fulfilled') after = afterImage.value;
      if (beforeImage.status === 'rejected') throw beforeImage.reason;
      if (afterImage.status === 'rejected') throw afterImage.reason;
      if (signal.aborted) break;
      const preview = {
        state: early ? 'ready' : String(value.state), before, after, aligned: value.aligned === true,
        formal: value.formal === true, jobId: early ? undefined : init.job_id,
        width: typeof value.width === 'number' ? value.width : undefined,
        imagePath: typeof value.image_path === 'string' ? value.image_path : undefined,
        height: typeof value.height === 'number' ? value.height : undefined,
        inputFactor: typeof value.display_factor === 'number' && [1, 2, 4, 8, 16].includes(value.display_factor)
          ? value.display_factor : typeof value.input_factor === 'number' && [1, 2, 4, 8, 16].includes(value.input_factor) ? value.input_factor : undefined,
        channels: typeof value.channels === 'number' ? value.channels : undefined,
        version: typeof value.version === 'string' ? value.version : undefined,
        error: typeof value.error === 'string' ? value.error : undefined,
      };
      if (early) {
        // The display consumer now owns these URLs and may keep showing them during a new request.
        displayed = preview;
        onDisplay(preview);
      } else {
        return preview;
      }
    }
    throw new DOMException('Aborted', 'AbortError');
  } catch (error) {
    if (before && before !== displayed?.before) URL.revokeObjectURL(before);
    if (after && after !== displayed?.after) URL.revokeObjectURL(after);
    cancel();
    throw error;
  } finally {
    signal.removeEventListener('abort', cancel);
  }
}

