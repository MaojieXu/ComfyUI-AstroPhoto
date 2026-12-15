import type { LGraph, LGraphNode, Subgraph } from '@comfyorg/comfyui-frontend-types';
import { ApiError, isRecord } from '../api/client';
import type { ComfyApp } from './comfy';
import { readonly, ref } from 'vue';

type Workflow = ComfyApp['extensionManager']['workflow']['openWorkflows'][number];
export type CacheNode = { tab_id: string; node_id: string };

type Tab = { id: string; nodes: string[] | null; graphState: Workflow['activeState'] };
type CachePage = ReturnType<typeof createCachePage>;
const pages = new WeakMap<ComfyApp, CachePage>();

export function startWorkflowCache(host: ComfyApp) {
  if (!pages.has(host)) pages.set(host, createCachePage(host));
}

export function workflowCache(host: ComfyApp) {
  return pages.get(host);
}

function createCachePage(host: ComfyApp) {
  const workflowStore = host.extensionManager.workflow;
  const tabs = new Map<string, Tab>();
  const observedGraphs = new Set<LGraph | Subgraph>();
  let revision = 0;
  let sent = -1;
  let liveGraph = host.rootGraphOrUndefined;
  let activeInstance: string | undefined;
  let dirty = true;
  let retryAt = 0;
  let pending: Promise<void> | undefined;
  let retryPreview = false;
  let connection: WebSocket | undefined;
  const connected = ref(false);
  const storageReady = ref(false);
  let receipt: { revision: number; resolve: () => void; reject: (error: ApiError) => void } | undefined;
  const generation = ref(0);
  const confirmed = ref(-1);

  const changed = () => { dirty = true; };

  function collectLiveNodes(root: LGraph) {
    const graphSet = new Set<LGraph | Subgraph>();
    const visit = (graph: LGraph | Subgraph, prefix: string, ancestors: Set<LGraph | Subgraph>): string[] => {
      if (ancestors.has(graph)) return [];
      graphSet.add(graph);
      const next = new Set(ancestors).add(graph);
      return graph.nodes.flatMap(node => {
        const id = prefix + node.id;
        return node.isSubgraphNode() ? [id, ...visit(node.subgraph, id + ':', next)] : [id];
      });
    };
    const ids = visit(root, '', new Set());
    for (const graph of observedGraphs) {
      if (graphSet.has(graph)) continue;
      const events = graph.events as LGraph['events'];
      events.removeEventListener('node:added', changed);
      events.removeEventListener('node:removed', changed);
      events.removeEventListener('configured', changed);
      observedGraphs.delete(graph);
    }
    for (const graph of graphSet) {
      if (observedGraphs.has(graph)) continue;
      const events = graph.events as LGraph['events'];
      events.addEventListener('node:added', changed);
      events.addEventListener('node:removed', changed);
      events.addEventListener('configured', changed);
      observedGraphs.add(graph);
    }
    return ids;
  }

  function scan() {
    if (host.configuringGraph || workflowStore.isBusy) return;
    const active = workflowStore.activeWorkflow;
    const root = host.rootGraphOrUndefined;
    const open = new Set<string>();
    for (const workflow of workflowStore.openWorkflows) {
      const key = workflow.instanceId;
      if (!key) continue;
      open.add(key);
      let tab = tabs.get(key);
      if (!tab) {
        tab = { id: crypto.randomUUID(), nodes: null, graphState: null };
        tabs.set(key, tab);
        revision++;
        if (active === workflow) dirty = true;
      }
      let ids: string[] | undefined;
      if (active === workflow && root && host.isGraphReady) {
        if (dirty || root !== liveGraph || activeInstance !== key) ids = collectLiveNodes(root);
        liveGraph = root;
        activeInstance = key;
        dirty = false;
        tab.graphState = workflow.activeState;
      } else if (workflow.activeState && tab.graphState !== workflow.activeState) {
        ids = serializedNodeIds(workflow.activeState);
        tab.graphState = workflow.activeState;
      }
      if (ids) {
        ids.sort();
        if (tab.nodes?.length !== ids.length || ids.some((id, i) => id !== tab.nodes?.[i])) {
          tab.nodes = ids;
          revision++;
        }
      }
    }
    for (const key of tabs.keys()) {
      if (!open.has(key)) {
        tabs.delete(key);
        revision++;
      }
    }
  }

  function setConnection(next?: WebSocket) {
    if (next === connection) return;
    if (!next) setStorageReady(false);
    receipt?.reject(new ApiError('network'));
    receipt = undefined;
    connection = next;
    // Each connection owns its directories. A reconnect must publish fresh tab IDs.
    tabs.clear();
    dirty = true;
    sent = -1;
    retryAt = 0;
    retryPreview = false;
    connected.value = next !== undefined;
    if (next) { generation.value++; poll(); }
  }

  function resync() {
    revision++;
    retryAt = 0;
    generation.value++;
    poll();
  }

  function setStorageReady(ready: boolean) {
    if (storageReady.value === ready) return;
    storageReady.value = ready;
    if (!ready) {
      receipt?.reject(new ApiError('STORAGE_NOT_OPEN'));
      receipt = undefined;
      sent = -1;
      return;
    }
    resync();
  }

  function acknowledge(socket: WebSocket, result: Record<string, unknown>) {
    if (socket !== connection || !receipt ||
        (result.revision !== undefined && result.revision !== receipt.revision)) return;
    const { resolve, reject } = receipt;
    receipt = undefined;
    if (typeof result.error === 'string') {
      retryPreview = true;
      reject(new ApiError(result.error, undefined, undefined,
        typeof result.request_id === 'string' ? result.request_id : undefined, undefined,
        typeof result.stage === 'string' ? result.stage : undefined,
        typeof result.reason_code === 'string' ? result.reason_code : undefined));
    } else {
      if (retryPreview) { retryPreview = false; generation.value++; }
      resolve();
    }
  }

  async function sync() {
    const socket = connection;
    if (!storageReady.value || !socket || socket.readyState !== WebSocket.OPEN) return;
    scan();
    if (!pending && sent !== revision) {
      pending = (async () => {
        while (storageReady.value && connection === socket && socket.readyState === WebSocket.OPEN && sent !== revision) {
          const snapshot = revision;
          const open = Object.fromEntries([...tabs.values()].map(tab => [tab.id, tab.nodes]));
          await new Promise<void>((resolve, reject) => {
            socket.send(JSON.stringify({ cache_snapshot: { revision: snapshot, tabs: open } }));
            receipt = { revision: snapshot, resolve, reject };
          });
          if (storageReady.value && connection === socket) {
            sent = snapshot;
            confirmed.value = snapshot;
          }
        }
      })().finally(() => { pending = undefined; });
    }
    await pending;
  }

  function poll() {
    if (!storageReady.value || !connection) return;
    scan();
    if (!pending && Date.now() >= retryAt && sent !== revision) {
      void sync().catch(error => {
        retryAt = Date.now() + 2500;
        if (!(error instanceof ApiError && (error.code === 'STORAGE_NOT_OPEN' || error.code === 'network'))) {
          console.warn('AstroPhoto could not synchronize node cache', error);
        }
      });
    }
  }

  window.setInterval(poll, 300);
  host.api.addEventListener('graphChanged', changed);

  async function tabId() {
    const workflow = workflowStore.activeWorkflow;
    const socket = connection;
    if (!storageReady.value || !workflow || !socket) return;
    await sync();
    if (storageReady.value && connection === socket && socket.readyState === WebSocket.OPEN &&
        sent === revision && workflow === workflowStore.activeWorkflow) return tabs.get(workflow.instanceId)?.id;
  }

  return { tabId, confirmed: readonly(confirmed), setConnection, setStorageReady, storageReady: readonly(storageReady), connected: readonly(connected),
    acknowledge, resync, generation, changed: () => { changed(); poll(); } };
}

export function executionNodeId(host: ComfyApp, node: LGraphNode) {
  const workflow = host.extensionManager.workflow;
  return workflow.nodeLocatorIdToNodeExecutionId(workflow.nodeToNodeLocatorId(node));
}

export async function cacheNode(host: ComfyApp, node: LGraphNode): Promise<CacheNode | undefined> {
  const graph = node.graph;
  if (!graph) return;
  const nodeId = executionNodeId(host, node);
  const tab = await workflowCache(host)?.tabId();
  if (tab && nodeId !== null && node.graph === graph) return { tab_id: tab, node_id: String(nodeId) };
}

function serializedNodeIds(graph: NonNullable<Workflow['activeState']>) {
  const definitions = new Map(('definitions' in graph ? graph.definitions?.subgraphs : undefined)
    ?.map(definition => [String(definition.id), definition]));
  const visit = (nodes: unknown[], prefix: string, ancestors: Set<string>): string[] => nodes.flatMap(node => {
    if (!isRecord(node) || typeof node.type !== 'string' || !['string', 'number'].includes(typeof node.id)) return [];
    const id = prefix + node.id;
    const definition = definitions.get(node.type);
    if (!isRecord(definition) || !Array.isArray(definition.nodes) || ancestors.has(node.type)) return [id];
    return [id, ...visit(definition.nodes, id + ':', new Set(ancestors).add(node.type))];
  });
  return visit(graph.nodes, '', new Set());
}
