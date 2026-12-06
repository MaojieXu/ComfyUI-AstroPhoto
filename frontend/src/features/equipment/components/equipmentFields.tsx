import { defineComponent, useId, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import { ApiError, displayError } from '../../../api/client';
import { useIssueNotice } from '../../../shared/IssueNotice';

export const EquipmentError = defineComponent((props: { error?: unknown; retry?: () => void; transient?: boolean }) => {
  const { t, te } = useI18n();
  useIssueNotice(() => {
    if (!props.error) return;
    const current = displayError(props.error);
    const key = ['equipment.errors.' + current.code, 'errors.' + current.code].find(key => te(key));
    return { title: t(key ?? 'errors.unknown'), details: [current.code, current.requestId].filter((value): value is string => !!value), retry: props.retry };
  });
  return () => null;
}, { props: ['error', 'retry', 'transient'] });

export function renderEquipmentError(error: unknown, retry: () => void) {
  return <EquipmentError error={error} retry={retry} />;
}

type FieldProps = {
  label: string;
  name: string;
  type?: 'text' | 'number' | 'textarea' | 'search';
  required?: boolean;
  min?: number;
  max?: number;
  step?: number | 'any';
  error?: ApiError;
} & (
  | { control: (id: string, invalid: boolean) => VNodeChild; value?: never; onChange?: never }
  | { control?: never; value: string | number | null; onChange: (value: string) => void }
);

export const Field = defineComponent((props: FieldProps) => {
  const { t } = useI18n();
  const id = useId();
  return () => {
    const { label, name, value, onChange, control, type = 'text', required = false, min, max, step, error } = props;
    const reason = error?.fields?.[name];
    const attributes = { id, name, required, value: value ?? '', 'aria-invalid': reason ? true : undefined,
      'aria-describedby': reason ? id + '-error' : undefined };
    return <div class="ap-equipment-field"><label for={id}>{label}{required ? ' *' : ''}</label>
      {control ? control(id, Boolean(reason)) : type === 'textarea' ? <Textarea class="ap-native-input" {...{ ...attributes, maxlength: 4000, rows: 2 }}
        modelValue={value ?? ''} onUpdate:modelValue={(next: string | number | undefined) => onChange?.(String(next ?? ''))} /> :
        <Input class="ap-native-input" {...{ ...attributes, type, min, max, step, maxlength: 120 }} modelValue={value ?? ''}
          onUpdate:modelValue={(next: string | number | undefined) => onChange?.(String(next ?? ''))} />}
      {Boolean(reason) && <small id={id + '-error'} class="ap-equipment-error">{t('equipment.validation.' + String(reason))}</small>}
    </div>;
  };
}, { props: ['label', 'name', 'type', 'required', 'min', 'max', 'step', 'error', 'control', 'value', 'onChange'] });
