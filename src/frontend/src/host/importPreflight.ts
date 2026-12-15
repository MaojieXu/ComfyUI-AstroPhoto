import { isRecord, requestJson } from '@/api/client';
import { missingImportField } from '@/features/assets/importForm';
import { fetchEquipment, fetchTrain } from '@/features/equipment/api';
import type { ComfyApp } from './comfy';

type Output = Awaited<ReturnType<ComfyApp['graphToPrompt']>>['output'];

export function importTargets(output: Output, partial?: readonly (string|number)[]) {
  return Object.keys(output).filter(id => (!partial || partial.some(key=>String(key)===id)) &&
    ['AstroPhotoCollectFolder','AstroPhotoCollectResult'].includes(output[id].class_type));
}

async function checkCatalog(raw: unknown, t:(key:string)=>string) {
  const value:unknown = typeof raw==='string' && raw ? JSON.parse(raw) : null;
  if (!isRecord(value) || !isRecord(value.catalog)) throw new Error(t('nodeImport.incomplete'));
  const catalog = value.catalog;
  const field = missingImportField(catalog);
  if (field) throw new Error(t(field));
  const signal = new AbortController().signal;
  if (typeof catalog.equipment_train_id==='string') {
    const train = await fetchTrain(catalog.equipment_train_id,signal);
    if (!train.camera_id) throw new Error(t('assetLibrary.catalogFields.camera_id'));
  } else if (typeof catalog.camera_id==='string') {
    const camera = await fetchEquipment(catalog.camera_id,signal);
    if (camera.equipment_type!=='camera') throw new Error(t('assetLibrary.catalogFields.camera_id'));
  }
  if (Array.isArray(catalog.master_ids) && catalog.master_ids.length) {
    const {frame_type,equipment_train_id,filter_state,filter_id,camera_id,master_ids} = catalog;
    const pending = new Set(master_ids);
    const cursors = new Set<string>();
    let after = '';
    do {
      const query = new URLSearchParams({limit:'100',...(after ? {after} : {})});
      const result = await requestJson('/astrophoto/v1/catalog/calibration-candidates?'+query,'POST',
        {frame_type,equipment_train_id,filter_state,filter_id,camera_id,selected_master_ids:master_ids},signal);
      if (!isRecord(result) || !Array.isArray(result.items)) throw new Error('Invalid calibration candidates');
      for (const item of result.items) {
        if (!isRecord(item) || typeof item.id!=='string') throw new Error('Invalid calibration candidate ID');
        pending.delete(item.id);
      }
      after = typeof result.next==='string' ? result.next : '';
      if (after && cursors.has(after)) throw new Error('Repeated calibration cursor');
      cursors.add(after);
    } while (pending.size && after);
    if (pending.size) throw new Error('Unavailable master_ids '+[...pending].join(', '));
  }
}

export async function checkImports(output:Output, ids:string[], t:(key:string)=>string) {
  for (const id of ids) {
    try { await checkCatalog(output[id].inputs.catalog,t); }
    catch (cause) {
      throw new Error(output[id].class_type+' #'+id+' · '+t('nodeImport.edit')+' · '+
        (cause instanceof Error ? cause.message : String(cause)));
    }
  }
}
