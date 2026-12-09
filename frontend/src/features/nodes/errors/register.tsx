import type { DOMWidget, LGraphNode } from '@comfyorg/comfyui-frontend-types';
import { reactive } from 'vue';
import type { FrontendBundle } from '../../../bundles/types';
import type { ComfyApp } from '../../../host/comfy';
import { mountWidget } from '../../../host/mountWidget';
import { trackDomWidget } from '../../../host/domWidgetMounts';
import { EXTRACT_FILES_NODE, parseErrorCode, parseExtractFailure, parseNodeFailure, exceptionClassName, type NodeErrorRecord } from './state';
import type { NodeErrorState } from './types';
import { NodeErrorDetails } from './NodeErrorDetails';
import { openNodeErrorDialog } from './open';

type ErrorEvent = {
  prompt_id?: string;
  node_id?: string | number;
  node_type?: string;
  exception_message?: string;
  exception_type?: string;
  timestamp?: number | string;
};
type ExecutedEvent = { prompt_id?: string; node?: string | number; display_node?: string | number };

type Entry = {
  node: LGraphNode;
  widget: DOMWidget<HTMLDivElement, string>;
  state: NodeErrorState;
  stop: () => void;
  observer?: ResizeObserver;
  grown: number;
  disposed: boolean;
};

function promptId(value: unknown) {
  return value === undefined || value === null ? '' : String(value);
}

function matchesActive(host: ComfyApp, detail: ErrorEvent) {
  const active = host.extensionManager.lastExecutionError;
  if (!active || !detail.prompt_id || detail.node_id === undefined) return false;
  return promptId(active.prompt_id) === promptId(detail.prompt_id)
    && String(active.node_id) === String(detail.node_id);
}

/** Attach the details widget to every AstroPhoto node and keep it scoped to the active run. */
export function registerNodeErrors(host: ComfyApp, bundles: readonly FrontendBundle[] = []) {
  const allEntries = new Set<Entry>();
  const entries = new WeakMap<object, Entry>();
  let detach = () => {};

  const ensureSize = (entry: Entry) => {
    const node = entry.node;
    if (entry.disposed || entry.widget.hidden || entry.state.error === null || node.flags?.collapsed) return;
    const before = node.size?.[1] ?? 0;
    const wanted = node.computeSize?.()[1] ?? before;
    if (wanted > before) {
      node.setSize?.([node.size[0], wanted]);
      entry.grown += wanted - before;
      node.setDirtyCanvas?.(true, true);
    }
  };
  const setVisible = (entry: Entry, visible: boolean) => {
    if (entry.disposed || Boolean(entry.widget.hidden) === !visible) return;
    const node = entry.node;
    const wasHidden = Boolean(entry.widget.hidden);
    entry.widget.hidden = !visible;
    if (visible && wasHidden) ensureSize(entry);
    else if (!visible && !wasHidden && entry.grown > 0) {
      node.setSize?.([node.size?.[0] ?? 0, Math.max(0, (node.size?.[1] ?? entry.grown) - entry.grown)]);
      entry.grown = 0;
    }
    node.setDirtyCanvas?.(true, true);
  };
  const setError = (entry: Entry, error: NodeErrorRecord | null) => {
    entry.state.error = error;
    setVisible(entry, Boolean(error));
  };
  const dispose = (entry: Entry) => {
    if (entry.disposed) return;
    entry.disposed = true;
    allEntries.delete(entry);
    entries.delete(entry.node);
    entry.observer?.disconnect();
    entry.stop();
  };
  const clearAll = () => {
    for (const entry of allEntries) setError(entry, null);
  };
  const findNode = (localId: string) => {
    const graph = host.canvas?.graph;
    return graph?.nodes.find(node => String(node.id) === localId);
  };

  host.registerExtension({
    name: 'AstroPhoto.NodeErrors',
    nodeCreated(node) {
      if (!node.comfyClass?.startsWith('AstroPhoto') || entries.has(node)) return;
      const element = document.createElement('div');
      element.className = 'astrophoto-ui ap-node-error-details';
      const state = reactive<NodeErrorState>({ error: null });
      const widget = node.addDOMWidget('astrophoto_error_details', 'astrophoto-node-errors', element, {
        serialize: false, hideOnZoom: false, getMinHeight: () => 36, getMaxHeight: () => 36,
      });
      widget.serialize = false;
      widget.hidden = true;
      trackDomWidget(widget);
      const entry: Entry = { node, widget, state, stop: () => {}, grown: 0, disposed: false };
      entry.stop = mountWidget(host, element, NodeErrorDetails, {
        state,
        onOpen: (error: NodeErrorRecord) => openNodeErrorDialog(error, bundles),
      }, bundles);
      if (typeof ResizeObserver !== 'undefined') {
        entry.observer = new ResizeObserver(() => ensureSize(entry));
        entry.observer.observe(element);
      }
      allEntries.add(entry);
      entries.set(node, entry);
      const removed = node.onRemoved;
      node.onRemoved = function () {
        removed?.call(this);
        dispose(entry);
      };
      const widgetRemoved = widget.onRemove;
      widget.onRemove = () => {
        widgetRemoved?.call(widget);
        dispose(entry);
      };
    },
    setup() {
      const onError = (event: Event) => {
        const detail = (event as CustomEvent<ErrorEvent>).detail;
        if (!detail || !matchesActive(host, detail)) return;
        const localId = host.extensionManager.workflow.executionIdToCurrentId(String(detail.node_id));
        if (localId === undefined) return;
        const node = findNode(localId);
        const entry = node && entries.get(node);
        if (!entry || !node.comfyClass?.startsWith('AstroPhoto')) return;
        const code = parseErrorCode(detail.exception_message) ?? '';
        setError(entry, {
          code,
          nodeType: node.comfyClass,
          nodeTitle: String(node.title ?? ''),
          promptId: promptId(detail.prompt_id),
          executionNodeId: promptId(detail.node_id),
          timestamp: detail.timestamp,
          exceptionType: exceptionClassName(detail.exception_type),
          extractFailure: node.comfyClass === EXTRACT_FILES_NODE ? parseExtractFailure(detail.exception_message) : undefined,
          failure: parseNodeFailure(detail.exception_message),
        });
      };
      const onStart = () => {
        queueMicrotask(() => {
          if (!host.extensionManager.lastExecutionError) clearAll();
        });
      };
      const onExecuted = (event: Event) => {
        const detail = (event as CustomEvent<ExecutedEvent>).detail;
        if (!detail || detail.node === undefined) return;
        const active = host.extensionManager.lastExecutionError;
        if (active && promptId(active.prompt_id) !== promptId(detail.prompt_id)) return;
        const localId = host.extensionManager.workflow.executionIdToCurrentId(String(detail.node));
        if (localId === undefined) return;
        const node = findNode(localId);
        const entry = node && entries.get(node);
        if (entry) setError(entry, null);
      };
      const onSuccess = () => {
        queueMicrotask(() => {
          if (!host.extensionManager.lastExecutionError) clearAll();
        });
      };
      host.api.addEventListener('execution_error', onError);
      host.api.addEventListener('execution_start', onStart);
      host.api.addEventListener('executed', onExecuted);
      host.api.addEventListener('execution_success', onSuccess);
      detach = () => {
        host.api.removeEventListener('execution_error', onError);
        host.api.removeEventListener('execution_start', onStart);
        host.api.removeEventListener('executed', onExecuted);
        host.api.removeEventListener('execution_success', onSuccess);
      };
    },
    beforeConfigureGraph() { clearAll(); },
    afterConfigureGraph() { clearAll(); },
  });
  return () => { detach(); for (const entry of allEntries) dispose(entry); };
}
