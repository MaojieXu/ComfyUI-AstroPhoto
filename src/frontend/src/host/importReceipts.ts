import { isRecord } from '@/api/client';
import { checkImports, importTargets } from './importPreflight';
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

type Run = { order: number; rows: Results; nodes: Set<string>; interrupted: boolean; terminal?: boolean };
type Update = (run: Run) => void;

/** Associate host queue receipts with the workflow that produced the prompt. */
export const validatedPrompts = new WeakSet<object>();

export function bindImportReceipts(host: ComfyApp, t:(key:string)=>string = key=>key) {
  const owners = new WeakMap<object, Workflow>();
  const runs = new Map<string, Run>();
  const early = new Map<string, Update[]>();
  let submitting = 0;
  let sequence = 0;
  const published = new WeakMap<Results,Map<string,number>>();
  function publish(run:Run,node:string,value:Submission) {
    const latest = published.get(run.rows) ?? new Map<string,number>();
    if ((latest.get(node) ?? 0) > run.order) return;
    published.set(run.rows,latest);
    latest.set(node,run.order);
    run.rows.set(node,value);
  }
  let offline = false;
  let disconnects = 0;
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
    const nodes = new Set(importTargets(data.output,options?.partialExecutionTargets));
    if (nodes.size && !validatedPrompts.delete(data.output)) await checkImports(data.output,[...nodes],t);
    if (!owner || !nodes.size) return queue.call(host.api, number, data, options);
    const order = ++sequence;
    const started = disconnects;
    submitting++;
    try {
      const result = await queue.call(host.api, number, data, options);
      const id = result.prompt_id;
      if (id) {
        const run: Run = { order, rows: workflowImports(owner), nodes, interrupted: started !== disconnects };
        runs.set(id, run);
        for (const update of early.get(id) ?? []) update(run);
        early.delete(id);
        if (run.interrupted && !offline && nodes.size && runs.has(id) && !run.terminal) void recover(id,run);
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
    dispatch(executing, run => {
      if (run.nodes.has(node)) publish(run,node, { status: 'pending' });
    });
  });
  host.api.addEventListener('executed', event => {
    const { prompt_id, node, output } = event.detail;
    const key = String(node);
    dispatch(prompt_id, run => {
      receive(run,key,output?.astrophoto_import_task);
      if (!run.nodes.size) runs.delete(prompt_id);
    });
  });

  function receive(run:Run, key:string, jobs:unknown) {
    if (!run.nodes.delete(key)) return;
    const id = Array.isArray(jobs) && jobs.length === 1 ? jobs[0] : null;
    if (typeof id === 'string' && /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(id)) {
      publish(run,key, { status: 'submitted', operation: id });
      trackImport(id);
    } else publish(run,key, { status: 'unconfirmed' });
  }

  // Reconcile by original prompt only. A terminal event can precede history publication.
  async function recover(id:string,run:Run) {
    const generation = disconnects;
    const terminal = run.terminal;
    const current = () => !offline && disconnects===generation && runs.get(id)===run && run.terminal===terminal;
    for (const delay of [0,250,750,1500,3000]) {
      if (delay) await new Promise(resolve=>setTimeout(resolve,delay));
      if (!current()) return;
      try {
        const response = await host.api.fetchApi('/jobs/'+encodeURIComponent(id));
        if (!response.ok) throw new Error('HTTP '+response.status);
        const entry:unknown = await response.json();
        if (!current()) return;
        if (!isRecord(entry) || entry.id!==id) throw new Error('Mismatched ComfyUI job receipt');
        if (entry.status==='pending' || entry.status==='in_progress') {
          if (!terminal) {
            // The terminal event itself may have been missed before history caught up.
            window.setTimeout(() => {
              if (current() && run.nodes.size) void recover(id,run);
            }, 1200);
            return;
          }
          continue;
        }
        if (!['completed','failed','cancelled'].includes(String(entry.status))) throw new Error('Invalid ComfyUI job state');
        for (const node of run.nodes) {
          const output = isRecord(entry.outputs) ? entry.outputs[node] : undefined;
          receive(run,node,isRecord(output) ? output.astrophoto_import_task : undefined);
        }
        runs.delete(id);
        return;
      } catch (error) {
        if (current()) console.warn('AstroPhoto could not recover import receipts for prompt',id,error);
      }
    }
    if (!current()) return;
    for (const node of run.nodes) publish(run,node,{status:'unconfirmed'});
    if (terminal) runs.delete(id);
  }
  function finish(id: string) {
    if (executing === id) executing = '';
    dispatch(id, run => {
      for (const node of run.nodes) {
        if (run.rows.get(node)?.status === 'pending') publish(run,node,{status:'unconfirmed'});
      }
      if (!run.interrupted || !run.nodes.size) {
        runs.delete(id);
        return;
      }
      run.terminal = true;
      if (!offline) void recover(id,run);
    });
  }
  for (const event of ['execution_success','execution_error','execution_interrupted'] as const) {
    host.api.addEventListener(event, message => finish(message.detail.prompt_id));
  }
  host.api.addEventListener('reconnecting', () => {
    offline = true;
    disconnects++;
    // Keep ownership and early events until an actual terminal event or history receipt.
    for (const run of runs.values()) run.interrupted = true;
    dispatch(executing, run=>{
      for (const node of run.nodes) publish(run,node,{status:'unconfirmed'});
    });
  });
  host.api.addEventListener('reconnected', () => {
    offline = false;
    for (const [id,run] of runs) {
      if (!run.nodes.size) runs.delete(id);
      else void recover(id,run);
    }
  });
}
