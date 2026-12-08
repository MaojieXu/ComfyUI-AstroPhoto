import { defineComponent, onScopeDispose, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useIssueNotice } from '@/shared/IssueNotice';
import { allCollectionAssets, allDocuments } from '@/features/assets/api';
import { ApiError, getJson, isRecord } from '@/api/client';
import { nativePicker } from '@/features/storage/nativePicker';
import { browseDirectory } from '@/api/storage';
import type { ComfyApp } from '@/host/comfy';
import { sourcePath, sourceWidget } from '@/host/runFileNode';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { nodeBindings } from './bindings';
import { subscribeLibraryChanges } from '@/host/libraryChanges';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import MultiSelect from '@comfyorg/design-system/multi-select/MultiSelect';
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';
import '@/styles/fits-source.css';

const isId = (value: string) => /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(value);
type SourceProps = { source: string; folder: boolean; select: (value: string) => void };

const SourcePicker = defineComponent((props: SourceProps) => {
  const { t } = useI18n();
  const sourceId = useId();
  const choices = shallowRef<{ id: string; name: string }[]>([]);
  const path = ref('');
  const status = ref('');
  const picking = ref(false);
  const retry = ref(0);
  const loading = ref(true);
  const loadError = ref(false);
  const selectedName = ref('');
  const missing = ref(false);
  const selectedError = ref(false);
  const stopChanges = subscribeLibraryChanges(() => { retry.value++; });
  onScopeDispose(stopChanges);
  watch([() => props.folder, retry], ([folder], _, cleanup) => {
    if (!folder) return;
    const controller = new AbortController();
    cleanup(() => controller.abort());
    loading.value = true;
    loadError.value = false;
    void allDocuments('import-groups', {}, controller.signal)
      .then(rows => { if (!controller.signal.aborted) choices.value = rows; }, () => {
        if (!controller.signal.aborted) loadError.value = true;
      }).finally(() => { if (!controller.signal.aborted) loading.value = false; });
  }, { immediate: true });
  watch(() => props.source, () => { selectedName.value = ''; path.value = ''; });
  watch([() => props.source, retry], ([source], _, cleanup) => {
    status.value = '';
    missing.value = false;
    selectedError.value = false;
    if (!isId(source)) return;
    const controller = new AbortController();
    cleanup(() => controller.abort());
    const endpoint = props.folder ? '/astrophoto/v1/catalog/subframe_collection/' : '/astrophoto/v1/library/assets/';
    void getJson(endpoint + encodeURIComponent(source), controller.signal, 'no-store').then(result => {
      if (!controller.signal.aborted && isRecord(result) && typeof result.name === 'string') selectedName.value = result.name;
    }, error => {
      if (!controller.signal.aborted) {
        if (error instanceof ApiError && error.status === 404) { missing.value = true; path.value = ''; }
        else selectedError.value = true;
      }
    });
    if (!props.folder) void getJson('/astrophoto/v1/assets/' + encodeURIComponent(source) + '/path', controller.signal, 'no-store')
      .then(result => {
        if (!controller.signal.aborted && isRecord(result) && typeof result.path === 'string') path.value = result.path;
      }, error => {
        if (!controller.signal.aborted) {
          if (error instanceof ApiError && error.status === 404) { path.value = ''; status.value = 'fits.unavailableAsset'; }
          else selectedError.value = true;
        }
      });
  }, { immediate: true });

  useIssueNotice(() => loadError.value || selectedError.value
    ? { title: t('fits.loadFailed'), retry: () => { retry.value++; } } : undefined);
  useIssueNotice(() => status.value ? { title: t(status.value), kind: 'warning' } : undefined);
  useIssueNotice(() => missing.value ? { title: t('fits.removedAsset'), kind: 'warning' } : undefined);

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
    {props.folder && <><ComfySingleSelect id={sourceId} label={t('fits.groupAsset')}
      value={isId(props.source) ? props.source : ''} onChange={props.select}
      options={[
        { value: '', label: t('fits.groupAsset') },
        ...(isId(props.source) && !choices.value.some(row => row.id === props.source)
          ? [{ value: props.source, label: selectedName.value || t('fits.unavailableAsset') }] : []),
        ...choices.value.map(row => ({ value: row.id, label: row.name })),
      ]} />
    {loading.value && <small role="status">{t('fits.loadingAssets')}</small>}
    {!loading.value && !loadError.value && choices.value.length === 0 &&
      <small>{t('fits.noGroups')}</small>}
    </>}
    <div class="ap-source-path">
      {!(props.folder && isId(props.source)) && <Input class="ap-native-input" modelValue={isId(props.source) ? path.value : props.source} {...{
        'aria-label': t(props.folder ? 'fits.folderPath' : 'fits.filePath'), placeholder: t(props.folder ? 'fits.folderPath' : 'fits.filePath'),
        title: isId(props.source) ? path.value : props.source, readonly: true }} />}
      <Button class="ap-native-button" variant="secondary" size="md" disabled={picking.value} {...{ type: 'button', onClick: browse }}>{t(props.folder ? 'fits.browseFolder' : 'fits.browseFile')}</Button>
    </div>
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
        const dispose = mountWidget(host, element, View, {});
        const observer = new ResizeObserver(() => {
          const next = Math.max(80, element.scrollHeight);
          if (next !== height && node.graph) { height = next; node.setSize([node.size[0], node.computeSize()[1]]); }
        });
        observer.observe(element);
        const remove = widget.onRemove;
        widget.onRemove = () => { observer.disconnect(); dispose(); remove?.call(widget); };
        return { widget };
      };
      const fileSelection = (single: boolean): Widgets[string] => (node, name) => {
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
        const View = defineComponent(() => {
          const { t } = useI18n();
          const loading = ref(false), error = ref(''), query = ref('');
          const files = ref<string[]>([]);
          let request: AbortController | undefined;
          async function show() {
            if (loading.value) return;
            loading.value = true; error.value = '';
            request?.abort();
            const controller = request = new AbortController();
            try {
              const config = single || !node.comfyClass ? undefined : (await nodeBindings(host)).get(node.comfyClass);
              const port = config?.mode === 'files' && config.selection === name ? config.port : null;
              const index = port ? node.inputs?.findIndex(input => input.name === port) ?? -1 : 0;
              if (index < 0 || controller.signal.aborted) return;
              const upstream = node.getInputNode(index);
              const link = node.getInputLink(index);
              if (!upstream || !link) throw new Error('missing');
              const source = sourceWidget(upstream)?.value;
              if (typeof source === 'string' && isId(source)) {
                const rows = await allCollectionAssets(source, controller.signal);
                if (!controller.signal.aborted) files.value = rows.map(file => file.name);
                return;
              }
              const path = await sourcePath(host, upstream, 'FOLDER_PATH', link.origin_slot, controller.signal);
              const directory = await browseDirectory(path, true, controller.signal);
              if (!controller.signal.aborted) files.value = directory.files.map(file => file.name);
            } catch { if (!controller.signal.aborted) { files.value = []; error.value = t('fits.extractUnavailable'); } }
            finally { if (request === controller) { request = undefined; loading.value = false; } }
          }
          function update(names: string[]) {
            if (host.canvas?.read_only || host.canvas?.selectOnly) return;
            selection.value = names;
            widget.value = single ? (names[0] ?? '') : JSON.stringify(names); node.graph?.change();
          }
          const loadOnPointer = () => { void show(); };
          const loadOnKey = (event: KeyboardEvent) => {
            if (event.key === 'Enter' || event.key === ' ') void show();
          };
          element.addEventListener('pointerdown', loadOnPointer, true);
          element.addEventListener('keydown', loadOnKey, true);
          onScopeDispose(() => {
            request?.abort();
            element.removeEventListener('pointerdown', loadOnPointer, true);
            element.removeEventListener('keydown', loadOnKey, true);
          });
          return () => <>
            <div>
              {single ? <ComfySingleSelect id={`reference-${node.id}`} label={t('fits.referenceFile')} value={selection.value[0] ?? ''}
                options={[{ value: '', label: '—' }, ...files.value.map(file => ({ value: file, label: file }))]}
                onChange={value => update(value ? [value] : [])} /> : <MultiSelect class="ap-comfy-select ap-native-button ap-file-select-trigger" accessibleLabel={t('fits.extractSelect')}
                label={t('fits.extractSelect')} emptyText={loading.value ? t('fits.loadingAssets') : (error.value || t('fits.emptyFolder'))}
                options={files.value.filter(file => file.toLocaleLowerCase().includes(query.value.toLocaleLowerCase()))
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
            {error.value && <small role="status">{error.value}</small>}
          </>;
        });
        const dispose = mountWidget(host, element, View, {});
        const observer = new ResizeObserver(() => {
          const next = Math.max(70, element.scrollHeight);
          if (next !== height && node.graph) { height = next; node.setSize([node.size[0], node.computeSize()[1]]); }
        });
        observer.observe(element);
        const remove = widget.onRemove;
        widget.onRemove = () => { observer.disconnect(); dispose(); remove?.call(widget); };
        return { widget };
      };
      return { ASTRO_FILE_SOURCE: picker(false), ASTRO_FOLDER_SOURCE: picker(true), ASTRO_FILE_SELECTION: fileSelection(false), ASTRO_REFERENCE_FILE: fileSelection(true) };
    },
  });
}
