import { defineComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import type { Placement } from './RectField';

type Props = {
  src: string; size: number[]; area?: number[] | null; draft?: number[];
  result?: string; placement?: Placement; editable: boolean; mask: boolean;
  zoom?: number; onDraft: (box?: number[])=>void; onCommit: (box:number[])=>void;
};

const handles = ['nw','n','ne','e','se','s','sw','w'];

export const RectEditor = defineComponent((props: Props) => {
  const svg = ref<SVGSVGElement>();
  const unit = ref(1);
  function measure() {
    const matrix = svg.value?.getScreenCTM();
    if (matrix?.a) unit.value = 1 / Math.hypot(matrix.a,matrix.b);
  }
  const observer = new ResizeObserver(measure);
  onMounted(()=>{observer.observe(svg.value!); measure();});
  watch(()=>props.zoom,measure,{flush:'post'});
  let drag: { id:number; handle:string; x:number; y:number; box:number[] } | undefined;
  function cancel() {
    if (!drag) return;
    drag=undefined;
    props.onDraft();
  }
  onBeforeUnmount(()=>{observer.disconnect();cancel();});
  watch([()=>props.src,()=>props.editable,()=>props.area],cancel);
  function point(e:PointerEvent) {
    const matrix=svg.value?.getScreenCTM();
    if (!matrix) return;
    const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());
    if (!drag && (x<0 || y<0 || x>props.size[0] || y>props.size[1])) return;
    return [x,y].map((v,i)=>Math.round(Math.max(0,Math.min(props.size[i],v))));
  }
  function start(e:PointerEvent) {
    if (!props.editable || drag || e.button!==0) return;
    const p=point(e);
    if (!p) return;
    measure();
    const handle=(e.target as SVGElement).dataset.handle ?? '';
    e.stopPropagation();
    e.preventDefault();
    svg.value!.focus({preventScroll:true});
    svg.value!.setPointerCapture(e.pointerId);
    drag={id:e.pointerId,handle,x:p[0],y:p[1],box:props.area ?? [0,0,...props.size]};
  }
  function move(e:PointerEvent) {
    if (drag?.id!==e.pointerId) return;
    const p=point(e);
    if (!p) return;
    const [px,py]=p;
    const {handle,box:[x,y,w,h]}=drag;
    let next;
    if (handle==='move') {
      next=[Math.max(0,Math.min(props.size[0]-w,x+px-drag.x)),
        Math.max(0,Math.min(props.size[1]-h,y+py-drag.y)),w,h];
    } else {
      const ax=handle ? x+(handle.includes('w')?w:0) : drag.x;
      const ay=handle ? y+(handle.includes('n')?h:0) : drag.y;
      const vertical=handle==='n'||handle==='s';
      const horizontal=handle==='w'||handle==='e';
      // Keep the grab offset inside the handle even at small zoom.
      const bx=handle ? Math.max(0,Math.min(props.size[0],x+(handle.includes('e')?w:0)+px-drag.x)) : px;
      const by=handle ? Math.max(0,Math.min(props.size[1],y+(handle.includes('s')?h:0)+py-drag.y)) : py;
      next=[vertical?x:Math.min(ax,bx),horizontal?y:Math.min(ay,by),
        vertical?w:Math.abs(bx-ax),horizontal?h:Math.abs(by-ay)];
    }
    props.onDraft(next);
    return next;
  }
  function finish(e:PointerEvent) {
    if (!drag || e.pointerId!==drag.id) return;
    const next=move(e);
    if (next && next[2] && next[3] && next.some((v,i)=>v!==drag!.box[i])) props.onCommit(next);
    cancel();
  }
  return ()=>{
    const {size:[width,height],src,area,draft,mask,result,placement,editable}=props;
    const [x,y,w,h]=draft ?? area ?? [0,0,width,height];
    const u=unit.value;
    const length=Math.min(12*u,w/3,h/3);
    const hit=Math.min(16*u,w/2,h/2);
    const placed=placement && !draft && result;
    const [pw,ph]=placement?.input_dimensions ?? [width,height];
    const [left,top,rw,rh]=placement?.rect ?? [0,0,pw,ph];
    return <svg ref={svg} class="ap-declared-image ap-crop" data-editable={editable}
      viewBox={'0 0 '+width+' '+height} tabindex={editable?0:undefined}
      onPointerdown={start} onPointermove={move} onPointerup={finish}
      onPointercancel={cancel} {...{onLostpointercapture:cancel}}
      onKeydown={e=>{if(e.key==='Escape' && drag){e.stopPropagation();cancel();}}}>
      <image href={src} width={width} height={height} preserveAspectRatio="none"/>
      {placed && <image href={result} x={left*width/pw} y={top*height/ph}
        width={rw*width/pw} height={rh*height/ph} preserveAspectRatio="none"/>}
      {mask && <path fill="black" fill-opacity=".65" fill-rule="evenodd" pointer-events="none"
        d={`M0 0H${width}V${height}H0Z M${x} ${y}h${w}v${h}h${-w}Z`}/>}
      {editable && (area || draft) && <g class="ap-crop-box">
        <rect data-handle="move" x={x} y={y} width={w} height={h} fill="transparent"
          vector-effect="non-scaling-stroke" stroke-width="1"/>
        {handles.map(side=>{
          const dx=side.includes('w')?1:side.includes('e')?-1:0;
          const dy=side.includes('n')?1:side.includes('s')?-1:0;
          if ((!dx && w<42*u) || (!dy && h<42*u)) return null;
          const mark=dx && dy ? `M${dx*length} 0H0V${dy*length}`
            : dx ? `M0 ${-8*u}v${16*u}` : `M${-8*u} 0h${16*u}`;
          return <g key={side} transform={`translate(${x+w*(1-dx)/2} ${y+h*(1-dy)/2})`}>
            <path class={dx && dy?'ap-crop-corner':'ap-crop-edge'} d={mark} vector-effect="non-scaling-stroke"
              fill="none" stroke="white" stroke-width="3" pointer-events="none"/>
            <rect data-handle={side} x={-hit/2} y={-hit/2} width={hit} height={hit}
              fill="transparent" style={{cursor:side+'-resize'}}/>
          </g>;
        })}
      </g>}
      {editable && draft && <text x={x+w/2} y={y+h/2} text-anchor="middle" font-size={13*u}
        fill="white" stroke="black" stroke-width={3*u} paint-order="stroke" pointer-events="none">{w} × {h}</text>}
    </svg>;
  };
},{props:['src','size','area','draft','result','placement','editable','mask','zoom','onDraft','onCommit']});
