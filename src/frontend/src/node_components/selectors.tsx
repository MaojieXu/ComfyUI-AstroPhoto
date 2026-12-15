import { computed, defineComponent, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';
import { Button } from '@/shared/designSystem';
import type { Field } from './bindings';
import type { Parameters } from './parameterBinding';

type Props = { model: Parameters; field: Field; size: number[]; src: string; selected: { index: number }; fields?: boolean };

export const GeometryEditor = defineComponent((props: Props) => {
  const id = useId();
  const { t } = useI18n();
  const draft = ref<number[]>();
  const error = ref(false);
  let drag: { start: number[]; original: number[]; handle: string; pointer: number; clientX: number; clientY: number } | undefined;
  const rect = props.field.type === 'Rect';
  const points = computed(() => (props.model.read(props.field.id) || []) as number[][]);
  const current = () => rect ? (props.model.read(props.field.id) || []) as number[] : points.value[props.selected.index] ?? [];
  function commit(values: number[]) {
    const [x,y,w,h] = values;
    const [width,height] = props.size;
    error.value = values.some(n => !Number.isInteger(n) || n < 0) ||
      (rect ? !w || !h || x+w>width || y+h>height : x>=width || y>=height);
    if (error.value) return;
    if (rect) props.model.write(props.field.id, values);
    else {
      const next = [...points.value];
      next[props.selected.index] = values;
      props.model.write(props.field.id, next);
    }
  }
  function position(event: PointerEvent) {
    const svg = event.currentTarget as SVGSVGElement;
    const matrix = svg.getScreenCTM();
    if (!matrix) return;
    const {x,y} = new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse());
    if (!drag && (x<0 || y<0 || x>=props.size[0] || y>=props.size[1])) return;
    return [x,y].map((v,i) => Math.max(0,Math.min(props.size[i]-(rect?0:1),rect?Math.round(v):Math.floor(v))));
  }
  function start(event: PointerEvent) {
    if (event.button || drag) return;
    const start = position(event);
    if (!start) return;
    event.stopPropagation();
    const handle = (event.target as SVGElement).dataset.handle ?? '';
    (event.currentTarget as SVGSVGElement).focus();
    if (!rect) props.selected.index = handle ? Number(handle) : points.value.length;
    drag = { start, original: current(), handle, pointer: event.pointerId,
      clientX: event.clientX, clientY: event.clientY };
    (event.currentTarget as SVGSVGElement).setPointerCapture(event.pointerId);
    if (!rect && !handle) draft.value = start;
  }
  function move(event: PointerEvent) {
    if (!drag || drag.pointer !== event.pointerId) return;
    const p = position(event);
    if (!p) return;
    if (!rect) {
      if (!drag.handle) { draft.value = p; return; }
      // Select on click. Drag relative to the grab position, not the center of the marker.
      if (!draft.value && Math.hypot(event.clientX-drag.clientX,event.clientY-drag.clientY)<3) return;
      const { original, start } = drag;
      draft.value = p.map((value,i)=>Math.max(0,Math.min(props.size[i]-1,original[i]+value-start[i])));
      return;
    }
    const { start, handle, original: [x,y,w,h] } = drag;
    if (handle === 'move') {
      draft.value = [Math.max(0,Math.min(props.size[0]-w,x+p[0]-start[0])),
        Math.max(0,Math.min(props.size[1]-h,y+p[1]-start[1])),w,h];
      return;
    }
    const a = handle ? x+(handle.includes('w')?w:0) : start[0];
    const b = handle ? y+(handle.includes('n')?h:0) : start[1];
    const vertical = handle==='n' || handle==='s';
    const horizontal = handle==='e' || handle==='w';
    draft.value = [vertical?x:Math.min(a,p[0]), horizontal?y:Math.min(b,p[1]),
      vertical?w:Math.abs(a-p[0]), horizontal?h:Math.abs(b-p[1])];
  }
  function cancel() {
    drag = undefined;
    draft.value = undefined;
    if (!rect) props.selected.index = Math.min(props.selected.index,Math.max(0,points.value.length-1));
  }
  return () => {
    const [width,height] = props.size;
    const values = draft.value ?? current();
    const [x,y,w,h] = values;
    const r = Math.max(width,height)/60;
    if (props.fields) return <div class="ap-editor-fields">
      <strong>{props.field.display_name}</strong>
      {!rect && <>
        <Button size="sm" aria-label={t('declaredPreview.previous')} disabled={!props.selected.index} {...{onClick:()=>props.selected.index--}}>◀</Button>
        <span>{points.value.length ? props.selected.index+1 : 0} / {points.value.length}</span>
        <Button size="sm" aria-label={t('declaredPreview.next')} disabled={props.selected.index>=points.value.length-1}
          {...{onClick:()=>props.selected.index++}}>▶</Button>
      </>}
      {(rect ? ['X','Y','W','H'] : ['X','Y']).map((name,i) =>
        <label for={id+name} key={name}>{name}
          <input id={id+name} type="number" class="ap-input" min={i>1?1:0}
            disabled={!rect && !values.length} value={values[i] ?? [0,0,width,height][i]}
            onChange={e => {
              const next = values.length ? [...values] : [0,0,width,height];
              next[i] = (e.target as HTMLInputElement).valueAsNumber;
              commit(next);
            }} />
        </label>)}
      {!rect && <Button size="sm" disabled={!values.length} {...{onClick: () => {
        props.model.write(props.field.id,points.value.filter((_,i) => i!==props.selected.index));
        props.selected.index = 0;
      }}}>{t('declaredPreview.remove')}</Button>}
      <Button size="sm" {...{onClick: () => {
        props.model.write(props.field.id,rect ? (props.field.default ?? null) : []);
        props.selected.index = 0;
        error.value = false;
      }}}>{rect ? t('nodePreview.reset') : t('declaredPreview.clear')}</Button>
      {error.value && <span role="status">{t('declaredPreview.invalid')}</span>}
    </div>;
    const samples = rect ? [] : [...points.value];
    if (!rect && draft.value) samples[props.selected.index] = draft.value;
    return <svg class="ap-declared-image" viewBox={'0 0 '+width+' '+height} tabindex={0}
      aria-label={props.field.display_name} onPointerdown={start} onPointermove={move}
      onPointerup={e => {
        if (drag?.pointer !== e.pointerId) return;
        move(e);
        if (draft.value && (rect || !drag.handle || draft.value.some((v,i)=>v!==drag?.original[i]))) {
          commit(draft.value);
        }
        cancel();
      }} onKeydown={e => { if (e.key==='Escape' && drag) {e.stopPropagation(); cancel();} }}
      {...{onLostpointercapture:cancel, onPointercancel:cancel}}>
      <image href={props.src} width={width} height={height} preserveAspectRatio="none"/>
      {rect && w>0 && h>0 && <g>
        <rect data-handle="move" x={x} y={y} width={w} height={h} fill="currentColor" fill-opacity=".1"
          stroke="currentColor" stroke-width={r/5} />
        {['nw','n','ne','w','e','sw','s','se'].map(side => <circle key={side} data-handle={side}
          cx={x+(side.includes('e')?w:side.includes('w')?0:w/2)}
          cy={y+(side.includes('s')?h:side.includes('n')?0:h/2)} r={r} fill="currentColor"/>)}
      </g>}
      {samples.map(([px,py],i) => <g key={i} transform={'translate('+(px+.5)+' '+(py+.5)+')'}>
        <circle data-handle={String(i)} r={r} stroke="currentColor" fill="currentColor"
          fill-opacity={i===props.selected.index?1:0.2} stroke-width={r/5}/>
        <text x={r} y={-r} fill="currentColor" font-size={r*2} pointer-events="none">{i+1}</text>
      </g>)}
    </svg>;
  };
},{props:['model','field','size','src','selected','fields']});
