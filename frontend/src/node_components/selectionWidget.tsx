import { defineComponent, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MultiSelect from '@comfyorg/design-system/multi-select/MultiSelect';
import { allCollectionAssets } from '@/features/assets/api';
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
    const View = defineComponent(() => {
      const { t } = useI18n();
      const loading = ref(false), error = ref(''), query = ref('');
      const files = ref<string[]>([]);
      let request: AbortController | undefined;
      let queued = false;
      async function show(silent = false) {
        if (loading.value) { queued = true; return; }
        loading.value = true; error.value = '';
        request?.abort();
        const controller = request = new AbortController();
        try {
          // The source is the node's connected path input; never rely on input order.
          const index = node.inputs?.findIndex(input => input.name !== name && /PATH/.test(String(input.type))) ?? -1;
          if (index < 0 || controller.signal.aborted) return;
          const upstream = node.getInputNode(index);
          const link = node.getInputLink(index);
          if (!upstream || !link) throw new Error('missing');
          const source = sourceWidget(upstream)?.value;
          if (typeof source === 'string' && isId(source)) {
            const rows = await allCollectionAssets(source, controller.signal);
            if (!controller.signal.aborted) { files.value = rows.map(file => file.name); reconcile(files.value); }
            return;
          }
          const path = await sourcePath(host, upstream, 'FOLDER_PATH', link.origin_slot, controller.signal);
          const directory = await browseDirectory(path, true, controller.signal);
          if (!controller.signal.aborted) { files.value = directory.files.map(file => file.name); reconcile(files.value); }
        } catch { if (!controller.signal.aborted) { files.value = []; if (!silent) error.value = t('fits.extractUnavailable'); } }
        finally {
          if (request === controller) {
            request = undefined;
            loading.value = false;
            if (queued) { queued = false; void show(silent); }
          }
        }
      }
      // A saved name that left the connected folder would fail the run, so drop it when the listing loads.
      function reconcile(names: string[]) {
        const present = new Set(names);
        const kept = selection.value.filter(name => present.has(name));
        if (kept.length !== selection.value.length) update(kept);
      }
      function update(names: string[]) {
        if (host.canvas?.read_only || host.canvas?.selectOnly) return;
        selection.value = names;
        widget.value = single ? (names[0] ?? '') : JSON.stringify(names); node.graph?.change();
      }
      watch(reconcileRequest, () => { void show(true); }, { immediate: true });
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
    widget.onRemove = () => {
      host.api.removeEventListener('executed', executed);
      observer.disconnect(); dispose(); remove?.call(widget);
    };

  // A workflow saved with names that left the folder would fail on run; reconcile when it can be read.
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
