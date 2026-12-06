import { computed, defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { deleteEquipment, equipmentDeletionImpact, fetchEquipment, setEquipmentArchived, type Device } from '../api';
import { useResource } from '../../../shared/useResource';
import { DetailAccordion } from '../../../shared/DetailAccordion';
import { DetailActions } from '../components/DetailActions';
import { confirmAction } from '../../../host/dialog';
import { useMutation } from '../../../shared/useMutation';
import { EquipmentError, renderEquipmentError } from '../components/equipmentFields';
import { ResourceContent } from '../../../shared/ResourceContent';
import { deviceSpecificationFields } from '../components/deviceSpecifications';
import CameraPresets from '../CameraPresets.vue';

export const EquipmentDetails = defineComponent((props: {
  id: string; edit: (device: Device) => void; openTrain: (id: string) => void;
  changed: (message: string) => void; deleted: () => void;
}) => {
  const { t } = useI18n();
  const load = computed(() => {
    const id = props.id;
    return (signal: AbortSignal) => fetchEquipment(id, signal);
  });
  const { resource, refresh } = useResource(load);
  const action = useMutation();
  return () => {
    const { edit, openTrain, changed, deleted } = props;
    return <ResourceContent resource={resource.value} loadingLabel={t('states.loading')} retry={refresh} renderError={renderEquipmentError} renderContent={device => {
      const usage = device.usage_summary;
      const basics = (['product_name', 'notes'] as const).filter(key => Boolean(device[key]?.trim()));
      return <>
        <div class="ap-detail-card"><h2>{device.name}</h2>
          <small>{t('equipment.values.' + device.equipment_type)} · {t(device.archived_at_utc ? 'equipment.values.archived' : 'equipment.inUse')}</small>
        </div>
        <DetailAccordion title={t('equipment.basics')} initiallyOpen v-slots={{ default: () => basics.length
          ? <dl class="ap-equipment-definitions">{basics.map(key =>
            <div key={key}><dt>{t('equipment.fields.' + key)}</dt><dd>{device[key]}</dd></div>)}</dl>
          : <p>{t('equipment.noBasicInformation')}</p> }} />
        {deviceSpecificationFields[device.equipment_type].some(key => device[key] != null) &&
          <DetailAccordion title={t('equipment.specs')} v-slots={{ default: () => <dl class="ap-equipment-definitions">
            {deviceSpecificationFields[device.equipment_type].filter(key => device[key] != null).map(key =>
              <div key={key}><dt>{t('equipment.fields.' + key)}</dt><dd>{key === 'sensor_color' ? t('equipment.values.' + device[key]) : String(device[key])}</dd></div>)}
          </dl> }} />}
        <DetailAccordion title={t('equipment.usage')} count={String(usage.length)} v-slots={{ default: () => usage.length
          ? <ul>{usage.map(item => <li key={item.train_id}>
            <Button class="ap-native-button ap-equipment-related" variant="link" size="link" {...{ type: 'button', onClick: () => openTrain(item.train_id) }}>{item.name}</Button>
          </li>)}</ul> : <p>{t('equipment.noUsage')}</p> }} />
        {device.equipment_type === 'camera' && <CameraPresets cameraId={device.id} />}
        <EquipmentError transient error={action.error.value} retry={action.error.value?.status === 409 ? refresh : undefined} />
        <DetailActions editLabel={t('equipment.editAction')} archived={Boolean(device.archived_at_utc)} pending={action.pending.value}
          onEdit={() => edit(device)} onArchive={() => void action.run(async signal => {
            if (signal.aborted) return;
            const result = await setEquipmentArchived(device, signal);
            if (!signal.aborted) { changed(result.archived_at_utc ? 'archivedReceipt' : 'restoredReceipt'); refresh(); }
          })} onDelete={() => void action.run(async signal => {
            if (signal.aborted) return;
            const impact = await equipmentDeletionImpact(`/astrophoto/v1/equipment/${encodeURIComponent(device.id)}`, signal);
            const entries = Object.values(impact.references).flat();
            const names = entries.map(item => item.name || '').filter(Boolean);
            if (!await confirmAction(t('equipment.deleteDevice'), t('equipment.deletionImpact', { count: entries.length }), names, 'delete')) return;
            await deleteEquipment(device, signal, impact.token);
            if (!signal.aborted) deleted();
          })} />
      </>;
    }} />;
  };
}, { props: ['id', 'edit', 'openTrain', 'changed', 'deleted'] });
