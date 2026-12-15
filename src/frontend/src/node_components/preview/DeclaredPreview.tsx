import { computed, defineComponent, onUnmounted, reactive, ref, shallowRef, useId, watch, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import { storageSession } from '@/features/storage/storageSession';
import { cacheNode, workflowCache } from '@/host/workflowCache';
import { ApiError, isRecord, requestJson } from '@/api/client';
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';
import { Button, Switch } from '@/shared/designSystem';
import type { Definition, NodeBinding, Viewer } from '../bindings';
import { previewStatus } from '../bindings';
import type { Parameters } from '../parameterBinding';
import { GeometryEditor } from '../selectors';
import { RectEditor } from '../crop/RectEditor';
import { RectField, type Placement } from '../crop/RectField';
import { Inspector } from './Inspector';
import { missingPreview, type MissingPreview } from './readiness';
import { dependencies, graphInputs, previewSnapshot } from './graph';
import { defaultPreviewFactor } from './settings';
import './declared.css';

type Props = { host: ComfyApp; node: LGraphNode; bindings: Map<string,NodeBinding>; viewer: Viewer;
  def: Definition; model: Parameters; controls: ()=>VNodeChild };
type Result = { placement?: Placement; file_count?:number; independent_stretch?: boolean; frames: {id:string;name:string}[]; image?: string; before?: string; aligned: boolean;
  frame?: string; version:string; original:number[]; dimensions:number[]; total:number; failures:{filename:string;reason:string}[] };
type Selection = { expanded:boolean; source:number; frame?:string; sequenceFrame?:string; mode:string; linked:boolean;
  members?: unknown[] };
type Session = { views:Map<string,Selection> };
const sessions = new WeakMap<object,Session>();


function failureText(error: unknown) {
  if (!(error instanceof ApiError)) return error instanceof Error ? error.message : String(error);
  const reason = error.details?.preview_reason;
  return [error.code, typeof reason === 'string' ? reason : '', error.stage, error.reasonCode, error.requestId]
    .filter(Boolean).join(' · ');
}

export const DeclaredPreview = defineComponent((props:Props) => {
  const {host,node,viewer,model} = props;
  const {t,locale} = useI18n();
  const id = useId();
  const store = host.extensionManager.workflow;
  const workflow = store.activeWorkflow;
  const cache = workflowCache(host);
  const tab = workflow ? cache?.viewOwner?.(workflow) ?? workflow : node;
  if (!sessions.has(tab)) sessions.set(tab,reactive({views:new Map<string,Selection>()}));
  const session = sessions.get(tab)!;
  const owner = String(node.id)+'/'+viewer.id;
  if (!session.views.has(owner)) session.views.set(owner,{ expanded:false,
    source:viewer.sources.findIndex(s=>s.port===viewer.default.port && s.direction===viewer.default.direction),
    mode:'normal', linked:true });
  const view = session.views.get(owner)!;
  const inspector = ref(false);
  const editing = ref(true);
  const firstOutput = viewer.sources.findIndex(s=>s.direction==='output');
  const inputs = viewer.sources.filter(s=>s.direction==='input').map(s=>({
    value:s.port,label:[...props.def.inputs,...props.def.extra_inputs].find(f=>f.id===s.port)?.display_name ?? s.port,
  }));
  const comparisonPort = ref(inputs[0]?.value);
  const selector = props.def.components.find(item=>item.type==='RectSelector' && item.view===viewer.id && item.crop_output);
  const crop = selector?.type==='RectSelector' ? props.def.parameters.find(f=>f.id===selector.bind) : undefined;
  const cropOutput = selector?.type==='RectSelector' ? viewer.sources.find(s=>s.direction==='output' && s.port===selector.crop_output) : undefined;
  const cropSize = shallowRef<number[]>();
  const draft = shallowRef<number[]>();
  const pairedCrop = () => !!crop && (inspector.value || source.value.direction==='output');
  const comparing = ()=>pairedCrop() || (inspector.value && inputs.length>0 && source.value.direction==='output');
  const selected = reactive({index:0});
  const visible = ()=>view.expanded || inspector.value;
  const storage = storageSession(host);
  const sameTab = ()=>workflow===store.activeWorkflow || (store.activeWorkflow && cache?.viewOwner?.(store.activeWorkflow)===tab);
  const active = ()=>(storage?.foreground.value ?? true) && sameTab() && !cache?.loading?.value && !store.isBusy && !host.configuringGraph && !!node.graph;
  const source = computed(()=>viewer.sources[view.source]);
  const sequenceSource = computed(()=>{
    const current = source.value;
    const def = props.def;
    const ports = current.direction==='input' ? [...def.inputs,...def.extra_inputs] : def.outputs;
    return ports.find(field=>field.id===current.port)?.type==='FOLDER_PATH';
  });
  const memberFields = [...props.def.inputs, ...props.def.parameters]
    .filter(p => ['FileSelections', 'FileSelection', 'ASTRO_FOLDER_SOURCE', 'ASTRO_FILE_SOURCE'].includes(p.type));
  const candidates = shallowRef<Result['frames']>([]);
  const editor = computed(()=> {
    const current = source.value;
    if (crop || current.direction!=='input') return undefined;
    for (const component of props.def.components) {
      if (!('view' in component) || component.view!==viewer.id) continue;
      const field = props.def.parameters.find(f=>f.id===component.bind);
      if (field?.relative_to?.port===current.port) return field;
    }
    return undefined;
  });
  const data = shallowRef<Result>();
  const reference = shallowRef<Result>();
  const referenceError = ref('');
  const status = ref('');
  const missing = shallowRef<MissingPreview>();
  const diagnostic = ref('');
  const loading = ref(false);
  let controller: AbortController | undefined;
  let debounce = 0;
  let previous: ReturnType<typeof observed> | undefined;
  let foreground = false;
  let awaitingTab = false;
  let stale = false;
  if (!previewStatus.has(node)) previewStatus.set(node,new Map());
  previewStatus.get(node)!.set(viewer.id,()=>{
    const state = !visible() ? 'hidden' : waiting() ? 'waiting' : stale || changed(observed()) ? 'stale' :
      loading.value ? 'pending' : missing.value ? 'missing' : diagnostic.value ? 'failed' : data.value?.image ? 'ready' : 'empty';
    const response = data.value;
    const version = source.value.direction==='input' && response?.placement
      ? response.placement.input_version : response?.version;
    return {...source.value,state,...(state==='ready' ? {version,frame:response?.frame} : {})};
  });
  function waiting() {
    if (!storage) return '';
    const state = storage.lifecycle.value;
    const error = storage.failure.value ?? (storage.ready.value ? storage.settingsFailure.value : undefined);
    if (error) return [t(storage.failure.value ? 'storageLifecycle.stale' : 'declaredPreview.settings'),failureText(error)].join(' · ');
    if (!storage.ready.value) {
      const phase = state?.lifecycle_status;
      const key = phase && ['waiting_user','waiting_retry','resetting','closing','closed'].includes(phase) ? phase : 'opening';
      const cause = state?.error;
      return [t('storageLifecycle.' + key),cause?.code,cause?.stage,cause?.reason_code,cause?.details?.request_id].filter(Boolean).join(' · ');
    }
    if (!cache?.storageReady.value) return t('declaredPreview.settings');
    return cache.connected.value ? '' : t('declaredPreview.notReady');
  }
  function observed() {
    const local: unknown[] = [defaultPreviewFactor.value, cache?.generation.value, cache?.storageReady.value];
    const members = memberFields.map(field => node.widgets?.find(widget => widget.name === field.id)?.value);
    const upstream = dependencies(node, !pairedCrop() && source.value.direction === 'input' ? source.value.port : undefined, local, members, props.bindings);
    return { local, upstream, members };
  }
  function syncMembers(members: unknown[]) {
    if (view.members && differs(members, view.members)) {
      view.frame = view.sequenceFrame = undefined;
      candidates.value = [];
    }
    view.members = members;
  }
  function differs(values: unknown[], old?: unknown[]) {
    return !old || values.length !== old.length || values.some((v, i) => v !== old[i]);
  }
  function changed(next: ReturnType<typeof observed>) {
    return differs(next.local, previous?.local) || differs(next.upstream, previous?.upstream);
  }
  function stop() {
    window.clearTimeout(debounce);
    debounce = 0;
    controller?.abort();
    controller = undefined;
  }
  async function load() {
    if (!active() || !visible()) return;
    stop();
    if (waiting()) { foreground = false; loading.value = false; return; }
    awaitingTab = false;
    stale = false;
    const snapshot = observed();
    syncMembers(snapshot.members);
    previous = snapshot;
    foreground = true;
    controller = new AbortController();
    const {signal} = controller;
    loading.value = true;
    status.value = '';
    diagnostic.value = '';
    const current = pairedCrop() && cropOutput ? cropOutput : source.value;
    try {
      const graph = graphInputs(host,props.bindings);
      missing.value = missingPreview(graph,props.bindings,String(node.id),current,locale.value.startsWith('zh'));
      if (missing.value) {
        data.value=undefined;
        cropSize.value=undefined;
        candidates.value=[];
        view.frame=view.sequenceFrame=undefined;
        return;
      }
      if (!data.value) status.value = t('declaredPreview.notReady');
      const location = await cacheNode(host,node);
      if (signal.aborted || !active()) return;
      if (changed(observed())) { scan(); return; }
      status.value = '';
      if (!location) {awaitingTab = true; data.value = undefined; status.value = t('declaredPreview.notReady'); return;}
      const target = { node:location.node_id,...current, frame:sequenceSource.value ? view.frame : undefined, mode:view.mode, linked:view.linked,
        compare_input: comparing()
          ? crop?.relative_to?.port ?? comparisonPort.value : undefined };
      const result = await requestJson('/astrophoto/v1/node-components/preview','POST',{
        ...previewSnapshot(host,props.bindings),tab:location.tab_id,target,
      },signal,null);
      if (signal.aborted || !active()) return;
      if (changed(observed())) { scan(); return; }
      if (!isRecord(result) || !Array.isArray(result.frames)) throw new ApiError('schema');
      const response = result as Result;
      if (crop) cropSize.value = response.placement?.input_original ?? (current.direction==='input' ? response.original : undefined);
      candidates.value = response.frames;
      data.value = response;
      if (response.frame) view.frame = response.frame;
      status.value = response.image ? '' : t(response.frames.length?'declaredPreview.missing':'declaredPreview.empty');
    } catch (error) {
      if (!signal.aborted && active()) {
        if (changed(observed())) { scan(); return; }
        data.value = undefined;
        const details = error instanceof ApiError ? error.details : undefined;
        if (Array.isArray(details?.frames) && details.frames.every(f=>isRecord(f) &&
            typeof f.id==='string' && typeof f.name==='string')) {
          candidates.value = details.frames;
          if (typeof details.frame==='string') view.frame = details.frame;
        }
        if (details?.missing_port) {
          const owner=host.rootGraphOrUndefined?.nodes.find(n=>String(n.id)===String(details.missing_node));
          const binding=owner && props.bindings.get(owner.comfyClass ?? '');
          const def=binding?.mode==='declared' ? (locale.value.startsWith('zh') ? binding.zh : binding.definition) : undefined;
          const port=def && [...def.inputs,...def.extra_inputs].find(f=>f.id===details.missing_port);
          missing.value={kind:'input',ports:[port && def ? def.display_name+' · '+port.display_name :
            String(details.missing_node)+' / '+String(details.missing_port)]};
          return;
        }
        diagnostic.value=[props.def.display_name,node.id,current.port,failureText(error)].join(' · ');
        const code=error instanceof ApiError ? error.code : '';
        status.value=typeof details?.preview_reason==='string' ? details.preview_reason :
          t('declaredPreview.'+(code==='FITS_INVALID'?'invalidFits':code==='SOURCE_NOT_FOUND'?'notFound':'failure'));
      }
    } finally {
      if (!signal.aborted && active()) loading.value = false;
    }
  }
  // Only unpaired sources compare two display modes.
  // Watching a shallowRef directly forces this entire watcher to run on every
  // lifecycle poll, even when waiting() is unchanged, briefly dropping the pair.
  watch([inspector, () => data.value, comparing, editing, active, waiting], async (_, __, cleanup) => {
    reference.value = undefined;
    referenceError.value = '';
    const image = data.value;
    if ((inputs.length && firstOutput>=0) || !active() || waiting() || loading.value || !inspector.value || comparing() || !image?.image || (editor.value && editing.value)) return;
    const request = new AbortController();
    cleanup(() => request.abort());
    const signal = request.signal;
    try {
      const location = await cacheNode(host,node);
      if (signal.aborted || !location || !active()) return;
      const result = await requestJson('/astrophoto/v1/node-components/preview','POST',{
        ...previewSnapshot(host,props.bindings),tab:location.tab_id,
        target:{node:location.node_id,...source.value,frame:image.frame,
          mode:view.mode==='none'?'normal':'none',linked:view.linked},
      },signal,null);
      if (signal.aborted || !active() || changed(observed())) return;
      if (!isRecord(result) || !result.image || result.version!==image.version || result.frame!==image.frame) {
        referenceError.value=t('nodePreview.unaligned');
        return;
      }
      reference.value=result as Result;
    } catch (error) {
      if (!signal.aborted) referenceError.value=[t('nodePreview.compare'),node.id,source.value.port,
        failureText(error)].join(' · ');
    }
  });
  function scan() {
    if (crop && active()) {
      model.sync();
      if (!visible() && previous && cropSize.value) {
        const next = observed();
        if (differs(next.upstream,previous.upstream) || differs(next.members,previous.members)) cropSize.value=undefined;
      }
    }
    if (!active() || !visible() || waiting()) {
      if (foreground) stop();
      foreground = false;
      return;
    }
    if (inspector.value && !crop) model.sync();
    const next = observed();
    const resumed = !foreground;
    foreground = true;
    if (!changed(next)) {
      if (resumed && (loading.value || !data.value)) void load();
      return;
    }
    const localChange = differs(next.local, previous?.local);
    const retain = localChange && !differs(next.members, previous?.members) && !differs(next.upstream, previous?.upstream)
      && next.local[1] === previous?.local[1] && next.local[2] === previous?.local[2];
    previous = next;
    stop();
    loading.value = localChange;
    if (!retain) {
      data.value = undefined;
      cropSize.value = undefined;
    }
    syncMembers(next.members);
    if (!retain && !sequenceSource.value) {
      view.frame = undefined;
      candidates.value = [];
    }
    if (!localChange && !missing.value) {
      if (missingPreview(graphInputs(host,props.bindings),props.bindings,String(node.id),source.value,locale.value.startsWith('zh'))) {
        void load();
        return;
      }
      diagnostic.value='';
      candidates.value=[];
      view.frame=view.sequenceFrame=undefined;
      stale = true;
      status.value = t('declaredPreview.stale');
      return;
    }
    stale = false;
    status.value = '';
    if (resumed || missing.value) void load();
    else debounce = window.setTimeout(() => void load(), 200);
  }
  const timer = window.setInterval(scan,150);
  watch(() => cache?.confirmed?.value, () => {
    if (awaitingTab && active() && visible()) void load();
  });
  watch([active,waiting],scan);
  watch(()=>store.activeWorkflow,scan);
  watch(defaultPreviewFactor,scan);
  watch(()=>model.tick.value,scan);
  onUnmounted(()=>{
    stop();
    window.clearInterval(timer);
    previewStatus.get(node)?.delete(viewer.id);
    if (sameTab() && !host.configuringGraph && !store.isBusy) {
      session.views.delete(owner);
    }
  });
  function closeIfHidden() {
    if (!visible()) {
      stop();
      loading.value = false;
      data.value = undefined;
      foreground = false;
    }
  }
  function refresh() {data.value=undefined;void load();}
  function button(label:string,action:()=>void,pressed?:boolean,disabled=false) {
    const aria = label==='◀' ? t('declaredPreview.previous') : label==='▶' ? t('declaredPreview.next') : undefined;
    return <Button size="sm" aria-label={aria} variant={pressed?'primary':'secondary'} aria-pressed={pressed} disabled={disabled}
      {...{type:'button',onClick:action}}>{label}</Button>;
  }
  function chooseFrame(frame:string) {view.frame=frame;refresh();}
  function chooseSource(index:number) {
    if (crop && inspector.value && data.value?.placement) {
      view.source=index;
      return;
    }
    if (sequenceSource.value) view.sequenceFrame=view.frame;
    candidates.value=[];
    view.source=index;
    view.frame=sequenceSource.value ? view.sequenceFrame : undefined;
    selected.index=0;
    refresh();
  }
  function toolbar(suffix:string) {
    const def = props.def;
    const frames = candidates.value;
    const index = frames.findIndex(f=>f.id===view.frame);
    const sources = viewer.sources.map((s,i)=>{
      const fields = s.direction==='input'?[...def.inputs,...def.extra_inputs]:def.outputs;
      const field = fields.find(f=>f.id===s.port);
      return {value:String(i),label:field?.display_name ?? s.port};
    });
    const uid = id+suffix;
    return <div class="ap-view-controls">
      {sources.length===2 ? <div class="ap-node-preview-toolbar" role="group" aria-label={t('declaredPreview.source')}>
        {sources.map((s,i)=>button(s.label,()=>{if (i!==view.source) chooseSource(i);},i===view.source))}
      </div> : sources.length>2 && <div class="ap-declared-field"><label for={uid}>{t('declaredPreview.source')}</label>
        <ComfySingleSelect compact id={uid} label={t('declaredPreview.source')} value={String(view.source)}
          options={sources} onChange={value=>chooseSource(Number(value))}/></div>}
      {suffix==='i' && comparing() && inputs.length>1 && <div class="ap-declared-field">
        <label for={uid+'c'}>{t('declaredPreview.comparison')}</label>
        <ComfySingleSelect compact id={uid+'c'} label={t('declaredPreview.comparison')} value={comparisonPort.value}
          options={inputs} onChange={value=>{comparisonPort.value=value;refresh();}}/>
      </div>}
      {sequenceSource.value && data.value?.file_count!=null && <small role="status">
        {t('declaredPreview.counts',{files:data.value.file_count,images:frames.length})}</small>}
      {sequenceSource.value && (frames.length>1 || (frames.length && index<0)) ? <div class="ap-declared-field">
        <label for={uid+'f'}>{t('nodeComponents.previewFile')}</label>
        <ComfySingleSelect compact id={uid+'f'} label={t('nodeComponents.previewFile')} value={view.frame??''}
          options={frames.map(f=>({value:f.id,label:f.name}))} onChange={chooseFrame}/>
        <div>{button('◀',()=>chooseFrame(frames[index-1].id),undefined,index<=0)}
          {index+1} / {frames.length}
          {button('▶',()=>chooseFrame(frames[index+1].id),undefined,index<0 || index>=frames.length-1)}</div>
      </div> : null}
      {!missing.value && <div class="ap-node-preview-toolbar">
        {['none','normal','strong'].map(mode=>button(t('nodePreview.stretchModes.'+mode),()=>{
          if (view.mode!==mode) {view.mode=mode;refresh();}
        },view.mode===mode))}
        <label class="ap-declared-field">{t('nodePreview.linkChannels')}
          <Switch aria-label={t('nodePreview.linkChannels')} disabled={view.mode==='none'} modelValue={view.linked}
            onUpdate:modelValue={value=>{view.linked=value;refresh();}}/>
        </label>
      </div>}
    </div>;
  }
  if (view.expanded) queueMicrotask(scan);
  return ()=>{
    const response = waiting() ? undefined : data.value;
    const src = response?.image ? 'data:image/png;base64,'+response.image : '';
    const comparison = comparing() || response?.placement ? response?.before : reference.value?.image;
    const before = comparison ? 'data:image/png;base64,'+comparison : undefined;
    const labels = comparing() ? {
      before:inputs.find(input=>input.value===comparisonPort.value)?.label ?? comparisonPort.value,
      after:props.def.outputs.find(f=>f.id===(cropOutput ?? source.value).port)?.display_name ?? source.value.port,
    } : firstOutput>=0 && source.value.direction==='input' ? {
      before:'', after:inputs.find(input=>input.value===source.value.port)?.label ?? source.value.port,
    } : {
      before:t(view.mode==='none'?'nodePreview.stretchModes.normal':'nodePreview.stretchModes.none'),
      after:t('nodePreview.stretchModes.'+view.mode),
    };
    const placement = response?.placement;
    const input = placement ? before : source.value.direction==='input' ? src : undefined;
    const disabled = Boolean(host.canvas?.read_only || host.canvas?.selectOnly ||
      (crop && node.widgets?.find(w=>w.name===crop.id)?.disabled));
    const fields = () => crop && <RectField field={crop} model={model} size={cropSize.value}
      disabled={disabled} draft={draft.value}/>;
    function cropLayer(side:'before'|'after',mode:'side'|'wipe'|'single',zoom:number) {
      if (!crop || !input || !cropSize.value) return;
      const result = side==='after';
      return <RectEditor src={input} size={cropSize.value} zoom={zoom}
        area={model.read(crop.id) as number[]|null} draft={draft.value}
        placement={placement} result={result && !loading.value ? src : undefined}
        editable={!result && !disabled && mode!=='wipe'} mask={result || mode==='single'}
        onDraft={box=>{draft.value=box;}} onCommit={box=>model.write(crop.id,box)}/>;
    }
    const cropSide = source.value.direction==='input' ? 'before' : 'after';
    const field = editor.value;
    const overlay = (fields=false)=>field && response?.image && <GeometryEditor key={field.id} field={field} src={src}
      model={model} selected={selected} size={response.original} fields={fields}/>;
    const comparisonStatus = response?.independent_stretch ? t('declaredPreview.independent')
      : comparing() && src && !before ? t('declaredPreview.pair',{port:comparisonPort.value}) : '';
    const issue = waiting() || (loading.value ? (src ? '' : status.value || t('nodePreview.loading')) : status.value || referenceError.value || comparisonStatus);
    const placeholder = () => {
      const gap=waiting() ? undefined : missing.value;
      const icon=gap?.kind==='input' ? 'icon-[lucide--link-2-off]' : gap?.kind==='selection' ? 'icon-[lucide--list-checks]'
        : gap?.kind==='folder' ? 'icon-[lucide--folder]' : gap ? 'icon-[lucide--image]'
        : loading.value ? 'icon-[lucide--loader-circle] animate-spin' : diagnostic.value ? 'icon-[lucide--triangle-alert]' : 'icon-[lucide--image]';
      return <div class="ap-preview-placeholder text-muted-foreground" role="status">
        <i class={[icon,'size-5']} aria-hidden="true"/>
        <span>{gap ? t('declaredPreview.'+gap.kind) : issue}</span>
        {gap?.kind==='input' && <small>{t('declaredPreview.connect',{ports:gap.ports.join(locale.value.startsWith('zh')?'、':', ')})}</small>}
        {!gap && !waiting() && diagnostic.value && <details><summary>{t('declaredPreview.diagnostics')}</summary>{diagnostic.value}</details>}
      </div>;
    };
    const progress = () => loading.value && src
      ? <div class="ap-preview-progress" role="status">{t('nodePreview.loading')}</div> : null;
    const failures = response?.failures ?? [];
    const partial = failures.length && response ? <details><summary>{t('declaredPreview.partial',
      {ok:response.total-failures.length,total:response.total})}</summary>
      {failures.map(f=><div>{f.filename} · {f.reason}</div>)}</details> : null;
    return <section class="ap-node-preview">
      {fields()}
      <div class="ap-node-preview-toolbar">
        {button((view.expanded?'▾ ':'▸ ')+t('nodePreview.preview'),()=>{
          view.expanded=!view.expanded;
          if (view.expanded) {if (!inspector.value) void load();}
          else closeIfHidden();
        })}
        {view.expanded && button(t('nodePreview.openImage'),()=>{
          inspector.value=true;
          if (!crop && source.value.direction==='input' && firstOutput>=0) chooseSource(firstOutput);
          else if (comparing() || (!data.value && !controller)) void load();
        })}
      </div>
      {view.expanded && <>{toolbar('n')}
        <div class="ap-canvas-preview">
          {src ? (cropLayer(cropSide,'single',1) || overlay() || <img src={src} alt={source.value.port} draggable={false}/>) : placeholder()}
          {progress()}
        </div>
        {overlay(true)}{partial}
      </>}
      {inspector.value && <Inspector title={props.def.display_name}
        preview={{placeholder:src ? undefined : placeholder(),before,after:src,labels,aligned:comparing()?response?.aligned:!!before,width:(placement?.input_dimensions ?? response?.dimensions)?.[0],height:(placement?.input_dimensions ?? response?.dimensions)?.[1]}}
        cropLayer={placement && input ? cropLayer : undefined} cropSide={crop ? cropSide : undefined}
        imageEditor={editing.value?overlay():undefined} status={src ? issue : undefined}
        tools={<>
          {progress()}
          {field && button(t(editing.value?'declaredPreview.view':'declaredPreview.edit'),
          ()=>{editing.value=!editing.value;})}</>}
        parameters={<>{fields()}{toolbar('i')}{props.controls()}{overlay(true)}{partial}</>}
        onReset={model.resetAll}
        onClose={()=>{
          inspector.value=false;
          closeIfHidden();
          if (crop && view.expanded && source.value.direction==='input') {
            stop();
            loading.value=false;
            if (response?.before && placement) {
              data.value={...response, image:response.before, before:undefined, placement:undefined,
                version:placement.input_version, dimensions:placement.input_dimensions, original:placement.input_original};
              previous=observed();
            } else void load();
          }
        }}/>}
    </section>;
  };
},{props:['host','node','def','viewer','bindings','model','controls']});
