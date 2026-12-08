import './styles/theme.css';
import type { ComfyApp } from './host/comfy';
import type { FrontendBundle } from './bundles/types';
import { registerSidebar } from './host/sidebar';
import { registerDeclaredPreviews } from '../../extension/node_components/frontend/preview/declaredPreview';
import { registerNodeErrors } from './features/nodes/errors/register';
import { restoreDomWidgetMounts } from './host/domWidgetMounts';
import { getPreviewSettings } from '../../extension/node_components/frontend/preview/settings';
import { loadStylesheet } from './styles/load';
import { invalidateCanvasDrop } from './host/dragDrop';
import { startCanvasBridge } from './host/canvasBridge';
import { startWorkflowCache, workflowCache } from './host/workflowCache';
import { configureResultScope } from './host/nodeResultScope';

export function initializeFrontend(host: ComfyApp, bundles: readonly FrontendBundle[]) {
  loadStylesheet(new URL(/* @vite-ignore */ './assets/main.css', import.meta.url));
  registerDeclaredPreviews(host, bundles);
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    setup() {
      startWorkflowCache(host);
      registerSidebar(host, bundles);
      startCanvasBridge(host, bundles);
      void getPreviewSettings().catch(() => { /* Keep layout defaults until settings are available. */ });
    },
    nodeCreated(node) { configureResultScope(node); },
    beforeConfigureGraph() { invalidateCanvasDrop(); },
    afterConfigureGraph() { restoreDomWidgetMounts(host); workflowCache(host)?.changed(); },
  });
  for (const bundle of bundles) bundle.registerNodes(host, bundles);
  registerNodeErrors(host, bundles);
}
