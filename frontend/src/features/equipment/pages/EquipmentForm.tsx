import { defineComponent, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { saveEquipment, type Device, type DeviceInput, type Kind } from '../api';
import { EquipmentError, Field } from '../components/equipmentFields';
import { deviceSpecificationFields, numericSpecifications } from '../components/deviceSpecifications';
import { ComfySingleSelect } from '../../../shared/ComfySingleSelect';
import { useMutation } from '../../../shared/useMutation';

export const emptyDevice: DeviceInput = { name: '', product_name: '', notes: null };

export const EquipmentForm = defineComponent((props: {
  kind: Kind; original: Device | null; input: DeviceInput; change: (input: DeviceInput) => void;
  saved: (device: Device) => void; back: () => void; reload: (device: Device) => void;
}) => {
  const { t } = useI18n();
  const action = useMutation();
  const nameEdited = ref(Boolean(props.original));
  return () => {
    const { kind, original, input, change, saved, back, reload } = props;
    const pending = action.pending.value;
    const error = action.error.value;
    return <form class="ap-equipment-form" aria-busy={pending} onSubmit={event => {
      event.preventDefault();
      void action.run(async signal => {
        const device = await saveEquipment(kind, input, original, signal);
        if (!signal.aborted) saved(device);
      });
    }}>
      <h2>{t('equipment.' + (original ? 'editDevice' : 'addDevice'))} · {t('equipment.values.' + kind)}</h2>
      <fieldset disabled={pending}><legend>{t('equipment.basics')}</legend>
        <div class="ap-equipment-form-rows">
          <Field label={t('equipment.fields.product_name')} name="product_name" value={input.product_name} required
            error={error} onChange={product_name => change({ ...input, product_name,
              name: nameEdited.value ? input.name : product_name })} />
          <Field label={t('equipment.fields.name')} name="name" value={input.name} hint={t('equipment.uniqueDeviceNameHint')} required
            error={error} onChange={name => { nameEdited.value = true; change({ ...input, name }); }} />
          <Field label={t('equipment.fields.notes')} name="notes" type="textarea" value={input.notes}
            error={error} onChange={notes => change({ ...input, notes: notes || null })} />
        </div>
      </fieldset>
      {deviceSpecificationFields[kind].length > 0 && <fieldset disabled={pending}><legend>{t('equipment.specs')}</legend>
        <div class="ap-equipment-form-rows">{deviceSpecificationFields[kind].map(key => key === 'sensor_color'
          ? <Field key={key} label={t('equipment.fields.' + key)} name={key} error={error} control={(id, invalid) =>
            <ComfySingleSelect id={id} label={t('equipment.fields.' + key)} value={input.sensor_color ?? ''}
              options={[{ value: '', label: t('equipment.unspecified') }, { value: 'color', label: t('equipment.values.color') },
                { value: 'mono', label: t('equipment.values.mono') }]}
              aria-invalid={invalid} onChange={(value: string) => change({ ...input, sensor_color: value ? value as 'color' | 'mono' : null })} />} />
          : <Field key={key} label={t('equipment.fields.' + key)} name={key} error={error}
            type={numericSpecifications.has(key) ? 'number' : 'text'} min={numericSpecifications.has(key) ? 0 : undefined}
            step={key.startsWith('resolution_') ? 1 : 'any'} value={input[key] ?? null}
            onChange={value => change({ ...input, [key]: value === '' ? null : numericSpecifications.has(key) ? Number(value) : value })} />)}</div>
      </fieldset>}
      <EquipmentError error={error} retry={error?.status === 409 && original ? () => reload(original) : undefined} />
      <div class="ap-equipment-actions">
        <Button class="ap-native-button" variant="textonly" size="md" disabled={pending} {...{ type: 'button', onClick: back }}>{t('equipment.cancel')}</Button>
        <Button class="ap-native-button" variant="primary" size="md" disabled={pending} {...{ type: 'submit' }}>{t(pending ? 'equipment.saving' : 'equipment.save')}</Button>
      </div>
    </form>;
  };
}, { props: ['kind', 'original', 'input', 'change', 'saved', 'back', 'reload'] });
