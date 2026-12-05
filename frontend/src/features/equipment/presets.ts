import { ApiError, getJson, isRecord, requestJson } from '../../api/client';

export const captureKeys = ['exposure_seconds', 'iso', 'gain', 'offset', 'binning', 'readout_mode', 'temperature_c'] as const;
export type CaptureKey = typeof captureKeys[number];
export type CaptureValues = Partial<Record<CaptureKey, string | number | null>>;
export type CameraPreset = CaptureValues & { id: string; camera_id: string };
const path = (camera: string) => `/astrophoto/v1/equipment/${encodeURIComponent(camera)}/presets`;

export async function listCameraPresets(camera: string, signal?: AbortSignal): Promise<CameraPreset[]> {
  const result = await getJson(path(camera), signal);
  if (!isRecord(result) || !Array.isArray(result.items) || !result.items.every(item =>
    isRecord(item) && typeof item.id === 'string' && item.camera_id === camera)) throw new ApiError('schema');
  return result.items as CameraPreset[];
}

export async function createCameraPreset(camera: string, capture: CaptureValues) {
  const result = await requestJson(path(camera), 'POST', capture);
  if (!isRecord(result) || !isRecord(result.preset) || typeof result.preset.id !== 'string' ||
    result.preset.camera_id !== camera || typeof result.created !== 'boolean') throw new ApiError('schema');
  return result as { preset: CameraPreset; created: boolean };
}

export function deleteCameraPreset(camera: string, preset: string, token: string) {
  return requestJson(`${path(camera)}/${encodeURIComponent(preset)}`, 'DELETE', { token });
}

export function applyCapturePreset(target: Record<string, string | number>, preset: CameraPreset) {
  for (const key of captureKeys) if (preset[key] !== null && preset[key] !== undefined) target[key] = preset[key]!;
}
