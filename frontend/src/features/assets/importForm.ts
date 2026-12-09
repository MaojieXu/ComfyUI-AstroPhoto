/** Shared state of the asset-library import form used by the import page and the collect node. */

export const importKinds = ['subframe_collection', 'video', 'master_frame', 'image_result'] as const;
export type ImportKind = typeof importKinds[number];

export const numericKeys = ['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c'];
export const captureKeys = [...numericKeys, 'binning', 'readout_mode'];
export const frameTypes = ['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown'];

export type ImportForm = {
    kind: ImportKind;
    name: string;
    notes: string;
    projectId: string;
    frameType: string;
    masterType: string;
    calibrationState: string;
    sourceCollection: string;
    cameraId: string;
    biasCalibrationState: string;
    trainId: string;
    filter: string;
    masterIds: string[];
    parameters: Record<string, string | number>;
    binningConfirmed: boolean;
};

export function emptyForm(kind: ImportKind = 'image_result'): ImportForm {
    return {
        kind, name: '', notes: '', projectId: '', frameType: 'unknown', masterType: 'unknown',
        calibrationState: 'unknown', sourceCollection: '', cameraId: '', biasCalibrationState: 'unknown',
        trainId: '', filter: 'unknown', masterIds: [], parameters: { binning: '1' }, binningConfirmed: false,
    };
}

/** Build the catalog payload the library accepts for the current form. */
export function catalogFromForm(form: ImportForm): Record<string, unknown> {
    const grouped = form.kind === 'subframe_collection';
    const capture = grouped || form.kind === 'master_frame' || form.kind === 'image_result';
    const catalog: Record<string, unknown> = {
        kind: form.kind === 'master_frame' ? 'image_result' : form.kind,
        name: form.name.trim(), notes: form.notes.trim() || null,
    };
    if (form.kind === 'master_frame' || form.kind === 'image_result') catalog.asset_type = form.kind;
    if (form.kind === 'master_frame') catalog.master_type = form.masterType;
    if (!form.sourceCollection || form.trainId || form.filter !== 'unknown') Object.assign(catalog, {
        equipment_train_id: form.trainId || null,
        filter_state: ['unknown', 'none'].includes(form.filter) ? form.filter : 'selected',
        filter_id: ['unknown', 'none'].includes(form.filter) ? null : form.filter,
    });
    if (capture) for (const key of captureKeys) {
        if (key === 'binning' && !form.binningConfirmed && form.parameters.binning === '1') continue;
        const value = form.parameters[key];
        catalog[key] = value == null || String(value).trim() === '' ? null
            : numericKeys.includes(key) ? Number(value) : String(value).trim();
    }
    if (grouped) Object.assign(catalog, {
        frame_type: form.frameType, calibration_state: form.calibrationState, master_ids: form.masterIds,
    });
    if (form.kind === 'master_frame') {
        if (form.sourceCollection) catalog.source_collection_id = form.sourceCollection;
        if (!form.trainId && form.cameraId) catalog.camera_id = form.cameraId;
        if (['dark', 'flat', 'dark_flat', 'bias'].includes(form.masterType)) catalog.bias_calibration_state = form.biasCalibrationState;
    }
    if (form.kind === 'image_result' && !form.trainId && form.cameraId) catalog.camera_id = form.cameraId;
    return catalog;
}
