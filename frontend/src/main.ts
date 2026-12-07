import './styles/theme.css';
import type { ComfyApp } from './host/comfy';
import type { FrontendBundle } from './bundles/types';
import { registerSidebar } from './host/sidebar';
import { registerFitsSource } from './features/nodes/sources/fitsSource';
import { registerDeclaredPreviews } from './features/nodes/preview/declaredPreview';
import { registerNodeErrors } from './features/nodes/errors/register';
import { restoreDomWidgetMounts } from './host/domWidgetMounts';
import { getPreviewSettings } from './features/nodes/preview/settings';
import { loadStylesheet } from './styles/load';
import { invalidateCanvasDrop } from './host/dragDrop';
import { startCanvasBridge } from './host/canvasBridge';

export function initializeFrontend(host: ComfyApp, bundles: readonly FrontendBundle[]) {
  loadStylesheet(new URL(/* @vite-ignore */ './assets/main.css', import.meta.url));
  registerFitsSource(host);
  registerDeclaredPreviews(host, bundles);
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    setup() {
      registerSidebar(host, bundles);
      startCanvasBridge(host, bundles);
      void getPreviewSettings().catch(() => { /* Keep layout defaults until settings are available. */ });
    },
    beforeConfigureGraph() { invalidateCanvasDrop(); },
    afterConfigureGraph() { restoreDomWidgetMounts(host); },
  });
  for (const bundle of bundles) bundle.registerNodes(host, bundles);
  registerNodeErrors(host, bundles);
}
