import './styles/theme.css';
import './styles/utilities.css';
import type { ComfyApp } from './host/comfy';
import type { FrontendBundle } from './bundles/types';
import { registerSidebar } from './host/sidebar';
import { registerDrawing } from './host/drawing';
import { registerFitsSource } from './host/fitsSource';
import { registerDeclaredPreviews } from './host/declaredPreview';
import { restoreDomWidgetMounts } from './host/domWidgetMounts';
import { getPreviewSettings } from './features/nodes/preview/settings';
import { loadStylesheet } from './styles/load';
import { invalidateCanvasDrop } from './host/dragDrop';
import { startCanvasBridge } from './host/canvasBridge';
import { normalizeLocale } from './i18n';
import en from './i18n/locales/en/sidebar.json';
import zh from './i18n/locales/zh/sidebar.json';
import { notifyHost } from './host/notify';

export function initializeFrontend(host: ComfyApp, bundles: readonly FrontendBundle[]) {
  loadStylesheet(new URL(/* @vite-ignore */ './assets/main.css', import.meta.url));
  registerDrawing(host);
  registerFitsSource(host);
  registerDeclaredPreviews(host, bundles);
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    setup() {
      registerSidebar(host, bundles);
      startCanvasBridge(host, bundles);
      host.api.addEventListener('execution_error', ({ detail }) => {
        if (detail.node_type !== 'vue-basic' && !detail.node_type?.startsWith('AstroPhoto')) return;
        const locale = normalizeLocale(host.extensionManager.setting.get('Comfy.Locale') || navigator.language);
        notifyHost('error', (locale === 'zh' ? zh : en).errors.nodeExecutionFailed);
      });
      void getPreviewSettings().catch(() => { /* Keep layout defaults until settings are available. */ });
    },
    beforeConfigureGraph() { invalidateCanvasDrop(); },
    afterConfigureGraph() { restoreDomWidgetMounts(host); },
  });
  for (const bundle of bundles) bundle.registerNodes(host, bundles);
}
