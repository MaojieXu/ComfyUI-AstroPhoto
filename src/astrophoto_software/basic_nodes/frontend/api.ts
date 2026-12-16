import { ApiError, getJson, isRecord, requestJson } from '@/api/client';
import { ref, shallowRef } from 'vue';

export const id = 'basic_nodes';
const endpoint = '/astrophoto/v1/software/' + id;
export const status = shallowRef<{ enabled: boolean; nodes: Set<string> }>();
export const saving = ref(false);
export const failure = shallowRef<unknown>();
let generation = 0;

function parse(value: unknown) {
  if (!isRecord(value) || value.id !== id || typeof value.enabled !== 'boolean'
      || !Array.isArray(value.node_ids) || !value.node_ids.every(node => typeof node === 'string')) {
    throw new ApiError('schema');
  }
  return { enabled: value.enabled, nodes: new Set<string>(value.node_ids) };
}

export function invalidate() {
  generation++;
  status.value = undefined;
  failure.value = undefined;
}

export async function refresh() {
  if (saving.value) return;
  const ticket = ++generation;
  try {
    const next = parse(await getJson(endpoint, undefined, 'no-store'));
    if (ticket === generation) {
      status.value = next;
      failure.value = undefined;
    }
  } catch (error) {
    if (ticket === generation) failure.value = error;
  }
}

export async function toggle(enabled: boolean) {
  if (saving.value || !status.value) return;
  const ticket = ++generation;
  saving.value = true;
  failure.value = undefined;
  try {
    const next = parse(await requestJson(endpoint + '/enabled', 'PUT', { enabled }));
    if (ticket === generation) status.value = next;
  } catch (error) {
    if (ticket === generation) failure.value = error;
  } finally {
    saving.value = false;
    if (ticket !== generation) await refresh();
  }
}
