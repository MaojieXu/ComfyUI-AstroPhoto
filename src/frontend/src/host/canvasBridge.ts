import { ApiError, isRecord } from '../api/client';
import { applyEdits, describeNode, editFingerprint, errorCode, inputLink } from './canvasActions';
import { canvasFactory } from './canvas';
import type { ComfyApp } from './comfy';
import type { LGraph, SubgraphNode } from '@comfyorg/comfyui-frontend-types';
import type { FrontendBundle } from '../bundles/types';
import { runCanvas } from './canvasRun';
import { workflowAction } from './workflowActions';
import { workflowCache } from './workflowCache';
import { onlineCanvas } from './onlineCanvas';
import { notifyHost, dismissNotification } from './notify';
import { extensionModuleName } from './extensionIdentity';
import { nodeBindings } from '../node_components/bindings';
import { nodeCatalog } from '../features/nodes/api';
import { loadNodeTranslations, localizeNodeCard, nodeCategoryLabel } from '../i18n/nodeDefinitions';
import { readNodeDefinitions, matchesNode, searchExtensionNodes } from './nodeSearch';
import { checkNodeAvailability, isNodeAvailable } from '../bundles/nodeAvailability';

function nodeSource() {
  const source = extensionModuleName();
  if (!source) throw new Error('NODE_SOURCE_UNAVAILABLE');
  return source;
}

export function startCanvasBridge(host: ComfyApp, bundles: readonly FrontendBundle[], autoQueueMessage:()=>string, locale=()=>'en') {
  if (typeof host.api.apiURL !== 'function') return;
  const cache = workflowCache(host);
  let queueNotice: ReturnType<typeof notifyHost> | undefined;
  const url = new URL(host.api.apiURL('/astrophoto/v1/canvas/socket'), window.location.href);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.searchParams.set('scoped_nodes', '3');
  let socket: WebSocket | undefined;
  let session = '';
  let reconnect: number | undefined;
  let surface: HTMLCanvasElement | undefined;
  let previous: { graph: unknown; workflow: unknown; target: string; fingerprint?: string; revision?: string } | undefined;
  const invalidate = () => { previous = undefined; };

  async function readNodeAvailability(request: Record<string, unknown>, ids: readonly string[], warnings?: {bundle:string;reason:string}[]) {
    const remaining = Number(request.expires_at) - Date.now();
    if (remaining <= 0) throw new Error('CANVAS_COMMAND_EXPIRED');
    const checks = await Promise.all(checkNodeAvailability(bundles, undefined, ids,
      Math.min(3000,Math.max(1,remaining-300))));
    for (const check of checks) {
      if (!check.error) continue;
      if (!warnings) throw new Error('NODE_SOFTWARE_STATUS_FAILED');
      if (warnings.length < 10) warnings.push({bundle:check.id,reason:check.error instanceof DOMException
        ? check.error.name : check.error instanceof ApiError ? check.error.code : 'NODE_SOFTWARE_STATUS_FAILED'});
    }
    const available = Object.fromEntries(checks.map(({ id, value }) => [id, value]));
    const checked = new Set(ids);
    return (id: string) => checked.has(id) && isNodeAvailable(bundles, available, id);
  }

  function current() {
    const canvas = host.canvasOrUndefined;
    const surfaceNow = canvas?.canvas;
    if (surface !== surfaceNow) {
      surface?.removeEventListener('litegraph:set-graph', invalidate);
      surface = surfaceNow;
      surface?.addEventListener('litegraph:set-graph', invalidate);
      invalidate();
    }
    if (!host.isGraphReady || host.configuringGraph || cache?.loading.value || !canvas?.graph) return undefined;
    const graph = canvas.graph;
    const workflow = host.extensionManager.workflow?.activeWorkflow;
    if (previous?.graph !== graph || previous.workflow !== workflow) {
      previous = { graph, workflow, target: crypto.randomUUID() };
    }
    return {
      graph, identity: previous,
      name: workflow?.filename ?? workflow?.path?.split('/').at(-1) ?? '',
      modified: workflow?.isModified === true,
      scope: graph === host.rootGraph ? 'root' : 'subgraph',
      editable: Boolean(!canvas.read_only && !canvas.selectOnly && canvas.allow_interaction),
    };
  }

  function revision(target: NonNullable<ReturnType<typeof current>>) {
    const visited = new Set<LGraph>();
    function graphState(graph: LGraph): unknown {
      if (visited.has(graph)) return null;
      visited.add(graph);
      return [editFingerprint(graph), graph.groups.map(group => group.serialize()),
        graph.nodes.flatMap(node => node.isSubgraphNode() ? [graphState(node.subgraph)] : [])];
    }
    const fingerprint = JSON.stringify(graphState(target.graph));
    if (target.identity.fingerprint !== fingerprint) {
      target.identity.fingerprint = fingerprint;
      target.identity.revision = crypto.randomUUID();
    }
    return target.identity.revision;
  }

  async function handle(request: Record<string, unknown>) {
    if (typeof request.action==='string' && request.action.startsWith('draft_')) {
      const connection = socket;
      const availableTypes = async (ids:string[])=>{
        const defs = await readNodeDefinitions(host);
        const source = nodeSource();
        const available = await readNodeAvailability(request,ids);
        const catalog = new Set(nodeCatalog(defs,source).nodes.map(card=>card.id));
        const registered = canvasFactory()?.registered_node_types;
        return (id:string)=>{
          if (!catalog.has(id) || !registered || !Object.hasOwn(registered,id)) throw new Error('NODE_NOT_REGISTERED');
          if (!available(id)) throw new Error('NODE_SOFTWARE_UNAVAILABLE');
          return true;
        };
      };
      let warning: string | undefined;
      const warn = () => {
        if (warning) return;
        warning = autoQueueMessage();
        try {
          dismissNotification(queueNotice);
          queueNotice = notifyHost('warning',warning);
        } catch (error) { console.warn('Could not display the auto-queue notice',error); }
      };
      // Modern ComfyUI signals change-mode execution through its public event.
      let editing = false;
      try {
        const result = await onlineCanvas(host,request,availableTypes,
          ()=>connection===socket && socket?.readyState===WebSocket.OPEN,()=>{
            editing = true;
            host.api.addEventListener('autoQueueGraphChanged',warn);
            if (host.ui.autoQueueEnabled && host.ui.autoQueueMode==='change') warn();
          });
        const notice = warning ? {warning_code:'AUTO_QUEUE_ON_CHANGE',warning} : {};
        if (request.action==='draft_list' || result.state!=='completed')
          return {...result,...notice};
        try {
          const active = current();
          if (!active || !cache?.canvases().some(c=>c.active && c.canvas_id===request.canvas_id))
            throw new Error('CANVAS_TARGET_CHANGED');
          return {...result,revision:revision(active),...notice};
        } catch (error) {
          console.error('Cannot confirm the edited canvas revision',error);
          return {...result,...notice,state:'unconfirmed',error:'CANVAS_REVISION_UNAVAILABLE'};
        }
      } finally {
        if (editing) host.api.removeEventListener('autoQueueGraphChanged',warn);
      }
    }
    if (request.action === 'node_search' || request.action === 'node_describe') {
      const language = locale();
      const [raw, bindings] = await Promise.all([
        readNodeDefinitions(host),
        nodeBindings(host), language==='zh' ? loadNodeTranslations() : undefined,
      ]);
      const registered = canvasFactory()?.registered_node_types;
      if (!registered) throw new Error('NODE_REGISTRY_UNAVAILABLE');
      const source = nodeSource();
      const isRegistered = (id: string) => Object.hasOwn(registered, id);
      const definitions: typeof raw = Object.create(null);
      const candidates: string[] = [];
      const term = String(request.query ?? '').trim().toLowerCase();
      for (const card of nodeCatalog(raw,source).nodes) {
        const id = card.id;
        if (request.action==='node_describe' && id!==request.node_type) continue;
        const binding = bindings.get(id);
        if (binding?.mode!=='declared' || !isRegistered(id)) continue;
        const localized = localizeNodeCard(card,language);
        const declaration = language==='zh' ? binding.zh : binding.definition;
        const title = localized.title !== card.title ? localized.title : declaration.display_name || localized.title;
        const category = card.category.split('/').map(part=>nodeCategoryLabel(part,language)).join('/');
        definitions[id] = {...raw[id], display_name:title, category,
          description:declaration.description || localized.description,
          search_aliases:[...localized.aliases,localized.title,card.title,card.category,localized.description,category.split('/').slice(1).join(' / ')]};
        if (request.action==='node_describe') {
          if (!(await readNodeAvailability(request,[id]))(id)) throw new Error('NODE_SOFTWARE_UNAVAILABLE');
          const {inputs,outputs,extra_inputs,parameters,bundle,batch} = declaration;
          return { state:'completed', node_type:id, addable:true, source,
            preview_capability:[...inputs,...outputs].some(p=>p.preview),
            definition:{display_name:title,category,description:definitions[id].description,
              inputs,outputs,extra_inputs,parameters,bundle,batch} };
        }
        if (matchesNode(id,definitions[id],term)) candidates.push(id);
      }
      if (request.action==='node_describe') {
        if (typeof request.node_type==='string' && Object.hasOwn(raw,request.node_type) &&
            raw[request.node_type].python_module!==source) throw new Error('NODE_SOURCE_RESTRICTED');
        throw new Error('NODE_NOT_REGISTERED');
      }
      const warnings: {bundle:string;reason:string}[] = [];
      const isAvailable = await readNodeAvailability(request,candidates,warnings);
      return { state:'completed', ...searchExtensionNodes(definitions,source,isRegistered,isAvailable,request),
        ...(warnings.length ? {warnings} : {}) };
    }
    const target = current();
    if (!target) throw new Error('CANVAS_UNAVAILABLE');
    if (request.target_id !== undefined && request.target_id !== target.identity.target)
      throw new Error('CANVAS_TARGET_CHANGED');
    const meta = { target_id: target.identity.target, workflow_name: target.name, unsaved: target.modified,
      scope: target.scope, editable: target.editable };
    if (request.action === 'inspect' && request.summary === true) return { state: 'completed', ...meta };
    const currentRevision = revision(target);
    const ensureCurrent = (checkRevision = true) => {
      const active = current();
      if (active?.identity.target !== target.identity.target || request.target_id !== target.identity.target)
        throw new Error('CANVAS_TARGET_CHANGED');
      if (checkRevision && request.expected_revision !== undefined && revision(target) !== request.expected_revision)
        throw new Error('GRAPH_CONFLICT');
    };
    if (request.action === 'node_inspect') {
      ensureCurrent();
      const node = target.graph.nodes.find(item => Number(item.id) === request.node_id);
      if (!node) throw new Error('NODE_NOT_FOUND');
      const details = bundles.map(bundle => bundle.inspectNode?.(node)).find(Boolean);
      return { state: 'completed', ...meta, revision: currentRevision, node_id: request.node_id,
        preview_capability: Boolean(details),
        parameters: details ? details.parameters : describeNode(node).parameters,
        ...(details ? { private_source: details.source, private_formal: details.formal_id,
          private_result_scope: details.resultScope,
          private_provenance: details.provenance } : {}) };
    }
    if (request.action === 'workflow_run') {
      if (target.scope !== 'root') throw new Error('ROOT_GRAPH_REQUIRED');
      if (typeof request.command_id !== 'string') throw new Error('INVALID_CANVAS_COMMAND');
      const result = await runCanvas(host, request.command_id, ensureCurrent);
      return { ...result, ...(result.reused ? {} : { submitted_revision: currentRevision }) };
    }
    if (typeof request.action === 'string' && request.action.startsWith('workflow_')) {
      if (request.action === 'workflow_save' && target.scope !== 'root') throw new Error('ROOT_GRAPH_REQUIRED');
      const result = await workflowAction(host, request, () => {
        if (request.action === 'workflow_save') ensureCurrent();
        else if (current()?.identity.target !== target.identity.target) throw new Error('CANVAS_TARGET_CHANGED');
      });
      const active = current();
      return { state: 'completed', ...result, ...(active ? { target_id: active.identity.target,
        revision: revision(active), unsaved: active.modified ||
          host.extensionManager.workflow.activeWorkflow?.isTemporary === true } : {}) };
    }
    if (request.action === 'canvas_list_subgraphs' || request.action === 'canvas_open_subgraph') {
      const graphs = [{ graph_id: 'root', name: target.name, scope: 'root' }];
      const instances = new Map<string, SubgraphNode>();
      const collect = (graph: LGraph, parent_id: string) => {
        for (const node of graph.nodes) {
          if (!node.isSubgraphNode()) continue;
          const graph_id = parent_id + '/' + node.id;
          if (graph_id.split('/').length > 24) continue;
          instances.set(graph_id, node);
          graphs.push({ graph_id, parent_id, name: node.title, scope: 'subgraph' } as typeof graphs[number]);
          collect(node.subgraph, graph_id);
        }
      };
      collect(host.rootGraph, 'root');
      if (request.action === 'canvas_list_subgraphs') return { state: 'completed', ...meta, graphs };
      ensureCurrent();
      const id = request.graph_id;
      if (typeof id !== 'string' || (id !== 'root' && !instances.has(id))) throw new Error('SUBGRAPH_NOT_FOUND');
      host.canvas.setGraph(host.rootGraph);
      if (id !== 'root') {
        let parent = 'root';
        for (const part of id.split('/').slice(1)) {
          parent += '/' + part;
          const node = instances.get(parent)!;
          host.canvas.openSubgraph(node.subgraph, node);
        }
      }
      host.extensionManager.workflow.updateActiveGraph();
      const active = current();
      if (!active) throw new Error('CANVAS_UNAVAILABLE');
      return { state: 'completed', target_id: active.identity.target, revision: revision(active), scope: active.scope };
    }
    if (request.action === 'apply') {
      if (!target.editable) throw new Error('CANVAS_READ_ONLY');
      if (request.target_id !== target.identity.target || !currentRevision || currentRevision !== request.expected_revision)
        return { state: 'rejected', error: 'GRAPH_CONFLICT', ...meta, revision: currentRevision };
      let nodeAccess: ((id: string) => void) | undefined;
      const connection = socket;
      const addedTypes = Array.isArray(request.commands) ? request.commands.flatMap(edit =>
        isRecord(edit) && edit.action === 'add_node' && typeof edit.node_type === 'string' ? [edit.node_type] : []) : [];
      if (addedTypes.length) {
        const source = nodeSource();
        const definitions = await readNodeDefinitions(host);
        const owns = (id: string) => Object.hasOwn(definitions, id) && definitions[id].python_module === source;
        const isAvailable = await readNodeAvailability(request, addedTypes.filter(owns));
        nodeAccess = id => {
          if (!owns(id)) throw new Error('NODE_SOURCE_RESTRICTED');
          if (!isAvailable(id)) throw new Error('NODE_SOFTWARE_UNAVAILABLE');
        };
        if (connection !== socket || connection?.readyState !== WebSocket.OPEN)
          throw new Error('CANVAS_UNAVAILABLE');
        if (typeof request.expires_at !== 'number' || Date.now() > request.expires_at)
          throw new Error('CANVAS_COMMAND_EXPIRED');
        ensureCurrent();
        if (!current()?.editable) throw new Error('CANVAS_READ_ONLY');
      }
      const input = document.activeElement?.closest('input,textarea,select,[contenteditable="true"]');
      if (host.canvas.isDragging || (input && (host.canvasContainer?.contains(input) ||
        input.closest('.ap-inspector, .graphdialog'))))
        throw new Error('CANVAS_EDIT_IN_PROGRESS');
      const receipt = applyEdits(host, target.graph, request.commands, nodeAccess);
      const parameterNodes = new Set(receipt.results.filter(result => result.action === 'set_parameters'
        && isRecord(result.values) && Object.keys(result.values).length > 0).map(result => result.node_id));
      for (const node of target.graph.nodes) {
        if (!parameterNodes.has(Number(node.id))) continue;
        for (const bundle of bundles) {
          try { bundle.onNodeParametersApplied?.(node); }
          catch (error) { console.error('Could not request preview after applying node parameters', error); }
        }
      }
      return { ...receipt, ...meta, revision: revision(target) };
    }
    const query = request.action === 'find' && typeof request.query === 'string' ? request.query.toLocaleLowerCase() : '';
    const nodes = target.graph.nodes.filter(node => request.node_id !== undefined ? Number(node.id) === request.node_id
      : [node.title, node.comfyClass, node.type].some(value => value?.toLocaleLowerCase().includes(query))).map(describeNode);
    const links = target.graph.nodes.flatMap(node => (node.inputs ?? []).flatMap((_port, index) => {
      const link = inputLink(target.graph, node, index);
      return link ? [{ id: link.id, from: { node_id: link.origin_id, slot: link.origin_slot },
        to: { node_id: link.target_id, slot: link.target_slot } }] : [];
    }));
    return { state: 'completed', ...meta, revision: currentRevision, nodes,
      ...(request.action === 'inspect' ? { links } : {}) };
  }

  function connect() {
    const connection = new WebSocket(url);
    socket = connection;
    const mutations = new Set(['draft_save','draft_save_as','draft_update','draft_replace','draft_patch',
      'apply', 'workflow_new', 'workflow_open', 'workflow_save', 'workflow_rename',
      'workflow_delete', 'workflow_import', 'workflow_run', 'canvas_open_subgraph']);
    let writing = false;
    connection.onmessage = async event => {
      try {
        const request: unknown = JSON.parse(event.data);
        if (socket !== connection || !isRecord(request)) return;
        if (typeof request.session_id === 'string') {
          session = request.session_id;
          cache?.setConnection(connection);
          return;
        }
        if (isRecord(request.cache_result)) {
          cache?.acknowledge(connection, request.cache_result);
          return;
        }
        if (!session || typeof request.command_id !== 'string' || connection.readyState !== WebSocket.OPEN) return;
        const command_id = request.command_id;
        let result;
        try {
          if (typeof request.expires_at !== 'number' || Date.now() > request.expires_at) throw new Error('CANVAS_COMMAND_EXPIRED');
          if (typeof request.action === 'string' && mutations.has(request.action)) {
            if (writing) throw new Error('CANVAS_BUSY');
            writing = true;
            try { result = await handle(request); } finally { writing = false; }
          } else {
            result = await handle(request);
          }
        } catch (error) {
          result = error instanceof ApiError
            ? { state: 'rejected', error: error.code, request_id: error.requestId,
                stage: error.stage, reason_code: error.reasonCode }
            : { state: 'rejected', error: errorCode(error) };
        }
        if (connection.readyState !== WebSocket.OPEN) return;
        const response = JSON.stringify({ ...result, command_id });
        const limit = request.action === 'workflow_get' || request.action==='draft_get' ? 4 * 1024 * 1024 - 1 : 240 * 1024;
        connection.send(new TextEncoder().encode(response).length <= limit ? response
          : JSON.stringify({ command_id, state: mutations.has(String(request.action)) && result.state!=='rejected'
            ? 'unconfirmed' : 'rejected', error: 'CANVAS_RESULT_TOO_LARGE' }));
      } catch { /* The broker expires commands without a valid reply. */ }
    };
    connection.onclose = () => {
      session = '';
      cache?.setConnection();
      invalidate();
      reconnect = window.setTimeout(connect, 2000);
    };
  }
  window.addEventListener('pagehide', () => {
    clearTimeout(reconnect);
    if (socket) { socket.onclose = null; socket.close(); }
    session = '';
    cache?.setConnection();
    invalidate();
  });
  window.addEventListener('pageshow', () => {
    if (!socket || socket.readyState >= WebSocket.CLOSING) connect();
  });
  connect();
}
