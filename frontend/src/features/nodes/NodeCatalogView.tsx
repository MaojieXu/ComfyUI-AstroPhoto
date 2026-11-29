import { computed, defineComponent, onScopeDispose, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { fetchNodes } from '../../api/nodes';
import { displayError, type ApiError } from '../../api/client';
import type { FrontendBundle } from '../../bundles/types';
import { useResource } from '../../shared/useResource';
import { Feedback } from '../../shared/Feedback';
import { NodesPage } from './NodesPage';

type Props = {
  active: boolean;
  bundles: readonly FrontendBundle[];
  homeActivation?: number;
  onRefreshReady: (refresh: () => void) => void;
};

export const NodeCatalogView = defineComponent((props: Props) => {
  const { t } = useI18n();
  const { resource, refresh: refreshNodes } = useResource(fetchNodes);
  const available = shallowRef<Record<string, boolean>>({});
  const statusError = shallowRef<ApiError>();
  let pending: AbortController | undefined;

  function refreshAvailability() {
    pending?.abort();
    const controller = new AbortController();
    pending = controller;
    const checks = props.bundles.filter(bundle => bundle.nodeAvailability);
    void Promise.allSettled(checks.map(async bundle => ({
      id: bundle.id,
      value: await bundle.nodeAvailability!.available(controller.signal),
    }))).then(results => {
      if (controller.signal.aborted) return;
      const next = { ...available.value };
      let error: unknown;
      for (const result of results) {
        if (result.status === 'fulfilled') next[result.value.id] = result.value.value;
        else error ??= result.reason;
      }
      available.value = next;
      statusError.value = error === undefined ? undefined : displayError(error);
    });
  }
  function refresh() { refreshNodes(); refreshAvailability(); }
  props.onRefreshReady(refresh);
  watch(() => props.active, active => { if (active) refreshAvailability(); }, { immediate: true });
  onScopeDispose(() => pending?.abort());

  const visible = computed(() => {
    const catalog = resource.value;
    if (catalog.state !== 'ready') return catalog;
    return { ...catalog, data: { ...catalog.data, nodes: catalog.data.nodes.filter(node =>
      props.bundles.every(bundle => !bundle.nodeAvailability?.owns(node.id) || available.value[bundle.id] === true),
    ) } };
  });

  return () => <>
    {statusError.value && <div role="alert"><p>{t('nodes.softwareStatusError')}</p><Feedback error={statusError.value} retry={refreshAvailability} /></div>}
    <NodesPage active={props.active} resource={visible.value} refresh={refresh} homeActivation={props.homeActivation} />
  </>;
}, { props: ['active', 'bundles', 'homeActivation', 'onRefreshReady'] });
