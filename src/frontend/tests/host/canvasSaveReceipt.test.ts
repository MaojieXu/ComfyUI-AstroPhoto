import { afterEach, expect, test, vi } from 'vitest';
import { startCanvasBridge } from '../../src/host/canvasBridge';
import type { ComfyApp } from '../../src/host/comfy';

const saved = vi.hoisted(() => ({
  state:'partial', path:'saved.json', canvas_id:'A', sync_state:'failed',
  error:'WORKFLOW_SYNC_FAILED', file_revision:'a'.repeat(64),
}));
vi.mock('../../src/host/onlineCanvas', () => ({onlineCanvas: async () => saved}));
vi.mock('../../src/host/workflowCache', () => ({workflowCache: () => undefined}));

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test('the bridge forwards a persisted partial save without inspecting a replacement tab', async () => {
  const send = vi.fn();
  let receive!: (event: {data:string}) => Promise<void>;
  vi.stubGlobal('WebSocket', class {
    static OPEN = 1;
    readyState = 1;
    send = send;
    set onmessage(handler: typeof receive) { receive = handler; }
  });
  vi.spyOn(window, 'addEventListener').mockImplementation(() => {});
  const host = {api:{apiURL:(path:string)=>path},isGraphReady:false} as unknown as ComfyApp;
  startCanvasBridge(host,[],()=> '');
  await receive({data: JSON.stringify({session_id:'page'})});
  await receive({data: JSON.stringify({action:'draft_save_as',canvas_id:'A',command_id:'save',
    expires_at:Date.now()+5000})});
  expect(send).toHaveBeenCalledOnce();
  expect(JSON.parse(send.mock.calls[0][0])).toEqual({...saved,command_id:'save'});
});
