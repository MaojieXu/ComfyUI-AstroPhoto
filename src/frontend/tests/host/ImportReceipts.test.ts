import { expect,test,vi } from 'vitest';
import { bindImportReceipts,workflowImports } from '../../src/host/importReceipts';

test.each([true,false])('same node ID belongs to the workflow that serialized it, early = %s',async early=>{
  const first={}, second={}, workflow={activeWorkflow:first};
  const result=Promise.withResolvers<{prompt_id:string}>();
  const api=Object.assign(new EventTarget(),{queuePrompt:vi.fn(()=>result.promise)});
  const send=api.queuePrompt;
  const host={extensionManager:{workflow},api,graphToPrompt:async()=>({output:{12:{class_type:'AstroPhotoCollectResult',
    inputs:{catalog:JSON.stringify({catalog:{name:'A',kind:'image_result'}})}}}})};
  bindImportReceipts(host as never);
  const graph=host.graphToPrompt();
  workflow.activeWorkflow=second;
  const request=api.queuePrompt(0,await graph);
  await vi.waitFor(()=>expect(send).toHaveBeenCalledOnce());
  const prompt_id='abc', operation='12345678-1234-1234-1234-123456789abc';
  if (!early) { result.resolve({prompt_id}); await request; }
  api.dispatchEvent(new CustomEvent('executed',{detail:{prompt_id,node:'12',output:{astrophoto_import_task:[operation]}}}));
  result.resolve({prompt_id}); await request;
  expect(workflowImports(first).get('12')).toEqual({status:'submitted',operation});
  expect(workflowImports(second).size).toBe(0);
});

test.each(['live','finished','early','terminal','missed'])('disconnect keeps the original prompt owner (%s)',async mode=>{
  const activeWorkflow={};
  const prompt_id='job1', operation='12345678-1234-1234-1234-123456789abc';
  const output={astrophoto_import_task:[operation]};
  const reply=Promise.withResolvers<{prompt_id:string}>();
  const send=vi.fn(()=>reply.promise);
  let finished=mode==='finished';
  const read=vi.fn(async()=>Response.json({id:prompt_id,status:finished?'completed':'in_progress',outputs:{12:output}}));
  const api=Object.assign(new EventTarget(),{queuePrompt:send,fetchApi:read});
  const host={extensionManager:{workflow:{activeWorkflow}},api,graphToPrompt:async()=>({output:{12:{
    class_type:'AstroPhotoCollectResult',inputs:{catalog:JSON.stringify({catalog:{name:'A',kind:'image_result'}})}}}})};
  bindImportReceipts(host as never);
  const submit=api.queuePrompt(0,await host.graphToPrompt());
  await vi.waitFor(()=>expect(send).toHaveBeenCalledOnce());
  if (mode!=='early') { reply.resolve({prompt_id}); await submit; }
  const executed=()=>api.dispatchEvent(new CustomEvent('executed',{detail:{prompt_id,node:'12',output}}));
  api.dispatchEvent(new CustomEvent('execution_start',{detail:{prompt_id}}));
  if (mode==='early') executed();
  api.dispatchEvent(new Event('reconnecting'));
  api.dispatchEvent(new Event('reconnected'));
  reply.resolve({prompt_id});
  await submit;
  if(mode==='live') executed();
  if(mode==='missed') finished=true;
  if(mode==='terminal') {
    api.dispatchEvent(new CustomEvent('execution_success',{detail:{prompt_id}}));
    finished=true;
  }
  await vi.waitFor(()=>expect(workflowImports(activeWorkflow).get('12')).toEqual({status:'submitted',operation}),{timeout:3500});
  if(mode==='missed') expect(read).toHaveBeenCalledTimes(2);
  if(mode!=='early') expect(read).toHaveBeenCalledWith('/jobs/job1');
  expect(send).toHaveBeenCalledOnce();
});

test.each([['A','B'],['B','A']])('recovering %s then %s keeps the newest submission', async(first,last)=>{
  const workflow={activeWorkflow:{}};
  const history={A:Promise.withResolvers<Response>(),B:Promise.withResolvers<Response>()};
  const operations={A:'aaaaaaaa-1234-1234-1234-123456789abc',B:'bbbbbbbb-1234-1234-1234-123456789abc'};
  const api=Object.assign(new EventTarget(),{
    queuePrompt:vi.fn().mockResolvedValueOnce({prompt_id:'A'}).mockResolvedValueOnce({prompt_id:'B'}),
    fetchApi:vi.fn(path=>history[path.slice(-1)].promise),
  });
  const host={extensionManager:{workflow},api,graphToPrompt:async()=>({output:{12:{
    class_type:'AstroPhotoCollectResult',inputs:{catalog:JSON.stringify({catalog:{name:'M42',kind:'image_result'}})}}}})};
  bindImportReceipts(host as never);
  for(let i=0;i<2;i++) await api.queuePrompt(0,await host.graphToPrompt());
  api.dispatchEvent(new Event('reconnecting'));
  api.dispatchEvent(new Event('reconnected'));
  for(const id of [first,last]){
    history[id].resolve(Response.json({id,status:'completed',outputs:{12:{astrophoto_import_task:[operations[id]]}}}));
    await new Promise(resolve=>setTimeout(resolve,10));
  }
  expect(workflowImports(workflow.activeWorkflow).get('12')).toEqual({status:'submitted',operation:operations.B});
  expect(api.fetchApi).toHaveBeenCalledTimes(2);
});
