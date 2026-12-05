import { defineComponent, onScopeDispose, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { allCollectionAssets, allDocuments } from '../features/assets/api';
import { ApiError, getJson, isRecord } from '../api/client';
import { nativePicker } from '../features/storage/nativePicker';
import { browseDirectory } from '../api/storage';
import type { ComfyApp } from './comfy';
import { notifyHost } from './notify';
import { runFileNode, sourcePath } from './runFileNode';
import { attachNodeResultScope } from './nodeResultScope';
import { mountWidget } from './mountWidget';
import { trackDomWidget } from './domWidgetMounts';
import { watchLocale } from './locale';
import en from '../i18n/locales/en/sidebar.json';
import zh from '../i18n/locales/zh/sidebar.json';
import { subscribeLibraryChanges } from './libraryChanges';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import MultiSelect from '@comfyorg/design-system/multi-select/MultiSelect';
import { ComfySingleSelect } from '../shared/ComfySingleSelect';
import { DetailAccordion } from '../features/library/components/DetailAccordion';
import '../styles/fits-source.css';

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
  const folderFiles = ref<string[]>([]);
  const folderFilesLoading = ref(false);
  const folderFilesError = ref(false);
  const stopChanges = subscribeLibraryChanges(() => { retry.value++; });
  onScopeDispose(stopChanges);
  watch([() => props.folder, retry], ([folder], _, cleanup) => {
    const controller = new AbortController();
    cleanup(() => controller.abort());
    loading.value = true;
    loadError.value = false;
    void allDocuments(folder ? 'import-groups' : 'assets', folder ? {} : { import_group_id: 'ungrouped' }, controller.signal)
      .then(rows => { if (!controller.signal.aborted) choices.value = rows; }, () => {
        if (!controller.signal.aborted) loadError.value = true;
      }).finally(() => { if (!controller.signal.aborted) loading.value = false; });
  }, { immediate: true });
  watch(() => props.source, () => { selectedName.value = ''; path.value = ''; });
  watch([() => props.folder, () => props.source, retry], ([folder, source], _, cleanup) => {
    folderFiles.value = [];
    folderFilesError.value = false;
    folderFilesLoading.value = false;
    if (!folder || !source) return;
    const controller = new AbortController();
    cleanup(() => controller.abort());
    folderFilesLoading.value = true;
    async function load() {
      if (!isId(source)) return (await browseDirectory(source, true, controller.signal)).files.map(file => file.name);
      return (await allCollectionAssets(source, controller.signal)).map(file => file.name);
    }
    void load().then(names => { if (!controller.signal.aborted) folderFiles.value = names; }, () => {
      if (!controller.signal.aborted) folderFilesError.value = true;
    }).finally(() => { if (!controller.signal.aborted) folderFilesLoading.value = false; });
  }, { immediate: true });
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
    {<><ComfySingleSelect id={sourceId} label={t(props.folder ? 'fits.groupAsset' : 'fits.fileAsset')}
      value={isId(props.source) ? props.source : ''} onChange={props.select}
      options={[
        { value: '', label: t(props.folder ? 'fits.groupAsset' : 'fits.fileAsset') },
        ...(isId(props.source) && !choices.value.some(row => row.id === props.source)
          ? [{ value: props.source, label: selectedName.value || t('fits.unavailableAsset') }] : []),
        ...choices.value.map(row => ({ value: row.id, label: row.name })),
      ]} />
    {loading.value && <small role="status">{t('fits.loadingAssets')}</small>}
    {!loading.value && loadError.value && <div role="status"><small>{t('fits.loadFailed')}</small>{' '}
      <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button', onClick: () => { retry.value++; } }}>{t('fits.retry')}</Button></div>}
    {!loading.value && !loadError.value && choices.value.length === 0 &&
      <small>{t(props.folder ? 'fits.noGroups' : 'fits.noFiles')}</small>}
    {missing.value && <small role="status">{t('fits.removedAsset')}</small>}
    {selectedError.value && <div role="status"><small>{t('fits.loadFailed')}</small>{' '}
      <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button', onClick: () => { retry.value++; } }}>{t('fits.retry')}</Button></div>}
    </>}
    <div class="ap-source-path">
      {!(props.folder && isId(props.source)) && <Input class="ap-native-input" modelValue={isId(props.source) ? path.value : props.source} {...{
        'aria-label': t(props.folder ? 'fits.folderPath' : 'fits.filePath'), placeholder: t(props.folder ? 'fits.folderPath' : 'fits.filePath'),
        title: isId(props.source) ? path.value : props.source, readonly: true }} />}
      <Button class="ap-native-button" variant="secondary" size="md" disabled={picking.value} {...{ type: 'button', onClick: browse }}>{t(props.folder ? 'fits.browseFolder' : 'fits.browseFile')}</Button>
    </div>
    {status.value && <small role="status">{t(status.value)}</small>}
    {props.folder && props.source && <DetailAccordion class="ap-source-files" title={t('fits.folderFiles')}
      count={!folderFilesLoading.value && !folderFilesError.value ? String(folderFiles.value.length) : undefined}
      v-slots={{ default: () => <>
      {folderFilesLoading.value && <small role="status">{t('fits.loadingAssets')}</small>}
      {folderFilesError.value && <div role="status"><small>{t('fits.loadFailed')}</small>{' '}
        <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button', onClick: () => { retry.value++; } }}>{t('fits.retry')}</Button></div>}
      {!folderFilesLoading.value && !folderFilesError.value && (folderFiles.value.length
        ? <ul>{folderFiles.value.map((name, index) => <li key={`${index}-${name}`}>{name}</li>)}</ul>
        : <small>{t('fits.emptyFolder')}</small>)}
    </> }} />}
  </>;
}, { props: ['source', 'folder', 'select'] });

export function registerFitsSource(host: ComfyApp) {
  host.registerExtension({
    name: 'AstroPhoto.ScientificNodes',
    nodeCreated(node) {
      if (node.comfyClass !== 'AstroPhotoAggregate' && node.comfyClass !== 'AstroPhotoExtractFiles') return;
      attachNodeResultScope(node);
      let locale: 'zh' | 'en' = 'en';
      const button = node.addWidget('button', 'Start copying', undefined, () => {
        if (host.canvas?.read_only || host.canvas?.selectOnly) return;
        void runFileNode(host, node).catch(error => {
          const missing = error instanceof Error && error.message === 'SOURCE_UNAVAILABLE';
          notifyHost('error', locale === 'zh'
            ? (missing ? '没有可用的上游文件或文件夹，无法启动复制' : '无法启动复制')
            : (missing ? 'No upstream file or folder is available' : 'Could not start copying'));
        });
      });
      button.serialize = false;
      const labelInput = (input: { name: string; label?: string; localized_name?: string }) => {
        const match = /^(files\.file|folders\.folder)(\d+)$/.exec(input.name);
        if (!match) return;
        const copy = (locale === 'zh' ? zh : en).fits;
        const label = match[1] === 'files.file' ? copy.collectFilePort : copy.collectFolderPort;
        input.label = input.localized_name = label.replace('{index}', String(Number(match[2]) + 1));
      };
      const refreshLabels = () => {
        button.name = locale === 'zh' ? '开始复制' : 'Start copying';
        for (const input of node.inputs ?? []) labelInput(input);
        node.setDirtyCanvas(true, true);
      };
      const added = node.onInputAdded;
      node.onInputAdded = function (input) {
        added?.call(this, input);
        labelInput(input);
        refreshLabels();
      };
      const configured = node.onConfigure;
      node.onConfigure = function (data) {
        configured?.call(this, data);
        refreshLabels();
      };
      const afterConfigure = node.onAfterGraphConfigured;
      node.onAfterGraphConfigured = function () {
        afterConfigure?.call(this);
        refreshLabels();
      };
      const connections = node.onConnectionsChange;
      node.onConnectionsChange = function (...args) {
        connections?.apply(this, args);
        refreshLabels();
      };
      const stopLocale = watchLocale(host, document.documentElement, value => { locale = value; refreshLabels(); });
      const removed = node.onRemoved;
      node.onRemoved = function () { stopLocale(); removed?.call(this); };

    },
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
          async function show() {
            if (loading.value) return;
            loading.value = true; error.value = '';
            try {
              const upstream = node.getInputNode(0);
              const link = node.getInputLink(0);
              if (!upstream || !link) throw new Error('missing');
              let path = '';
              if (upstream.comfyClass === 'AstroPhotoFolderSource') {
                const source = upstream.widgets?.find(item => item.name === 'source')?.value;
                if (typeof source === 'string') {
                  if (isId(source)) {
                    files.value = (await allCollectionAssets(source, new AbortController().signal)).map(file => file.name);
                    return;
                  } else path = source;
                }
              } else {
                path = await sourcePath(host, upstream, 'FOLDER_PATH', link.origin_slot);
              }
              if (!path) throw new Error('missing');
              files.value = (await browseDirectory(path, true, new AbortController().signal)).files.map(file => file.name);
            } catch { files.value = []; error.value = t('fits.extractUnavailable'); }
            finally { loading.value = false; }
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
