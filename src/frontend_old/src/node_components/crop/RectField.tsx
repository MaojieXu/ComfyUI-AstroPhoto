import { defineComponent, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { Button, Input } from '@/shared/designSystem';
import type { Field } from '../bindings';
import type { Parameters } from '../parameterBinding';
import './crop.css';

export type Placement = { input_version: string; input_original: number[]; input_dimensions: number[]; rect: number[] };

type Props = { field: Field; model: Parameters; size?: number[]; draft?: number[]; disabled: boolean };

export const RectField = defineComponent((props: Props) => {
  const { t } = useI18n();
  const invalid = ref(false);
  // Before the first preview, collect incomplete digits locally.
  const pending = ref<(number|undefined)[]>([0,0,undefined,undefined]);
  function clear() {
    invalid.value=false;
    pending.value=[0,0,undefined,undefined];
  }
  watch([()=>props.size,()=>props.model.read(props.field.id)],clear);
  function change(index: number, input: HTMLInputElement, values: (number|undefined)[]) {
    const next = [...values];
    next[index] = input.valueAsNumber;
    if (!props.size && next.includes(undefined)) {
      invalid.value = !Number.isSafeInteger(next[index]) || input.valueAsNumber < (index<2?0:1);
      if (!invalid.value) pending.value=next;
      else input.value=String(values[index] ?? '');
      return;
    }
    const [x,y,w,h] = next as number[];
    invalid.value = !next.every(Number.isSafeInteger) || x < 0 || y < 0 || w < 1 || h < 1 ||
      !!props.size && (x+w > props.size[0] || y+h > props.size[1]);
    if (invalid.value) input.value = String(values[index] ?? '');
    else if (next[index] !== values[index]) props.model.write(props.field.id, next);
  }
  return () => {
    const { field, model, size, draft, disabled } = props;
    const area = draft ?? model.read(field.id) as number[] | null;
    const values = area ?? (size ? [0,0,...size] : pending.value);
    return <div class="ap-crop-fields">
      <strong>{field.display_name}</strong>
      <Button size="sm" disabled={disabled || (!area && !pending.value.some(Boolean))} {...{type:'button', onClick:()=>{
        clear();
        if (area) model.write(field.id,null);
      }}}>{t('nodePreview.reset')}</Button>
      {['X','Y','W','H'].map((name,i)=><label key={name}>{name}
        <Input aria-label={field.display_name+' '+name} modelValue={values[i] ?? (i<2 ? 0 : '')}
          {...{type:'number',disabled,min:i<2?0:1,step:1,placeholder:'—',
            onChange:(event:Event)=>change(i,event.target as HTMLInputElement,values),
            onKeydown:(event:KeyboardEvent)=>{
              const input=event.target as HTMLInputElement;
              if (event.key==='Escape') {
                event.stopPropagation();
                input.value=String(values[i] ?? '');
                invalid.value=false;
                input.blur();
              } else if (event.key==='Enter') input.blur();
            }}}/>
      </label>)}
      {!size && !area && <small>{t('declaredPreview.input')}</small>}
      {size && <small>{size.join(' × ')} → {values.slice(2).join(' × ')}</small>}
      {invalid.value && <small role="status">{t('declaredPreview.invalid')}</small>}
    </div>;
  };
},{props:['field','model','size','draft','disabled']});
