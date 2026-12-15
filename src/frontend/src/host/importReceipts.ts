import { shallowReactive, toRaw } from 'vue';
import { trackImport } from '@/features/tasks/taskState';
import type { ComfyApp } from './comfy';

type Workflow = NonNullable<ComfyApp['extensionManager']['workflow']['activeWorkflow']>;
type Submission = { status: 'pending' | 'unconfirmed' } | { status: 'submitted'; operation: string };
type Results = Map<string, Submission>;
const results = new WeakMap<Workflow, Results>();

export function workflowImports(workflow: Workflow) {
  const owner = toRaw(workflow);
  let rows = results.get(owner);
  if (!rows) {
    rows = shallowReactive(new Map<string, Submission>());
    results.set(owner, rows);
  }
  return rows;
}

type Run = { rows: Results; nodes: Set<string> };
type Update = (run: Run) => void;

/** Associate host queue receipts with the workflow that produced the prompt. */
export function bindImportReceipts(host: ComfyApp) {
  const owners = new WeakMap<object, Workflow>();
  const runs = new Map<string, Run>();
  const early = new Map<string, Update[]>();
  let submitting = 0;
  let executing = '';
  // Capture before graph serialization yields. promptQueued has no prompt_id.
  const build = host.graphToPrompt;
  host.graphToPrompt = async graph => {
    const owner = host.extensionManager.workflow.activeWorkflow;
    const prompt = await build.call(host, graph);
    if (owner) owners.set(prompt.output, owner);
    return prompt;
  };

  const queue = host.api.queuePrompt;
  host.api.queuePrompt = async (number, data, options) => {
    const owner = owners.get(data.output);
    if (!owner) return queue.call(host.api, number, data, options);
    const nodes = new Set<string>();
    for (const id in data.output) {
      const type = data.output[id].class_type;
      if (type === 'AstroPhotoCollectFolder' || type === 'AstroPhotoCollectResult') nodes.add(id);
    }
    if (!nodes.size) return queue.call(host.api, number, data, options);
    submitting++;
    try {
      const result = await queue.call(host.api, number, data, options);
      const id = result.prompt_id;
      if (id) {
        const run = { rows: workflowImports(owner), nodes };
        runs.set(id, run);
        for (const update of early.get(id) ?? []) update(run);
        early.delete(id);
      }
      return result;
    } finally {
      if (--submitting === 0) early.clear();
    }
  };

  // The WebSocket can deliver a very fast execution before POST /prompt returns.
  function dispatch(id: string, update: Update) {
    if (!id) return;
    const run = runs.get(id);
    if (run) update(run);
    else if (submitting) {
      const updates = early.get(id) ?? [];
      updates.push(update);
      early.set(id, updates);
    }
  }
  host.api.addEventListener('execution_start', event => { executing = event.detail.prompt_id; });
  host.api.addEventListener('executing', event => {
    if (event.detail == null) return;
    const node = String(event.detail);
    dispatch(executing, ({ rows, nodes }) => {
      if (nodes.has(node)) rows.set(node, { status: 'pending' });
    });
  });
  host.api.addEventListener('executed', event => {
    const { prompt_id, node, output } = event.detail;
    const key = String(node);
    const jobs = output?.astrophoto_import_task;
    const id = Array.isArray(jobs) && jobs.length === 1 ? jobs[0] : null;
    dispatch(prompt_id, ({ rows, nodes }) => {
      if (!nodes.has(key)) return;
      if (typeof id === 'string' && /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(id)) {
        rows.set(key, { status: 'submitted', operation: id });
        trackImport(id);
      } else rows.set(key, { status: 'unconfirmed' });
    });
  });
  function finish(id: string) {
    if (executing === id) executing = '';
    dispatch(id, ({ rows, nodes }) => {
      for (const node of nodes) {
        if (rows.get(node)?.status === 'pending') rows.set(node, { status: 'unconfirmed' });
      }
      runs.delete(id);
    });
  }
  for (const event of ['execution_success','execution_error','execution_interrupted'] as const) {
    host.api.addEventListener(event, message => finish(message.detail.prompt_id));
  }
  host.api.addEventListener('reconnecting', () => {
    if (executing) finish(executing);
    early.clear();
  });
}
