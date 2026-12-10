import type { Composer } from 'vue-i18n';

export type CalibrationMaster = {
  id: string;
  name: string;
  master_type: string;
  exposure_seconds?: number | null;
  iso?: number | null;
  gain?: number | null;
  offset?: number | null;
  temperature_c?: number | null;
  binning?: string | null;
  readout_mode?: string | null;
  filter_state?: string;
  filter_snapshot?: { name?: string } | null;
};

export function calibrationOption(master: CalibrationMaster, t: Composer['t']) {
  const fields = ['exposure_seconds', ...(master.iso != null ? ['iso'] as const : ['gain', 'offset'] as const),
    'temperature_c', 'binning', 'readout_mode'] as const;
  const empty = t('assetLibrary.captureNotEntered');
  const description = fields.map(field =>
    `${t('assetLibrary.catalogFields.' + field)}: ${master[field] ?? empty}`);
  if (master.master_type === 'flat') {
    const filter = master.filter_state === 'none' ? t('assetLibrary.noFilter') : master.filter_snapshot?.name ?? empty;
    description.push(`${t('assetLibrary.fields.filter')}: ${filter}`);
  }
  return { value: master.id, label: master.name, description: description.join(' · ') };
}
