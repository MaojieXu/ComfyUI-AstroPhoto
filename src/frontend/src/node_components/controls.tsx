import { defineComponent, useId } from 'vue';
import { Input, NumberField, NumberFieldInput, NumberFieldIncrement, NumberFieldDecrement, Slider, Switch, SingleSelect } from '@/shared/designSystem';
import type { Field } from './bindings';
import type { Parameters } from './parameterBinding';

type Props = { field: Field; kind?: string; model: Parameters };

export const ParameterControl = defineComponent((props: Props) => {
  const id = useId();
  return () => {
    const { field, model, kind } = props;
    const label = field.display_name;
    const value = model.read(field.id);
    const update = (next: unknown) => model.write(field.id, next);
    const step = field.step ?? (field.type === 'Int' ? 1 : 0.01);
    const numeric = {min:field.min,max:field.max,step};
    const sliding = kind === 'Slider';
    return <div class="ap-declared-field">
      <label for={id}>{label}</label>
      {field.options ? <SingleSelect accessibleLabel={label} modelValue={String(value)}
        options={field.options.map(key=>({value:key,name:key}))} onUpdate:modelValue={v=>{if(v!==undefined) update(v);}}/>
        : field.type === 'Boolean' ? <Switch {...{id}} aria-label={label} modelValue={Boolean(value)} onUpdate:modelValue={update} />
        : field.type === 'String' ? <Input {...{id}} aria-label={label} modelValue={String(value ?? '')} onUpdate:modelValue={update}/>
        : <div class="ap-declared-numeric">
            {sliding && <Slider {...numeric} aria-label={label} modelValue={[Number(value)]}
              onUpdate:modelValue={values=>{if(values?.length) update(values[0]);}}/>}
            <NumberField {...numeric} modelValue={Number(value)} onUpdate:modelValue={update}
              formatOptions={{useGrouping:false, maximumFractionDigits:Math.max(3, String(step).split('.')[1]?.length ?? 0)}}>
              {!sliding && <NumberFieldDecrement/>}
              <NumberFieldInput {...{id}} aria-label={label}/>
              {!sliding && <NumberFieldIncrement/>}
            </NumberField>
          </div>}
    </div>;
  };
},{props: ['field', 'kind', 'model']});
