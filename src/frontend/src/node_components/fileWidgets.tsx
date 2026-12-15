import { defineComponent, useId, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useIssueNotice } from '@/shared/IssueNotice';
import { ApiError, getJson, isRecord } from '@/api/client';
import { allDocuments } from '@/features/assets/api';
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';
import { nativePicker } from '@/features/storage/nativePicker';
import { app, type ComfyApp } from '@/host/comfy';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { mountSelectionWidget } from './selectionWidget';
import { importSettingsWidget } from './importSettings';
import { subscribeLibraryChanges } from '@/host/libraryChanges';
import { workflowCache } from '@/host/workflowCache';
import { Button } from '@/shared/designSystem';
import Input from '@comfyorg/design-system/input/Input';
import '@/styles/fits-source.css';

const isId = (value: string) => /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(value);
type SourceProps = { source: string; folder: boolean; select: (value: string) => void };

const nameOrder = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

const SourcePicker = defineComponent((props: SourceProps) => {
  const { t } = useI18n();
  const library = ref(isId(props.source));
  const options = ref<{label:string;value:string}[]>([]);
  const uid = useId();
  const path = ref('');
  const status = ref('');
  const picking = ref(false);
  const retry = ref(0);
  const missing = ref(false);
  const selectedError = ref(false);
  const stopChanges = subscribeLibraryChanges(() => { retry.value++; });
  onScopeDispose(stopChanges);
  watch(() => props.source, () => { path.value = ''; });
  watch([() => props.source, retry, () => workflowCache(app)?.storageReady.value], ([source, , ready], _, cleanup) => {
    status.value = '';
    missing.value = false;
    selectedError.value = false;
    if (!ready || !isId(source)) return;
    const controller = new AbortController();
    cleanup(() => controller.abort());
    const endpoint = props.folder
      ? '/astrophoto/v1/storage/collection-folder/' + encodeURIComponent(source)
      : '/astrophoto/v1/assets/' + encodeURIComponent(source) + '/path';
    void getJson(endpoint, controller.signal, 'no-store').then(result => {
      if (!controller.signal.aborted && isRecord(result) && typeof result.path === 'string') path.value = result.path;
    }, error => {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError && error.status === 404) {
        missing.value = true; path.value = ''; status.value = 'fits.unavailableAsset';
      } else selectedError.value = true;
    });
  }, { immediate: true });

  useIssueNotice(() => selectedError.value
    ? { title: t('fits.loadFailed'), retry: () => { retry.value++; } } : undefined);
  useIssueNotice(() => status.value ? { title: t(status.value), kind: 'warning' } : undefined);
  useIssueNotice(() => missing.value ? { title: t('fits.removedAsset'), kind: 'warning' } : undefined);

  watch([library, retry, () => workflowCache(app)?.storageReady.value], async ([enabled, ,ready], _, cleanup)=>{
    if (!enabled || !ready) return;
    const controller = new AbortController();
    cleanup(()=>controller.abort());
    try {
      const rows = await allDocuments(props.folder?'import-groups':'assets',{},controller.signal);
      if (!controller.signal.aborted) {
        options.value = rows.map(row => ({ value: row.id, label: row.name }))
          .sort((a, b) => nameOrder.compare(a.label, b.label));
      }
    } catch {if (!controller.signal.aborted) selectedError.value=true;}
  },{immediate:true});
  watch(()=>props.source,value=>{library.value=isId(value);});
  async function browse() {
    picking.value = true;
    status.value = '';
    try {
      const result = await nativePicker(props.folder ? 'folder' : 'file');
      if (result.path) props.select(result.path);
      else if (result.status === 'busy') status.value = 'fits.pickerBusy';
      else if (result.status !== 'cancelled') status.value = 'fits.pickerFailed';
    } catch { status.value = 'fits.pickerFailed'; }
    finally { picking.value = false; }
  }

  return () => <>
    <div class="ap-node-preview-toolbar">
      <Button variant={library.value?'secondary':'primary'} size="sm" {...{type:'button',onClick:()=>{library.value=false;}}}>{t('fits.localSource')}</Button>
      <Button variant={library.value?'primary':'secondary'} size="sm" {...{type:'button',onClick:()=>{library.value=true;}}}>{t('fits.librarySource')}</Button>
    </div>
    {library.value ? <ComfySingleSelect id={uid} label={t('fits.librarySource')} options={options.value}
      value={props.source} onChange={props.select}/> : <div class="ap-source-path">
      <Input modelValue={isId(props.source) ? path.value : props.source} {...{
        'aria-label': t(props.folder ? 'fits.folderPath' : 'fits.filePath'), placeholder: t(props.folder ? 'fits.folderPath' : 'fits.filePath'),
        title: isId(props.source) ? path.value : props.source, readonly: true }} />
      <Button variant="secondary" size="md" disabled={picking.value} {...{ type: 'button', onClick: browse }}>{t(props.folder ? 'fits.browseFolder' : 'fits.browseFile')}</Button>
    </div>}
  </>;
}, { props: ['source', 'folder', 'select'] });

export function registerFileWidgets(host: ComfyApp) {
  host.registerExtension({
    name: 'AstroPhoto.ScientificNodes',
    getCustomWidgets() {
      type Widgets = Awaited<ReturnType<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['getCustomWidgets']>>>;
      const picker = (folder: boolean): Widgets[string] => (node, name) => {
        const source = ref('');
        const element = document.createElement('div');
        element.className = 'astrophoto-ui ap-fits-source-widget';
        let height = 80;
        const widget = node.addDOMWidget(name, 'astrophoto-source', element, {
          getMinHeight: () => height, getHeight: () => height,
          getValue: () => source.value,
          setValue: value => { source.value = typeof value === 'string' ? value : ''; },
        });
        trackDomWidget(widget);
        const View = defineComponent(() => () => <SourcePicker source={source.value} folder={folder} select={value => {
          if (host.canvas?.read_only || host.canvas?.selectOnly) return;
          widget.value = value;
          node.graph?.change();
        }} />);
        const mount = document.createElement('div');
        element.append(mount);
        const dispose = mountWidget(host, mount, View, {});
        const observer = new ResizeObserver(() => {
          const next = Math.max(80, element.scrollHeight);
          if (next !== height && node.graph) { height = next; node.setSize([node.size[0], node.computeSize()[1]]); }
        });
        observer.observe(element);
        const remove = widget.onRemove;
        widget.onRemove = () => { observer.disconnect(); dispose(); remove?.call(widget); };
        return { widget };
      };
      const geometry: Widgets[string] = (node, name, input) => {
        // ComfyUI wraps list values in __value__ when it builds the execution prompt.
        const widget = node.addWidget('text', name, '', () => {}, {});
        Object.assign(widget, {value: input[1]?.default ?? null});
        widget.hidden = true;
        return { widget };
      };
      return { ASTRO_RECT: geometry, ASTRO_POINTS: geometry, ASTRO_FILE_SOURCE: picker(false), ASTRO_FOLDER_SOURCE: picker(true), ASTRO_IMPORT_CATALOG: importSettingsWidget(host),
        ASTRO_SINGLE_FILE: (node, name) => mountSelectionWidget(host, node, name, true),
        ASTRO_FILE_SELECTION: (node, name) => mountSelectionWidget(host, node, name, false),
        ASTRO_REFERENCE_FILE: (node, name) => mountSelectionWidget(host, node, name, true) };
    },
  });
}
