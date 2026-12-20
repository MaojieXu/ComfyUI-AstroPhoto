import { effectiveInput } from './preview/graph';
import { computed, defineComponent, nextTick, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { Button } from '@/shared/designSystem';
import Dialog from '@comfyorg/design-system/dialog/Dialog';
import DialogContent from '@comfyorg/design-system/dialog/DialogContent';
import DialogOverlay from '@comfyorg/design-system/dialog/DialogOverlay';
import DialogPortal from '@comfyorg/design-system/dialog/DialogPortal';
import DialogHeader from '@comfyorg/design-system/dialog/DialogHeader';
import DialogTitle from '@comfyorg/design-system/dialog/DialogTitle';
import type { DOMWidget } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { isManagedSource, sourcePath, sourceWidget } from '@/host/runFileNode';
import { storageSession } from '@/features/storage/storageSession';
import { workflowImports } from '@/host/importReceipts';
import { taskReceipts, trackImport, taskPollError, missingReceipts } from '@/features/tasks/taskState';
import { fetchReceipt, isPartialReceipt } from '@/api/storage';
import { showDetails } from '@/host/dialog';
import { isRecord } from '@/api/client';
import { BackButton } from '@/shared/BackButton';
import ImportForm from '@/features/assets/ImportForm.vue';
import { missingImportField, catalogFromForm, emptyForm, importKinds, type ImportForm as ImportFormState, type ImportKind } from '@/features/assets/importForm';
import './importSettings.css';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
type Source = { folder: boolean; name: string; path: string };
type Settings = { catalog: Record<string, unknown>; project?: { project_id: string; parent_path: string } };
type Apply = (value?: Settings) => void;

const EMPTY: Settings = { catalog: { kind: 'image_result', name: '' } };
const resultKinds: ImportKind[] = ['master_frame', 'image_result'];

function importKind(catalog: Settings['catalog']): ImportKind {
  const kind = catalog.asset_type ?? catalog.kind;
  return importKinds.find(option => option === kind) ?? 'image_result';
}

/** The import form a saved widget value describes. */
function formFromSettings(settings: Settings): ImportFormState {
  const catalog = settings.catalog;
  const text = (key: string) => typeof catalog[key] === 'string' ? catalog[key] as string : '';
  const form = emptyForm(importKind(catalog));
  Object.assign(form, {
    name: text('name'), notes: text('notes'), projectId: settings.project?.project_id ?? '',
    frameType: text('frame_type') || 'unknown', masterType: text('master_type') || 'unknown',
    calibrationState: text('calibration_state') || 'unknown',
    cameraId: text('camera_id'),
    trainId: text('equipment_train_id'),
    filter: text('filter_state') === 'selected' ? text('filter_id') : text('filter_state') || 'unknown',
    masterIds: Array.isArray(catalog.master_ids) ? catalog.master_ids.filter((id): id is string => typeof id === 'string') : [],
  });
  for (const key of ['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c', 'binning', 'readout_mode']) {
    const value = catalog[key];
    if (typeof value === 'string' || typeof value === 'number') {
      form.parameters[key] = value;
      if (key === 'binning') form.binningConfirmed = true;
    }
  }
  return form;
}

function readSettings(value: unknown): Settings {
  if (typeof value !== 'string' || !value) return EMPTY;
  try {
    const parsed: unknown = JSON.parse(value);
    if (isRecord(parsed) && isRecord(parsed.catalog)) return parsed as Settings;
  } catch { /* A hand-edited value falls back to an empty form. */ }
  return EMPTY;
}

function portName(node: Node, widget: string) {
  const index = node.inputs?.findIndex(input => input.name !== widget && /PATH/.test(String(input.type))) ?? -1;
  return index;
}

/** Path row, import summary and the import settings dialog of a collect node. */
const ImportSettings = defineComponent((props: { host: ComfyApp; node: Node; widget: string; loaded: Ref<number>; read: () => string }) => {
  const { t } = useI18n();
  const folder = props.node.inputs?.some(port=>port.type==='FOLDER_PATH') ?? false;
  const read = () => {
    const saved = readSettings(props.read());
    return folder && saved.catalog.kind!=='subframe_collection'
      ? {catalog:{kind:'subframe_collection',name:''}} : saved;
  };
  const settings = ref<Settings>(read());
  const storage = storageSession(props.host);
  const workflow = props.host.extensionManager.workflow;
  const key = ref(String(props.node.id));
  const added = props.node.onAdded;
  props.node.onAdded = function (graph) {
    added?.call(this, graph);
    key.value = String(this.id);
  };
  const result = computed(() => {
    const owner = workflow.activeWorkflow;
    return owner && workflowImports(owner).get(key.value);
  });
  const operation = computed(() => result.value?.status === 'submitted' ? result.value.operation : '');
  const submission = computed(() => result.value?.status);
  const receipt = computed(()=>taskReceipts.value.find(r=>r.operation_id===operation.value));
  const lookup = new AbortController();
  onScopeDispose(() => lookup.abort());
  async function details() {
    const id=operation.value;
    try {
      const job=await fetchReceipt({kind:'import',operation_id:id,phase:'queued'},lookup.signal);
      if (lookup.signal.aborted || operation.value !== id) return;
      trackImport(id, job);
      showDetails(t('taskPanel.import'),[id,t('storage.phases.'+(isPartialReceipt(job)?'partial':job.phase),job.phase),
        job.error?.code??'',t('taskPanel.count',{processed:job.receipt.processed??0,total:job.receipt.total??0})]);
    } catch (cause) {
      if (!lookup.signal.aborted && operation.value === id) showDetails(t('taskPanel.unconfirmed'),[id,t('taskPanel.loadFailed'),String(cause)]);
    }
  }
  const reading = ref(true);
  const failure = ref(false);
  const open = ref(false);
  const source = shallowRef<Source>();
  const revision = ref(0);

  const hook = props.node.onConnectionsChange;
  const connections = function (this: Node, ...args: unknown[]) {
    (hook as ((...rest: unknown[]) => void) | undefined)?.apply(this, args);
    revision.value++;
  };
  props.node.onConnectionsChange = connections;
  onScopeDispose(() => { if (props.node.onConnectionsChange === connections) props.node.onConnectionsChange = hook; });

  watch(() => props.loaded.value, () => { settings.value = read(); });

  let previous = effectiveInput(props.node,portName(props.node,props.widget));
  const timer = window.setInterval(()=>{
    const current = effectiveInput(props.node,portName(props.node,props.widget));
    if (previous?.parent!==current?.parent || previous?.edge.origin_slot!==current?.edge.origin_slot) revision.value++;
    previous = current;
  },200);
  onScopeDispose(()=>window.clearInterval(timer));
  watch(() => {
    const index = portName(props.node, props.widget);
    const upstream = effectiveInput(props.node,index)?.parent;
    // The source DOM widget reads a Vue ref. A new file does not change the link.
    const value = upstream && sourceWidget(upstream)?.value;
    const managed = typeof value === 'string' && isManagedSource(value);
    const paused = managed && (!storage?.ready.value || !storage.foreground.value);
    return [revision.value, paused, value] as const;
  }, ([, paused], _old, cleanup) => {
    if (paused) {
      source.value = undefined;
      reading.value = true;
      failure.value = false;
      return;
    }
    const controller = new AbortController();
    cleanup(() => controller.abort());
    reading.value = true;
    failure.value = false;
    source.value = undefined;
    void (async () => {
      const index = portName(props.node, props.widget);
      const {edge:link,parent:upstream} = effectiveInput(props.node,index) ?? {};
      if (!link || !upstream) return;
      const type = String(upstream.outputs?.[link.origin_slot]?.type ?? props.node.inputs?.[index]?.type ?? '');
      if (!upstream.widgets?.some(w=>w.type==='astrophoto-source')) {
        source.value = { folder, name: upstream.title, path: upstream.title };
        return;
      }
      const path = await sourcePath(props.host, upstream, type, link.origin_slot, controller.signal);
      if (controller.signal.aborted) return;
      source.value = { folder: type.includes('FOLDER_PATH'), name: path.split(/[\\/]/).filter(Boolean).pop() || path, path };
    })().catch(() => { if (!controller.signal.aborted) failure.value = true; })
      .finally(() => { if (!controller.signal.aborted) reading.value = false; });
  }, { immediate: true });

  const summary = computed(() => {
    const catalog = settings.value.catalog;
    const kind = importKind(catalog);
    return { missing:missingImportField(catalog), type: t('assetLibrary.importTypes.' + kind), name: typeof catalog.name === 'string' ? catalog.name : '' };
  });

  function apply(next?: Settings) {
    open.value = false;
    if (!next || props.host.canvas?.read_only || props.host.canvas?.selectOnly) return;
    settings.value = next;
    const widget = props.node.widgets?.find(item => item.name === props.widget);
    if (!widget) return;
    widget.value = JSON.stringify(next);
    props.node.graph?.change();
  }

  const counts = computed(() => {
    const row = receipt.value?.receipt;
    return typeof row?.total === 'number' && typeof row.processed === 'number'
      ? t('taskPanel.count', {processed: row.processed, total: row.total}) : '';
  });
  return () => <>
    <div class="ap-import-source">
      {reading.value
        ? <span role="status">{t('nodeImport.reading')}</span>
        : source.value
          ? <span class="ap-import-source-line" title={source.value.path}>
              <i class={source.value.folder ? 'icon-[lucide--folder] size-4' : 'icon-[lucide--image] size-4'} aria-hidden="true" />
              <span class="ap-import-source-name">{source.value.name}</span>
            </span>
          : <span class="ap-import-source-line">{failure.value ? t('nodeImport.unreadable') : t('nodeImport.empty')}</span>}
    </div>
    <div class="ap-import-summary">
      <span class="ap-import-summary-text">
        <span class="ap-import-summary-type">{summary.value.type}</span>
        <span class="ap-import-summary-name">{summary.value.name || t('nodeImport.summaryEmpty')}</span>
      </span>
      <Button variant="secondary" size="sm" {...{ type: 'button', onClick: () => { open.value = true; } }}>{t('nodeImport.edit')}</Button>
    </div>
    {summary.value.missing && <small class="ap-import-warning" role="status">{t('declaredPreview.requiredField',{field:t(summary.value.missing)})}</small>}
    {submission.value === 'pending' && <small role="status">{t('storage.phases.preparing')}</small>}
    {submission.value === 'unconfirmed' && <small role="status">{t('taskPanel.unconfirmed')}</small>}
    {operation.value && <Button size="sm" variant="secondary" {...{type:'button',onClick:details}}>
      {t('taskPanel.details')} · IMP-{operation.value.replaceAll('-','').slice(0,8).toUpperCase()} · {receipt.value ? t('storage.phases.'+(isPartialReceipt(receipt.value)?'partial':receipt.value.phase)) : t('nodeImport.submitted')}
    </Button>}
    {counts.value && <small role="status">{counts.value}</small>}
    {operation.value && (missingReceipts.value.has(operation.value) || taskPollError.value && !['completed','failed','cancelled'].includes(receipt.value?.phase ?? '')) &&
      <small role="status">{[t('taskPanel.unconfirmed'),taskPollError.value?.code,taskPollError.value?.requestId].filter(Boolean).join(' · ')}</small>}
    {open.value && <SettingsDialog form={formFromSettings(settings.value)} onClose={(next?: Settings) => apply(next)} />}
  </>;
}, { props: ['host', 'node', 'widget', 'loaded', 'read'] });

/** Choose an import type or edit the shared asset form. */
const SettingsDialog = defineComponent((props: { form: ImportFormState; onClose: Apply }) => {
  const { t } = useI18n();
  const form = ref<ImportFormState>(props.form);
  const folder = props.form.kind==='subframe_collection';
  const choosing = ref(!folder && (!props.form.name.trim() || !resultKinds.includes(props.form.kind)));
  const heading = ref<HTMLElement>();
  const body = ref<HTMLElement>();

  function showStep(chooseType: boolean) {
    choosing.value = chooseType;
    void nextTick(() => {
      if (body.value) body.value.scrollTop = 0;
      heading.value?.focus();
    });
  }

  const apply = () => props.onClose(form.value.projectId
    ? { catalog: catalogFromForm(form.value), project: { project_id: form.value.projectId, parent_path: '/' } }
    : { catalog: catalogFromForm(form.value) });
  return () => (
    <Dialog open {...{ 'onUpdate:open': (value: boolean) => { if (!value) props.onClose(); } }}>
      <DialogPortal><DialogOverlay /><DialogContent aria-describedby={undefined}>
        <div class="astrophoto-ui ap-import-dialog">
          <DialogHeader class="ap-import-dialog-header">
            {!folder && !choosing.value && <BackButton onBack={() => showStep(true)} />}
            <DialogTitle><span ref={heading} tabindex={-1}>
              {choosing.value ? t('nodeImport.title') : t('assetLibrary.importTypes.' + form.value.kind)}
            </span></DialogTitle>
          </DialogHeader>
          <div class="ap-import-dialog-body" ref={body}>
            {choosing.value
              ? <div class="ap-import-kinds">
                  {resultKinds.map(kind => <Button key={kind} class="ap-import-kind" variant="secondary" size="md"
                    {...{ type: 'button', onClick: () => {
                      if (kind !== form.value.kind) form.value = emptyForm(kind);
                      showStep(false);
                    } }}>
                    <span class="ap-import-kind-text">
                      <span>{t('assetLibrary.importTypes.' + kind)}</span>
                      <small class="ap-import-kind-description">{t('assetLibrary.importTypeDescriptions.' + kind)}</small>
                    </span>
                  </Button>)}
                </div>
              : <ImportForm form={form.value} />}
          </div>
          {!choosing.value && missingImportField(catalogFromForm(form.value)) &&
            <small role="status">{t('declaredPreview.requiredField',{field:t(missingImportField(catalogFromForm(form.value))!)})}</small>}
          <div class="ap-import-actions">
            <Button variant="secondary" size="md" {...{ type: 'button', onClick: () => props.onClose() }}>{t('nodeImport.cancel')}</Button>
            {!choosing.value && <Button variant="primary" size="md"
              {...{ type: 'button', onClick: apply }}>{t('nodeImport.apply')}</Button>}
          </div>
        </div>
      </DialogContent></DialogPortal>
    </Dialog>
  );
}, { props: ['form', 'onClose'] });

/** Register the collect node's import settings widget. */
export function importSettingsWidget(host: ComfyApp) {
  return (node: Node, name: string) => {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui ap-import-settings';
    let height = 68;
    const loaded = ref(0);
    // The widget value lives here: assigning it back inside setValue recurses through the host's DOM widget proxy.
    const current = ref(JSON.stringify(EMPTY));
    const widget: DOMWidget<HTMLElement, string> = node.addDOMWidget(name, 'astrophoto-import-settings', element, {
      getMinHeight: () => height, getHeight: () => height,
      getValue: () => current.value,
      setValue: value => {
        current.value = typeof value === 'string' ? value : JSON.stringify(value);
        loaded.value++;
      },
    });
    trackDomWidget(widget);
    const mount = document.createElement('div');
    element.append(mount);
    const dispose = mountWidget(host, mount, ImportSettings, { host, node, widget: name, loaded, read: () => current.value });
    const observer = new ResizeObserver(() => {
      const next = Math.max(68, element.scrollHeight);
      if (next !== height && node.graph) { height = next; node.setSize([node.size[0], node.computeSize()[1]]); }
    });
    observer.observe(element);
    const remove = widget.onRemove;
    widget.onRemove = () => { observer.disconnect(); dispose(); remove?.call(widget); };
    return { widget };
  };
}
