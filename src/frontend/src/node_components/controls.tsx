import { defineComponent, useId, type Ref } from 'vue';
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';
import { Switch } from '@/shared/designSystem';
import type { Field } from './bindings';

export interface Parameters {
  tick: Ref<number>;
  read: (key: string) => unknown;
  write: (key: string, value: unknown) => void;
}

type Props = { field: Field; kind?: string; model: Parameters };

export const ParameterControl = defineComponent((props: Props) => {
  const id = useId();
  return () => {
    const { field, model, kind } = props;
    const label = field.display_name;
    const value = model.read(field.id);
    const update = (next: unknown) => model.write(field.id, next);
    const number = (slider: boolean) => <input class={slider ? '' : 'ap-input'} type={slider ? 'range' : 'number'}
      id={slider ? undefined : id} aria-label={slider ? label : undefined} min={field.min} max={field.max}
      step={field.step ?? (field.type === 'Int' ? 1 : 'any')} value={Number(value)}
      onInput={event => {
        const input = event.target as HTMLInputElement;
        if (input.validity.valid && Number.isFinite(input.valueAsNumber)) update(input.valueAsNumber);
      }}
      onBlur={event => { (event.target as HTMLInputElement).value = String(model.read(field.id)); }} />;
    return <div class="ap-declared-field">
      <label for={id}>{label}</label>
      {field.options ? <ComfySingleSelect id={id} compact label={label} value={String(value)}
        options={field.options.map(key => ({ value: key, label: key }))} onChange={update} />
        : field.type === 'Boolean' ? <Switch {...{id}} aria-label={label} modelValue={Boolean(value)} onUpdate:modelValue={update} />
        : field.type === 'String' ? <input id={id} class="ap-input" value={String(value ?? '')}
            onChange={event => update((event.target as HTMLInputElement).value)} />
        : <div class="ap-declared-numeric">{kind === 'Slider' && number(true)}{number(false)}</div>}
    </div>;
  };
}, {props: ['field', 'kind', 'model']});
