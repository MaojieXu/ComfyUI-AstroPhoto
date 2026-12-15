import { afterEach, expect, test, vi } from 'vitest';
import { saveDraft, workflowAction } from '../../src/host/workflowActions';
import type { ComfyApp } from '../../src/host/comfy';

const content = JSON.stringify({ version: 0.4, nodes: [], links: [] });
const workflow = JSON.parse(content);
const revision = async () => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(content))),
  byte => byte.toString(16).padStart(2, '0')).join('');

afterEach(() => vi.restoreAllMocks());

test('workflow list preserves the validated limit and continuation cursor', async () => {
  const listUserDataFullInfo = vi.fn().mockResolvedValue([
    { path: 'beta.json', modified: 2 }, { path: 'alpha.json', modified: 1 },
  ]);
  const host = { api: { listUserDataFullInfo }, extensionManager: { workflow: {} } } as unknown as ComfyApp;
  const first = await workflowAction(host, { action: 'workflow_list', limit: 1 }, vi.fn());
  expect(first).toMatchObject({ items: [{ path: 'alpha.json' }], next_cursor: 'alpha.json' });
  const second = await workflowAction(host, { action: 'workflow_list', limit: 1, cursor: 'alpha.json' }, vi.fn());
  expect(second).toMatchObject({ items: [{ path: 'beta.json' }], next_cursor: null });
});

test.each(['workflow_import', 'workflow_save', 'workflow_rename', 'workflow_delete'] as const)(
  '%s reports completed file work when list synchronization fails', async action => {
    const failure = new Error('private sync failure');
    const log = vi.spyOn(console, 'error').mockImplementation(() => {});
    const syncWorkflows = vi.fn().mockRejectedValue(failure);
    const api = { fetchApi: vi.fn().mockResolvedValue(new Response('{}', { status: 200 })),
      getUserData: vi.fn().mockResolvedValue(new Response(content, { status: 200 })),
      moveUserData: vi.fn().mockResolvedValue(new Response('{}', { status: 200 })),
      deleteUserData: vi.fn().mockResolvedValue(new Response('{}', { status: 200 })) };
    const host = { api, rootGraph: { serialize: () => workflow },
      extensionManager: { workflow: { syncWorkflows, openWorkflows: [], getWorkflowByPath: vi.fn().mockReturnValue({ isPersisted: true }) } } } as unknown as ComfyApp;
    const result = await workflowAction(host, { action, path: 'old.json', new_path: 'new.json',
      workflow, expected_file_revision: await revision() }, vi.fn());
    expect(result).toMatchObject({ state: 'partial', sync_state: 'failed', error: 'WORKFLOW_SYNC_FAILED',
      path: action === 'workflow_rename' ? 'new.json' : 'old.json' });
    if (action === 'workflow_delete') expect(result).toMatchObject({ deleted: true });
    else expect(result).toMatchObject({ file_revision: await revision() });
    expect(syncWorkflows).toHaveBeenCalledOnce();
    expect(log).toHaveBeenCalledWith('AstroPhoto workflow list synchronization failed', failure);
    expect(Object.values(api).filter(mock => mock.mock.calls.length).length).toBe(action === 'workflow_import' || action === 'workflow_save' ? 1 : 2);
  },
);

test('successful file operation reports a synchronized list', async () => {
  const host = { api: { fetchApi: vi.fn().mockResolvedValue(new Response('{}', { status: 200 })) },
    extensionManager: { workflow: { syncWorkflows: vi.fn().mockResolvedValue(undefined),
      getWorkflowByPath: vi.fn().mockReturnValue({ isPersisted: true }) } } } as unknown as ComfyApp;
  await expect(workflowAction(host, { action: 'workflow_import', path: 'new.json', workflow }, vi.fn()))
    .resolves.toMatchObject({ state: 'completed', sync_state: 'synced', path: 'new.json' });
});

test.each(['workflow_import', 'workflow_save', 'workflow_rename', 'workflow_delete'] as const)(
  '%s reports an unconfirmed outcome when the file request loses its response', async action => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const syncWorkflows = vi.fn();
    const failed = vi.fn().mockRejectedValue(new TypeError('connection lost after sending'));
    const api = { fetchApi: failed,
      getUserData: vi.fn().mockResolvedValue(new Response(content, { status: 200 })),
      moveUserData: failed, deleteUserData: failed };
    const host = { api, rootGraph: { serialize: () => workflow },
      extensionManager: { workflow: { syncWorkflows, openWorkflows: [], getWorkflowByPath: vi.fn().mockReturnValue({ isPersisted: true }) } } } as unknown as ComfyApp;
    const result = await workflowAction(host, { action, path: 'old.json', new_path: 'new.json',
      workflow, expected_file_revision: await revision() }, vi.fn());
    expect(result).toMatchObject({ state: 'unconfirmed', error: 'WORKFLOW_RESULT_UNCONFIRMED',
      path: action === 'workflow_rename' ? 'new.json' : 'old.json' });
    expect(result).not.toHaveProperty('file_revision');
    if (action === 'workflow_import' || action === 'workflow_save')
      expect(result).toMatchObject({ intended_file_revision: await revision() });
    expect(syncWorkflows).not.toHaveBeenCalled();
    expect(failed).toHaveBeenCalledOnce();
  },
);

test('workflow file 5xx is unconfirmed while a 409 remains a definite conflict', async () => {
  const fetchApi = vi.fn().mockResolvedValueOnce(new Response('', { status: 500 }))
    .mockResolvedValueOnce(new Response('', { status: 409 }));
  const host = { api: { fetchApi },
    extensionManager: { workflow: { syncWorkflows: vi.fn() } } } as unknown as ComfyApp;
  const request = { action: 'workflow_import', path: 'new.json', workflow };
  await expect(workflowAction(host, request, vi.fn())).resolves.toMatchObject({ state: 'unconfirmed' });
  await expect(workflowAction(host, request, vi.fn())).rejects.toThrow('WORKFLOW_EXISTS');
});

test.each(['workflow_import', 'workflow_save', 'workflow_rename', 'workflow_delete'] as const)(
  '%s reports partial when the host silently retains the old list', async action => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const host = { api: { fetchApi: vi.fn().mockResolvedValue(new Response('{}')),
      getUserData: vi.fn().mockResolvedValue(new Response(content)),
      moveUserData: vi.fn().mockResolvedValue(new Response('{}')),
      deleteUserData: vi.fn().mockResolvedValue(new Response('{}')) },
    rootGraph: { serialize: () => workflow }, extensionManager: { workflow: {
      openWorkflows: [], syncWorkflows: vi.fn().mockResolvedValue(undefined),
      getWorkflowByPath: (path: string) => path === 'workflows/old.json' ? { isPersisted: true } : null,
    } } } as unknown as ComfyApp;
    const result = await workflowAction(host, { action, path: action === 'workflow_import' || action === 'workflow_save' ? 'new.json' : 'old.json',
      new_path: 'new.json', workflow, expected_file_revision: await revision() }, vi.fn());
    expect(result).toMatchObject({ state: 'partial', sync_state: 'failed', error: 'WORKFLOW_SYNC_FAILED' });
  },
);

test('a tab switch after persistence preserves the saved revision and failed association', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  const storeUserData = vi.fn().mockResolvedValue(new Response('{}'));
  const host = { api: {storeUserData}, rootGraph: {serialize: () => workflow}, extensionManager: {
    workflow: {activeWorkflow: {path:'workflows/old.json',isPersisted:true}, openWorkflows: [], syncWorkflows: vi.fn()},
  }} as unknown as ComfyApp;
  const guard = vi.fn().mockImplementationOnce(() => {}).mockImplementation(() => { throw new Error('CANVAS_TARGET_CHANGED'); });
  const result = await saveDraft(host,{action:'draft_save_as', path:'next.json'},guard);
  expect(result).toMatchObject({state:'partial', path:'next.json',file_revision:await revision(),sync_state:'failed'});
  expect(storeUserData).toHaveBeenCalledOnce();
});
