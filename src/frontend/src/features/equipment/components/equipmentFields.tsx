import { defineComponent, useId, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import { ApiError, displayError } from '../../../api/client';
import { useIssueNotice } from '../../../shared/IssueNotice';
import { errorText } from '../../../i18n/errorText';

export const EquipmentError = defineComponent((props: { error?: unknown; retry?: () => void; transient?: boolean }) => {
  const { t } = useI18n();
  useIssueNotice(() => {
    if (!props.error) return;
    const current = displayError(props.error);
    return { title: errorText(t, current), details: [current.code, current.requestId].filter((value): value is string => !!value), retry: props.retry, detailsFirst: true, logOnly: true };
  });
  return () => props.retry && props.error instanceof ApiError && props.error.status === 409
    ? <Button variant="secondary" size="md" {...{ type: 'button', onClick: props.retry }}>{t('equipment.reload')}</Button>
    : null;
}, { props: ['error', 'retry', 'transient'] });

export function renderEquipmentError(error: unknown, retry: () => void) {
  return <EquipmentError error={error} retry={retry} />;
}

type FieldProps = {
  label: string;
  name: string;
  hint?: string;
  action?: VNodeChild;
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
    const { label, name, hint, action, value, onChange, control, type = 'text', required = false, min, max, step, error } = props;
    const reason = error?.fields?.[name];
    const describedBy = [hint && id + '-hint', reason && id + '-error'].filter(Boolean).join(' ');
    const attributes = { id, name, required, value: value ?? '', 'aria-invalid': reason ? true : undefined,
      'aria-describedby': describedBy || undefined };
    return <div class="ap-equipment-field"><label for={id}>{label}{required ? ' *' : ''}</label>
      <div class="ap-equipment-field-value">
        <div class="ap-equipment-field-control">
          {control ? control(id, Boolean(reason)) : type === 'textarea' ? <Textarea {...{ ...attributes, maxlength: 4000, rows: 2 }}
            modelValue={value ?? ''} onUpdate:modelValue={(next: string | number | undefined) => onChange?.(String(next ?? ''))} /> :
            <Input {...{ ...attributes, type, min, max, step, maxlength: 120 }} modelValue={value ?? ''}
              onUpdate:modelValue={(next: string | number | undefined) => onChange?.(String(next ?? ''))} />}
          {action}
        </div>
        {hint && <small id={id + '-hint'} class="ap-equipment-field-hint">{hint}</small>}
        {Boolean(reason) && <small id={id + '-error'} class="ap-equipment-error">{t('equipment.validation.' + String(reason))}</small>}
      </div>
    </div>;
  };
}, { props: ['label', 'name', 'hint', 'action', 'type', 'required', 'min', 'max', 'step', 'error', 'control', 'value', 'onChange'] });
