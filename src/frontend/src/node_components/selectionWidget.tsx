import { defineComponent, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MultiSelect from '@comfyorg/design-system/multi-select/MultiSelect';
import { allCollectionAssets } from '@/features/assets/api';
import { nodeBindings } from './bindings';
import { graphInputs, dependencies, effectiveInput } from './preview/graph';
import { cacheNode, workflowCache } from '@/host/workflowCache';
import { requestJson, isRecord } from '@/api/client';
import { defaultPreviewFactor } from './preview/settings';
import { Button } from '@/shared/designSystem';
import { browseDirectory } from '@/api/storage';
import type { ComfyApp } from '@/host/comfy';
import { sourcePath, sourceWidget } from '@/host/runFileNode';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';

const isId = (value: string) => /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(value);
type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

/** Mount the file selection widget a node declares with `Preview.files(selection=...)`. */
export function mountSelectionWidget(host: ComfyApp, node: Node, name: string, single: boolean) {
    const selection = ref<string[]>([]);
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-file-selection';
    let height = 70;
    const widget = node.addDOMWidget(name, 'astrophoto-file-selection', element, {
      getMinHeight: () => height, getHeight: () => height,
      getValue: () => single ? (selection.value[0] ?? '') : JSON.stringify(selection.value),
      setValue: value => {
        if (single) { selection.value = typeof value === 'string' && value ? [value] : []; return; }
        try { const parsed: unknown = JSON.parse(String(value)); selection.value = Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === 'string') : []; }
        catch { selection.value = []; }
      },
    });
    trackDomWidget(widget);
    const reconcileRequest = ref(0);
    const mount = document.createElement('div');
    element.append(mount);
    const View = defineComponent(() => {
      const { t } = useI18n();
      const loading = ref(false), error = ref(''), query = ref('');
      const files = ref<string[]>([]);
      let request: AbortController | undefined;
      let previous: unknown[] = [];
      let port: string | undefined;
      let awaitingTab = false;
      const cache = workflowCache(host);
      const same = (a:unknown[],b:unknown[]) => a.length===b.length && a.every((v,i)=>v===b[i]);
      const matches = () => files.value.filter(file => file.toLocaleLowerCase().includes(query.value.toLocaleLowerCase()));
      const missing = () => {
        const available = new Set(files.value);
        return selection.value.filter(member=>!available.has(member));
      };
      function changeRange(range:string[], invert=false) {
        if (loading.value || error.value) return;
        const scope = new Set(range);
        const chosen = new Set(selection.value);
        update([...selection.value.filter(name=>!scope.has(name)), ...range.filter(name=>!invert || !chosen.has(name))]);
      }
      async function show() {
        files.value = [];
        loading.value = true; error.value = '';
        request?.abort();
        const controller = request = new AbortController();
        try {
          const bindings = await nodeBindings(host);
          const binding = bindings.get(node.comfyClass ?? '');
          if (binding?.mode === 'declared') {
            if (controller.signal.aborted) return;
            port = binding.definition.parameters.find(p => p.id === name)?.relative_to?.port;
            if (!port) return;
            previous = dependencies(node,port);
            const slot = node.inputs?.findIndex(input=>input.name===port) ?? -1;
            if (slot>=0 && !effectiveInput(node,slot)) {error.value=t('declaredPreview.disconnected',{port});return;}
            const location = await cacheNode(host,node);
            if (controller.signal.aborted) return;
            awaitingTab = !location;
            if (!location) {error.value=t('declaredPreview.notReady');return;}
            const observed = dependencies(node,port);
            const result = await requestJson('/astrophoto/v1/node-components/preview','POST',{
              tab:location.tab_id,graph:graphInputs(host,bindings),binning:defaultPreviewFactor.value,
              target:{node:location.node_id,direction:'input',port,members_only:true},
            },controller.signal,null);
            if (controller.signal.aborted) return;
            const current = dependencies(node,port);
            if (current.length !== observed.length || current.some((v,i)=>v!==observed[i])) {void show();return;}
            if (!isRecord(result) || !Array.isArray(result.frames)) throw new Error('Invalid member list');
            files.value = result.frames.map(item=>item.name);
            return;
          }
          // The source is the node's connected path input; never rely on input order.
          const index = node.inputs?.findIndex(input => input.name !== name && /PATH/.test(String(input.type))) ?? -1;
          if (index < 0 || controller.signal.aborted) return;
          const upstream = node.getInputNode(index);
          const link = node.getInputLink(index);
          if (!upstream || !link) throw new Error('missing');
          const source = sourceWidget(upstream)?.value;
          if (typeof source === 'string' && isId(source)) {
            const rows = await allCollectionAssets(source, controller.signal);
            if (!controller.signal.aborted) { files.value = rows.map(file => file.name); }
            return;
          }
          const path = await sourcePath(host, upstream, 'FOLDER_PATH', link.origin_slot, controller.signal);
          const directory = await browseDirectory(path, true, controller.signal);
          if (!controller.signal.aborted) { files.value = directory.files.map(file => file.name); }
        } catch (cause) {
          if (!controller.signal.aborted) error.value = [t('fits.extractUnavailable'),cause instanceof Error ? cause.message : String(cause)].join(' · ');
        }
        finally {
          if (request === controller) {
            request = undefined;
            loading.value = false;
          }
        }
      }
      function update(names: string[]) {
        if (port && !same(previous,dependencies(node,port))) {void show();return;}
        if (loading.value || host.canvas?.read_only || host.canvas?.selectOnly) return;
        error.value = '';
        selection.value = names;
        widget.value = single ? (names[0] ?? '') : JSON.stringify(names); node.graph?.change();
      }
      watch(()=>cache?.confirmed?.value,()=>{if (awaitingTab && !loading.value) void show();});
      watch([reconcileRequest, () => cache?.generation.value], () => { void show(); }, { immediate: true });
      const timer = window.setInterval(()=>{
        if (!port || document.hidden || host.configuringGraph) return;
        if (!same(previous, dependencies(node,port))) void show();
      }, 200);
      onScopeDispose(() => {
        request?.abort();
        window.clearInterval(timer);
      });
      return () => <>
        <div>
          {single ? <ComfySingleSelect disabled={loading.value || !!error.value} id={`reference-${node.id}`} label={t('fits.referenceFile')} value={selection.value[0] ?? ''}
            searchLabel={t('fits.extractSearch')} emptyText={t('fits.emptyFolder')}
            options={[{ value: '', label: '—' }, ...files.value.map(file => ({ value: file, label: file }))]}
            onChange={value => update(value ? [value] : [])} /> : <MultiSelect disabled={loading.value || !!error.value} class="ap-comfy-select ap-native-button ap-file-select-trigger" accessibleLabel={t('fits.extractSelect')}
            label={t('fits.extractSelect')} emptyText={loading.value ? t('fits.loadingAssets') : (error.value || t('fits.emptyFolder'))}
            options={matches()
              .map(file => ({ value: file, name: file }))}
            modelValue={selection.value.map(file => ({ value: file, name: file }))}
            showSearchBox searchLabel={t('fits.extractSearch')} searchPlaceholder={t('fits.extractSearch')}
            showClearButton clearAllLabel={t('fits.extractClear')} showSelectedCount
            formatSelectedCount={(count: number) => t('fits.extractCount', { count })}
            searchQuery={query.value} listMaxHeight="240px"
            v-slots={{ value: () => <span>{t('fits.extractSelect')}</span> }}
            {...{ 'onUpdate:searchQuery': (value: string) => { query.value = value; },
              'onUpdate:modelValue': (items: { value: string; name: string }[]) => update(items.map(item => item.value)) }} />}
        </div>
        {loading.value ? <small role="status">{t('fits.loadingAssets')}</small> : error.value ?
          <div role="status">{error.value} <Button size="sm" {...{type:'button',onClick:()=>void show()}}>{t('declaredPreview.retryList')}</Button></div> :
          <>
            {!files.value.length && <small role="status">{t('fits.emptyFolder')}</small>}
            {missing().length>0 && <small role="status">{t('fits.extractMissing',{files:missing().join(', ')})}</small>}
            {!single && <>
              <small role="status">{selection.value.length} / {files.value.length}
                {query.value && t('declaredPreview.matches',{count:matches().length,selected:matches().filter(n=>selection.value.includes(n)).length})}</small>
              <div class="ap-node-preview-toolbar">
                {query.value && <>
                  <Button size="sm" disabled={!matches().length} {...{type:'button',onClick:()=>changeRange(matches())}}>{t('declaredPreview.selectMatches')}</Button>
                  <Button size="sm" disabled={!matches().length} {...{type:'button',onClick:()=>changeRange(matches(),true)}}>{t('declaredPreview.invertMatches')}</Button>
                </>}
                <Button size="sm" variant="secondary" {...{type:'button',onClick:()=>changeRange(files.value)}}>{t(query.value?'declaredPreview.selectFolder':'fits.extractAll')}</Button>
                <Button size="sm" variant="secondary" {...{type:'button',onClick:()=>changeRange(files.value,true)}}>{t(query.value?'declaredPreview.invertFolder':'fits.extractInvert')}</Button>
                <Button size="sm" variant="secondary" {...{type:'button',onClick:()=>update([])}}>{t('fits.extractClear')}</Button>
              </div>
            </>}
          </>}
      </>;
    });
    const dispose = mountWidget(host, mount, View, {});
    const observer = new ResizeObserver(() => {
      const next = Math.max(70, element.scrollHeight);
      if (next !== height && node.graph) { height = next; node.setSize([node.size[0], node.computeSize()[1]]); }
    });
    observer.observe(element);
    const remove = widget.onRemove;
    widget.onRemove = () => {
      host.api.removeEventListener('executed', executed);
      observer.disconnect(); dispose(); remove?.call(widget);
    };

  // A source execution can change directory contents without changing its path.
  const executed = (event: CustomEvent) => {
    const id = host.extensionManager.workflow.executionIdToCurrentId(String(event.detail?.node));
    if (id === undefined) return;
    if ((node.inputs ?? []).some((_, index) => String(node.getInputNode(index)?.id) === id)) reconcileRequest.value++;
  };
  host.api.addEventListener('executed', executed);
  const configured = node.onConfigure;
  node.onConfigure = function (data) {
    configured?.call(this, data);
    reconcileRequest.value++;
  };
  return { widget };
}
