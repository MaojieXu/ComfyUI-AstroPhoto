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
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    setup() {
      startWorkflowCache(host);

      const session = startStorageSession(host);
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
  for (const bundle of bundles) bundle.registerNodes(host, bundles);
  registerNodeErrors(host, bundles);
}
