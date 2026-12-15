import type { FrontendBundle } from '@/bundles/types';
import type { ComfyApp } from '@/host/comfy';
import { defineComponent, h } from 'vue';
import { useI18n } from 'vue-i18n';
import { Button } from '@/shared/designSystem';
import { ApiError } from '@/api/client';
import { extensionModuleName } from '@/host/extensionIdentity';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { mountDeclared } from './renderer';
import { invalidateBindings, nodeBindings } from './bindings';
import { registerFileWidgets } from './fileWidgets';
import { mountCollectLabels } from './nodeActions';
import { mountFileNodePreview } from './preview/FileNodePreview';
import { mountNodeWidgets } from './preview/mountNodeWidgets';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

function showRetry(host: ComfyApp, node: Node, stage: string, error: unknown, retry: () => Promise<void>) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui ap-declared-node';
  const facts = error instanceof ApiError
    ? [error.status, error.code, error.stage, error.reasonCode, error.requestId].filter(Boolean).join(' · ')
    : String(error);
  const widget = node.addDOMWidget('astrophoto_retry','astrophoto-retry',element,{
    serialize:false, hideOnZoom:false, getMinHeight:()=>Math.max(76,element.scrollHeight),
  });
  widget.serialize = false;
  trackDomWidget(widget);
  const dispose = mountWidget(host,element,defineComponent(() => {
    const { t } = useI18n();
    return () => h('div', [
      h('div',{role:'alert',style:{overflowWrap:'anywhere'}},t('declaredPreview.' + stage) + ' · ' + facts),
      h(Button,{size:'sm',variant:'secondary',onClick:retry},()=>t('actions.retry')),
    ]);
  }),{});
  const remove = widget.onRemove;
  widget.onRemove = () => { dispose(); remove?.call(widget); };
  node.setSize([node.size[0],node.computeSize()[1]]);
  return () => node.removeWidget(widget);
}

export function registerNodeComponents(host: ComfyApp, bundles: readonly FrontendBundle[] = []) {
  registerFileWidgets(host);
  const pending = new Map<Node, () => Promise<void>>();
  const registered = new WeakSet<Node>();
  const source = extensionModuleName();
  const required = new Set<string>();
  let reconnects = 0;
  host.api.addEventListener('reconnected', () => {
    reconnects++;
    for (const retry of pending.values()) void retry();
  });
  host.registerExtension({
    name: 'AstroPhoto.NodeComponents',
    beforeRegisterNodeDef(_, data) {
      // Software adapters can own native nodes without a shared component declaration.
      if (source && data.python_module === source && !bundles.some(bundle => bundle.nodeAvailability?.owns(data.name))) {
        required.add(data.name);
      }
    },
    nodeCreated(node) {
      const type = node.comfyClass;
      if (!type || registered.has(node)) return;
      registered.add(node);
      const owner = node.graph;
      const previous = node.onRemoved;
      let loading = false;
      let clearIssue: (() => void) | undefined;
      let labels = false;
      function finish() {
        pending.delete(node);
        if (node.onRemoved === removed) node.onRemoved = previous;
      }
      const removed = function (this: Node) {
        finish();
        previous?.call(this);
      };
      node.onRemoved = removed;

      const load = async (): Promise<void> => {
        if (loading || !pending.has(node)) return;
        loading = true;
        clearIssue?.();
        clearIssue = undefined;
        const started = reconnects;
        let bindings;
        try {
          bindings = await nodeBindings(host);
        } catch (error) {
          if (!pending.has(node)) return;
          console.error('Could not load AstroPhoto node components', error);
          loading = false;
          if (started !== reconnects) return load();
          if (required.has(type)) clearIssue = showRetry(host,node,'bindingFailed',error,load);
          else finish();
          return;
        }
        if (!pending.has(node)) return;
        const config = bindings.get(type);
        if (owner && node.graph !== owner) { finish(); return; }
        if (!config) {
          if (!required.has(type)) { finish(); return; }
          invalidateBindings(host);
          loading = false;
          clearIssue = showRetry(host,node,'bindingFailed',new Error(type + ' · schema'),load);
          return;
        }
        const widgets = (node.widgets ?? []).map(widget => ({widget,hidden:widget.hidden,computeSize:widget.computeSize}));
        const count = widgets.length;
        try {
          if (config.mode === 'declared') {
            if (!labels && config.definition.inputs.some(field=>field.prefix)) {
              mountCollectLabels(host,node);
              labels = true;
            }
            mountDeclared(host, node, config, bindings);
          } else if (config.mode === 'files') {
            if (!labels) mountCollectLabels(host, node);
            labels = true;
            mountFileNodePreview(host, node, config);
          } else {
            mountNodeWidgets(host, node, config);
          }
          finish();
        } catch (error) {
          for (const widget of node.widgets?.slice(count) ?? []) node.removeWidget(widget);
          for (const original of widgets) {
            original.widget.hidden = original.hidden;
            original.widget.computeSize = original.computeSize;
          }
          invalidateBindings(host);
          loading = false;
          clearIssue = showRetry(host,node,'mountFailed',error,load);
          console.error('Could not mount AstroPhoto node components', error);
        }
      };
      pending.set(node, load);
      return load();
    },
  });
}
