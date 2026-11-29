import { createApp, reactive } from 'vue';
import type { ComfyApp } from './comfy';
import { watchLocale } from './locale';
import { createFrontendI18n } from '../i18n';
import VueExampleComponent from '../features/drawing/VueExampleComponent.vue';
import type { DrawingValue } from '../types';
import { trackDomWidget } from './domWidgetMounts';

const uploadStates = new WeakMap<object, Map<string, { failed: boolean }>>();

export function registerDrawing(host: ComfyApp) {
  host.registerExtension({
    name: 'vue-basic',
    getCustomWidgets() {
      return {
        CUSTOM_VUE_COMPONENT_BASIC(node) {
          const element = document.createElement('div');
          element.className = 'astrophoto-drawing-widget';
          const widget = node.addDOMWidget<HTMLElement, DrawingValue>(
            'custom_vue_component_basic', 'vue-basic', element,
            { getMinHeight: () => 610, getHeight: () => 610 },
          );
          trackDomWidget(widget);
          const errorState = reactive({ failed: false });
          let ownerGraph: typeof node.graph | undefined;
          let ownerId = '';
          const attach = (graph: NonNullable<typeof node.graph>) => {
            ownerGraph = graph;
            ownerId = String(node.id);
            let states = uploadStates.get(graph);
            if (!states) uploadStates.set(graph, states = new Map());
            errorState.failed = states.get(ownerId)?.failed ?? false;
            states.set(ownerId, errorState);
          };
          const onAdded = node.onAdded;
          node.onAdded = function (graph) {
            onAdded?.call(this, graph);
            attach(graph);
          };
          if (node.graph) attach(node.graph);
          const i18n = createFrontendI18n();
          const stopLocale = watchLocale(host, element, locale => { i18n.global.locale.value = locale; });
          const vueApp = createApp(VueExampleComponent, { widget, errorState });
          vueApp.use(i18n).mount(element);
          const originalRemove = widget.onRemove;
          widget.onRemove = () => {
            stopLocale();
            vueApp.unmount();
            originalRemove?.call(widget);
            const graph = ownerGraph;
            const id = ownerId;
            if (graph) setTimeout(() => {
              if (!graph.nodes.some(candidate => String(candidate.id) === id && candidate.comfyClass === 'vue-basic'))
                uploadStates.get(graph)?.delete(id);
            }, 0);
          };
          return { widget };
        },
      };
    },
    nodeCreated(node) {
      if (node.comfyClass !== 'vue-basic') return;
      const [width, height] = node.size;
      node.setSize([Math.max(width, 300), Math.max(height, 670)]);
    },
  });
}
