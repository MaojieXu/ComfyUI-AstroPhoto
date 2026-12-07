import type { AstroStatus } from '../../src/api/status';

const dataRoot = { path: 'C:/fixture', source: 'default' };
const storageInstanceId = '11111111-1111-4111-8111-111111111111';

export function storageStatus(phase: AstroStatus['storage']['status'] = 'ready') {
  const ready = phase === 'ready';
  return {
    status: phase,
    lifecycle_status: phase,
    data_root: dataRoot,
    storage_instance_id: ready ? storageInstanceId : null,
    capabilities: { write: ready, import: ready },
    reason: phase === 'failed' ? 'RECOVERY_REQUIRED' : null,
    error: phase === 'failed' ? { code: 'RECOVERY_REQUIRED', message: 'Restore the library database.', details: null } : null,
  };
}

export const status = {
  extension: { id: 'ComfyUI_AstroPhoto', version: '0.0.1' }, api_version: 'v1', status: 'ok',
  runtime: { node_registered: true, routes_registered: true },
  capabilities: { assets: { available: false, reason: 'not_implemented' }, status_api: { available: true, reason: null } },
  compatibility: { state: 'supported' as const, components: [
    { component: 'backend', label: 'ComfyUI', detected: '0.46.0', supported: true, state: 'supported' as const, range: '=0.46.0' },
    { component: 'frontend', label: 'Frontend', detected: '1.59.6', supported: true, state: 'supported' as const, range: '=1.59.6' },
    { component: 'siril', label: 'Siril', detected: null, supported: false, state: 'unavailable' as const, range: '=1.4.5' },
  ] },
  storage: storageStatus(),
  data_home: dataRoot.path,
  storage_instance_id: storageInstanceId,
} satisfies AstroStatus & { data_home: string; storage_instance_id: string };
export const definitions = {
  AstroPhotoFixture: { name: 'AstroPhotoFixture', display_name: 'Fixture', category: 'AstroPhoto', python_module: 'custom_nodes.ComfyUI_AstroPhoto', input: { required: { source: ['STRING', {}] } }, output: ['IMAGE_PATH'], output_name: ['path'], search_aliases: [] },
  Fake: { name: 'Fake', python_module: 'custom_nodes.other', category: 'AstroPhoto', input: {}, output: [] }
};
