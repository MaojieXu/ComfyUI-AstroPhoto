import type { ComfyApp } from './comfy';
import { httpError, isRecord } from '../api/client';
import { workflowCache } from './workflowCache';

const prefix = 'workflows/';

export async function saveDraft(host:ComfyApp, request:Record<string,unknown>, guard:()=>void) {
  const store = host.extensionManager.workflow;
  const original = store.activeWorkflow;
  if (!original) throw new Error('CANVAS_UNAVAILABLE');
  const saveAs = request.action==='draft_save_as';
  if (!saveAs && (!original.isPersisted || !original.path.startsWith(prefix))) throw new Error('WORKFLOW_PATH_REQUIRED');
  const path = safePath(saveAs ? request.path : original.path.slice(prefix.length));
  const destination = prefix+path;
  if (store.openWorkflows.some(w=>w!==original && w.path.toLowerCase()===destination.toLowerCase()))
    throw new Error('WORKFLOW_OPEN');
  original.changeTracker?.prepareForSave();
  const data = host.rootGraph.serialize();
  const content = JSON.stringify(data);
  guard();
  let response:Response;
  try {
    response = await host.api.storeUserData(destination,content,{
      overwrite:!saveAs || request.overwrite===true, stringify:false, throwOnError:false, full_info:true,
    });
  } catch (error) {
    console.error('Workflow write response lost',error);
    return {state:'unconfirmed',path,error:'WORKFLOW_RESULT_UNCONFIRMED'};
  }
  if (response.status>=500) return {state:'unconfirmed',path,error:'WORKFLOW_RESULT_UNCONFIRMED'};
  check(response);
  const saved = {path,file_revision:await revision(content)};
  try {
    // syncWorkflows excludes temporary entries, including a first save to the same name.
    if (original.isTemporary && original.path===destination) {
      const info:unknown = await response.json();
      if (!isRecord(info) || info.path!==destination || typeof info.size!=='number' || info.size<0 ||
          typeof info.modified!=='number') throw new Error('WORKFLOW_METADATA_INVALID');
      original.lastModified=info.modified;
      original.size=info.size;
    }
    await store.syncWorkflows();
    guard();
    const target = store.getWorkflowByPath(destination);
    if (!target?.isPersisted || store.activeWorkflow!==original) throw new Error('WORKFLOW_SYNC_FAILED');
    if (target!==original) {
      await target.load();
      guard();
      const current = await store.openWorkflow(target);
      workflowCache(host)!.rebind(original,current);
      await store.closeWorkflow(original);
    }
    target.content=target.originalContent=content;
    target.changeTracker?.reset(JSON.parse(content));
    target.isModified=false;
    target.changeTracker?.captureCanvasState();
    return {...saved,sync_state:'synced',modified:target.isModified};
  } catch (error) {
    console.error('Workflow written, association or list not synchronized',error);
    return {...saved,state:'partial',sync_state:'failed',error:'WORKFLOW_SYNC_FAILED'};
  }
}
const reserved = /^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)/i;
function safePath(value: unknown, folder = false): string {
  if (typeof value !== 'string' || value.length > 240 || (!folder && !value.endsWith('.json')) ||
      value.split('/').some(part => !part || part.startsWith('.') || /[\\:%<>?"|*]|[ .]$/.test(part) ||
        [...part].some(char => char.charCodeAt(0) < 32) || reserved.test(part))) throw new Error('INVALID_WORKFLOW_PATH');
  return value;
}

function document(value: unknown) {
  if (!isRecord(value) || !Array.isArray(value.nodes) || !value.nodes.every(node =>
    isRecord(node) && (typeof node.id === 'number' || typeof node.id === 'string') && typeof node.type === 'string') ||
    ![0.4, 1].includes(Number(value.version)) ||
    (value.links != null && !Array.isArray(value.links))) throw new Error('INVALID_WORKFLOW_DOCUMENT');
  return value;
}

async function revision(content: string) {
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(content));
  return Array.from(new Uint8Array(hash), value => value.toString(16).padStart(2, '0')).join('');
}

function check(response: Response) {
  if (response.status === 404) throw new Error('WORKFLOW_NOT_FOUND');
  if (response.status === 409) throw new Error('WORKFLOW_EXISTS');
  if (!response.ok) throw new Error('WORKFLOW_HTTP_ERROR');
  return response;
}

export async function workflowAction(host: ComfyApp, request: Record<string, unknown>, guard: () => void) {
  const store = host.extensionManager.workflow;
  const { action } = request;
  const synchronize = async (present?: string, absent?: string, previouslyPresent = true) => {
    try {
      await store.syncWorkflows();
      if ((present && !store.getWorkflowByPath(prefix + present)?.isPersisted) ||
          (absent && (!previouslyPresent || store.getWorkflowByPath(prefix + absent)?.isPersisted))) {
        throw new Error('Workflow list does not reflect the file operation');
      }
      return { state: 'completed' as const, sync_state: 'synced' as const };
    } catch (error) {
      console.error('AstroPhoto workflow list synchronization failed', error);
      return { state: 'partial' as const, sync_state: 'failed' as const, error: 'WORKFLOW_SYNC_FAILED' };
    }
  };
  const attemptFileChange = async (send: () => Promise<Response>) => {
    try {
      return await send();
    } catch (error) {
      console.error('AstroPhoto workflow file operation is unconfirmed', error);
      return undefined;
    }
  };
  const read = async (path: string) => {
    const content = await check(await host.api.getUserData(prefix + path, { cache: 'no-store' })).text();
    return { path, content, file_revision: await revision(content) };
  };
  if (action === 'workflow_list') {
    const folder = request.folder === undefined ? '' : safePath(request.folder, true) + '/';
    const query = (request.query as string | undefined)?.toLocaleLowerCase() ?? '';
    const cursor = (request.cursor as string | undefined) ?? '';
    const limit = (request.limit as number | undefined) ?? 50;
    const files = await host.api.listUserDataFullInfo('workflows');
    const matching = files.flatMap(file => {
      const path = file.path.replaceAll('\\', '/');
      try { safePath(path); } catch { return []; }
      return path.startsWith(folder) && path > cursor && path.toLocaleLowerCase().includes(query)
        ? [{ path, name: path.split('/').at(-1), modified: file.modified }] : [];
    }).sort((a, b) => a.path < b.path ? -1 : a.path === b.path ? 0 : 1);
    return { items: matching.slice(0, limit), next_cursor: matching.length > limit ? matching[limit - 1].path : null };
  }
  if (action === 'workflow_new') {
    guard();
    const graph = { version: 0.4, last_node_id: 0, last_link_id: 0, nodes: [], links: [], groups: [], config: {}, extra: {} };
    const draft = store.createNewTemporary(undefined, graph);
    await host.loadGraphData(graph, true, true, draft);
    return { unsaved: true };
  }
  const path = safePath(request.path);
  if (action === 'workflow_get') {
    const saved = await read(path);
    return { path, workflow: document(JSON.parse(saved.content)), file_revision: saved.file_revision };
  }
  if (action === 'workflow_open') {
    const existing = store.openWorkflows.find(item => item.path === prefix + path && item.isPersisted);
    if (!existing) await store.syncWorkflows();
    const item = existing ?? store.getWorkflowByPath(prefix + path);
    if (!item?.isPersisted) throw new Error('WORKFLOW_NOT_FOUND');
    if (!store.isActive(item)) {
      const graph = item.activeState ?? document(JSON.parse((await read(path)).content));
      guard();
      await host.loadGraphData(graph as Parameters<ComfyApp['loadGraphData']>[0], true, true, item);
    }
    return { path };
  }
  if (action === 'workflow_save' || action === 'workflow_import') {
    if (request.mode === 'overwrite') throw new Error('WORKFLOW_OVERWRITE_UNAVAILABLE');
    if (action === 'workflow_save') guard();
    const data = action === 'workflow_save' ? host.rootGraph.serialize() : document(request.workflow);
    const content = JSON.stringify(data);
    const file_revision = await revision(content);
    // Do not switch tabs after saving, so an existing dirty draft stays intact.
    const response = await attemptFileChange(() => host.api.fetchApi('/astrophoto/v1/canvas/workflows', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-AstroPhoto-Local': '1' },
      body: JSON.stringify({ path, content }),
    }));
    if (!response || response.status >= 500) {
      const error = response && await httpError(response);
      return { state: 'unconfirmed' as const, error: 'WORKFLOW_RESULT_UNCONFIRMED', path,
        intended_file_revision: file_revision, request_id: error?.requestId,
        stage: error?.stage, reason_code: error?.reasonCode };
    }
    if (!response.ok) {
      const error = await httpError(response);
      if (error.code === 'http') check(response);
      throw error;
    }
    return { path, file_revision, ...await synchronize(path) };
  }
  if (action === 'workflow_rename' || action === 'workflow_delete') {
    const saved = await read(path);
    if (saved.file_revision !== request.expected_file_revision) throw new Error('FILE_CONFLICT');
    const newPath = action === 'workflow_rename' ? safePath(request.new_path) : undefined;
    const open = new Set(store.openWorkflows.filter(item => item.isPersisted)
      .map(item => item.path.normalize('NFC').toLocaleLowerCase()));
    if ([path, ...(newPath ? [newPath] : [])].some(candidate => open.has((prefix + candidate).normalize('NFC').toLocaleLowerCase())))
      throw new Error('WORKFLOW_OPEN');
    if (newPath) {
      const response = await attemptFileChange(() => host.api.moveUserData(prefix + path, prefix + newPath, { overwrite: false }));
      if (!response || response.status >= 500) return { state: 'unconfirmed' as const,
        error: 'WORKFLOW_RESULT_UNCONFIRMED', path: newPath, source_path: path };
      check(response);
      return { path: newPath, file_revision: saved.file_revision, ...await synchronize(newPath, path) };
    }
    if (!store.getWorkflowByPath(prefix + path)?.isPersisted) await store.syncWorkflows();
    const previouslyPresent = !!store.getWorkflowByPath(prefix + path)?.isPersisted;
    const response = await attemptFileChange(() => host.api.deleteUserData(prefix + path));
    if (!response || response.status >= 500) return { state: 'unconfirmed' as const, error: 'WORKFLOW_RESULT_UNCONFIRMED', path };
    check(response);
    return { path, deleted: true, ...await synchronize(undefined, path, previouslyPresent) };
  }
  throw new Error('INVALID_CANVAS_COMMAND');
}
