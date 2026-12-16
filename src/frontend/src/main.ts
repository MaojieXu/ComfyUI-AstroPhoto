import './styles/theme.css';
import type { ComfyApp } from './host/comfy';
import type { FrontendBundle } from './bundles/types';
import { createFrontendI18n } from './i18n';
import { watchLocale } from './host/locale';
import { watch } from 'vue';
import { endImportSession } from './features/assets/importSession';
import { bindTaskTracking } from './features/tasks/taskState';
import { startStorageSession } from './features/storage/storageSession';
import { registerSidebar } from './host/sidebar';
import { registerNodeErrors } from './features/nodes/errors/register';
import { restoreDomWidgetMounts } from './host/domWidgetMounts';
import { loadStylesheet } from './styles/load';
import { invalidateCanvasDrop } from './host/dragDrop';
import { bindImportReceipts } from './host/importReceipts';
import { startCanvasBridge } from './host/canvasBridge';
import { startWorkflowCache, workflowCache } from './host/workflowCache';
import { configureResultScope } from './host/nodeResultScope';
import { requestJson } from './api/client';

export function initializeFrontend(host: ComfyApp, bundles: readonly FrontendBundle[]) {
  loadStylesheet(new URL(/* @vite-ignore */ './assets/main.css', import.meta.url));
  const managed = bundles.filter(bundle => bundle.visibility);
  const hidden = (type: string) => managed.some(bundle =>
    !bundle.visibility!.enabled() && bundle.nodeAvailability?.owns(type));
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    async init() {
      await Promise.all(managed.map(bundle => bundle.visibility!.init(host)));
    },
    beforeRegisterVueAppNodeDefs(defs) {
      for (let i = defs.length - 1; i >= 0; --i) {
        if (hidden(defs[i].name)) {
          defs.splice(i, 1);
        }
      }
    },
    setup() {
      startWorkflowCache(host);

      const session = startStorageSession(host);
      if (managed.length) {
        let pending = Promise.resolve();
        watch(managed.map(bundle => () => bundle.visibility!.enabled()), () => {
          if (!host.vueAppReady) return;
          pending = pending.then(async () => {
            await host.reloadNodeDefs();
          }).catch(error => console.error('AstroPhoto could not refresh the native node library', error));
        });
        const refresh = () => {
          for (const bundle of managed) {
            if (session.ready.value) void bundle.visibility!.refresh();
            else bundle.visibility!.invalidate();
          }
        };
        watch(session.ready, refresh, { immediate: true });
        const events: EventTarget = host.api;
        events.addEventListener('astrophoto.software_changed', refresh);
      }
      watch(session.lifecycle, state => {
        if (state && ['resetting','closing','closed'].includes(state.lifecycle_status)) endImportSession();
      });
      const { global } = createFrontendI18n(bundles);
      bindImportReceipts(host, key=>global.t(key));
      watchLocale(host, document.documentElement, locale => { global.locale.value = locale; });
      bindTaskTracking(session.ready, session.foreground, (key, values, fallback) => global.t(key, values ?? {}, fallback ?? ''));
      registerSidebar(host, bundles);
      startCanvasBridge(host, bundles, () => global.t('canvasBridge.autoQueue'), () => global.locale.value);
      void requestJson('/astrophoto/v1/diagnostics/frontend-started', 'POST', {}).catch(error => {
        console.warn('AstroPhoto initialized, but its startup event could not be recorded', error);
      });
    },
    nodeCreated(node) { configureResultScope(node); },
    beforeLoadGraph() { workflowCache(host)?.beginLoad(); },
    afterLoadGraph() { workflowCache(host)?.endLoad(); },
    onGraphLoadError() { workflowCache(host)?.endLoad(); },
    beforeConfigureGraph() { invalidateCanvasDrop(); },
    afterConfigureGraph() { restoreDomWidgetMounts(host); workflowCache(host)?.changed(); },
  });
  for (const bundle of bundles) bundle.registerNodes?.(host, bundles);
  registerNodeErrors(host, bundles);
}
