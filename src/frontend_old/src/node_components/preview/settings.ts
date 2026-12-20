import { ref } from 'vue';
import { ApiError, getJson, isRecord, requestJson } from '@/api/client';

const route = '/astrophoto/v1/previews/settings';
type CanvasPreview = { width: number; max_height: number };
type PreviewSettings = {
  canvas: CanvasPreview;
  canvas_min: number;
  canvas_max: number;
  revision: number;
  default_factor: DisplayFactor;
};

export const previewFactors = [1, 2, 4, 8, 16] as const;
export type DisplayFactor = typeof previewFactors[number];
export const defaultPreviewFactor = ref<DisplayFactor>(2);
export const canvasPreview = ref<CanvasPreview>({ width: 480, max_height: 320 });
export const canvasPreviewBounds = ref({ min: 64, max: 4096 });
export const previewFactorLabels: Record<number, string> = { 1: 'environment.fullResolution', 2: 'environment.halfResolution', 4: 'environment.quarterResolution', 8: 'environment.eighthResolution', 16: 'environment.sixteenthResolution' };
export function isDisplayFactor(value: unknown): value is DisplayFactor {
  return previewFactors.some(factor => factor === value);
}
let current: PreviewSettings | undefined;

export function canvasPreviewWidth() {
  return current?.canvas.width ?? 480;
}

function isPositiveInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0;
}

function applySettings(value: unknown): PreviewSettings {
  if (!isRecord(value) || typeof value.revision !== 'number' || !Number.isSafeInteger(value.revision) ||
      value.revision < 0 ||
      !isRecord(value.canvas) || !isPositiveInteger(value.canvas.width) || !isPositiveInteger(value.canvas.max_height) ||
      !isPositiveInteger(value.canvas_min) || !isPositiveInteger(value.canvas_max) ||
      value.canvas_min > value.canvas_max || value.canvas.width < value.canvas_min || value.canvas.width > value.canvas_max ||
      value.canvas.max_height < value.canvas_min || value.canvas.max_height > value.canvas_max) throw new ApiError('schema');
  const settings: PreviewSettings = {
    revision: value.revision,
    canvas: { width: value.canvas.width, max_height: value.canvas.max_height },
    canvas_min: value.canvas_min, canvas_max: value.canvas_max,
    default_factor: isDisplayFactor(value.default_factor) ? value.default_factor : 2,
  };
  if (current && current.revision > settings.revision) return current;
  current = settings;
  canvasPreview.value = settings.canvas;
  canvasPreviewBounds.value = { min: settings.canvas_min, max: settings.canvas_max };
  defaultPreviewFactor.value = settings.default_factor;
  document.documentElement.style.setProperty('--astrophoto-canvas-preview-width', settings.canvas.width + 'px');
  document.documentElement.style.setProperty('--astrophoto-canvas-preview-max-height', settings.canvas.max_height + 'px');
  return settings;
}

export async function setCanvasPreview(axis: keyof CanvasPreview, value: number, signal: AbortSignal) {
  const settings = await getPreviewSettings(signal);
  return applySettings(await requestJson(route, 'PUT', {
    expected_revision: settings.revision, canvas: { ...settings.canvas, [axis]: value },
    default_factor: settings.default_factor,
  }, signal));
}

export function invalidatePreviewSettings() {
  current = undefined;
}

export async function getPreviewSettings(signal?: AbortSignal) {
  const settings = await getJson(route, signal);
  signal?.throwIfAborted();
  return applySettings(settings);
}

export async function setDefaultPreviewFactor(factor: DisplayFactor, signal: AbortSignal) {
  const settings = await getPreviewSettings(signal);
  return applySettings(await requestJson(route, 'PUT', {
    expected_revision: settings.revision, canvas: settings.canvas, default_factor: factor,
  }, signal));
}
