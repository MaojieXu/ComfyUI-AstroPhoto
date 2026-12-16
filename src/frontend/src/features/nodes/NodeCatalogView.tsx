import { computed, defineComponent, onScopeDispose, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { fetchNodes } from './api';
import { displayError, type ApiError } from '../../api/client';
import type { FrontendBundle } from '../../bundles/types';
import { checkNodeAvailability, isNodeAvailable } from '../../bundles/nodeAvailability';
import { useResource } from '../../shared/useResource';
import { Feedback } from '../../shared/Feedback';
import { NodesPage } from './NodesPage';

type Props = {
  active: boolean;
  bundles: readonly FrontendBundle[];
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
    const catalog = resource.value;
    if (catalog.state !== 'ready' || !props.active) return;
    const ids = catalog.data.nodes.map(node => node.id);
    const controller = new AbortController();
    pending = controller;
    available.value = {};
    void Promise.allSettled(checkNodeAvailability(props.bundles, controller.signal, ids)).then(results => {
      if (controller.signal.aborted) return;
      const next: Record<string, boolean> = {};
      let error: unknown;
      for (const result of results) {
        if (result.status === 'fulfilled') {
          next[result.value.id] = result.value.value;
          error ??= result.value.error;
        }
        else error ??= result.reason;
      }
      available.value = next;
      statusError.value = error === undefined ? undefined : displayError(error);
    });
  }
  props.onRefreshReady(refreshNodes);
  watch([() => props.active, resource, () => props.bundles.map(bundle => bundle.visibility?.enabled())], refreshAvailability, { immediate: true });
  onScopeDispose(() => pending?.abort());

  const visible = computed(() => {
    const catalog = resource.value;
    if (catalog.state !== 'ready') return catalog;
    return { ...catalog, data: { ...catalog.data, nodes: catalog.data.nodes.filter(node =>
      isNodeAvailable(props.bundles, available.value, node.id),
    ) } };
  });

  return () => <>
    {statusError.value && <Feedback title={t('nodes.softwareStatusError')} error={statusError.value} retry={refreshAvailability} />}
    <NodesPage active={props.active} resource={visible.value} refresh={refreshNodes} />
  </>;
}, { props: ['active', 'bundles', 'onRefreshReady'] });
