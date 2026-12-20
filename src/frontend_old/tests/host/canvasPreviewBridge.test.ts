import { afterEach, expect, test, vi } from 'vitest';
import { startCanvasBridge } from '../../src/host/canvasBridge';
import type { ComfyApp } from '../../src/host/comfy';

vi.mock('../../src/host/workflowCache', () => ({
  workflowCache: () => ({loading:{value:false},setConnection:vi.fn(),canvases:()=>[{active:true,canvas_id:'A'}]})
}));
vi.mock('../../src/host/onlineCanvas', () => ({
  onlineCanvas: async (_host: unknown, request: {action:string;size:number;command_id:string}) =>
    request.action==='draft_run' ? {state:'completed',task_id:request.command_id,canvas_id:'A'} :
      {state:'completed',canvas_id:'A',graph:{input:'x'.repeat(request.size)},sequence:1,binning:2,node_id:1}
}));

afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();});

test('capability, snapshot budget, expiry, run receipt and retired command rejection',async()=>{
  const send = vi.fn();
  let receive!: (event:{data:string})=>Promise<void>;
  vi.stubGlobal('WebSocket',class {
    constructor(url:URL){expect(url.searchParams.get('scoped_nodes')).toBe('4');}
    static OPEN=1;
    readyState=1;
    send=send;
    set onmessage(handler:typeof receive){receive=handler;}
  });
  vi.spyOn(window,'addEventListener').mockImplementation(()=>{});
  const graph={nodes:[],groups:[],serialize:()=>({})};
  const host={api:{apiURL:(path:string)=>path},rootGraph:graph,canvasOrUndefined:{graph},
    extensionManager:{workflow:{activeWorkflow:{}}},isGraphReady:true} as unknown as ComfyApp;
  startCanvasBridge(host,[],()=> '');
  await receive({data:JSON.stringify({session_id:'session'})});
  async function invoke(action:string,size=0,expires_at=Date.now()+5000){
    send.mockClear();
    await receive({data:JSON.stringify({action,size,expires_at,canvas_id:'A',command_id:'id'})});
    expect(send).toHaveBeenCalledOnce();
    return JSON.parse(send.mock.calls[0][0]);
  }
  expect(await invoke('draft_preview',300000)).toMatchObject({revision:expect.any(String),sequence:1,state:'completed'});
  expect(await invoke('draft_preview',4*1024*1024)).toMatchObject({error:'CANVAS_RESULT_TOO_LARGE'});
  expect(await invoke('draft_preview',0,0)).toMatchObject({error:'CANVAS_COMMAND_EXPIRED'});
  expect(await invoke('apply')).toMatchObject({error:'INVALID_CANVAS_COMMAND'});
  expect(await invoke('draft_run')).toEqual({state:'completed',canvas_id:'A',task_id:'id',command_id:'id'});
});
