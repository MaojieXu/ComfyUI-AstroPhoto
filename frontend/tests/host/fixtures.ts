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
  storage: storageStatus(),
  data_home: dataRoot.path,
  storage_instance_id: storageInstanceId,
} satisfies AstroStatus & { data_home: string; storage_instance_id: string };
export const definitions = {
  'vue-basic': { name: 'vue-basic', display_name: 'Vue Basic', category: 'examples', python_module: 'custom_nodes.ComfyUI_AstroPhoto',
    input: { required: { custom_vue_component_basic: ['CUSTOM_VUE_COMPONENT_BASIC', {}] } }, output: ['IMAGE'], output_name: ['image'], search_aliases: ['画板'] },
  Fake: { name: 'Fake', python_module: 'custom_nodes.other', category: 'AstroPhoto', input: {}, output: [] }
};
