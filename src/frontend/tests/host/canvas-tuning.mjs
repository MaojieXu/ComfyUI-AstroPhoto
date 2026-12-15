import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { readFile } from 'node:fs/promises';

const url = process.env.COMFYUI_TEST_URL;
assert(url && ['127.0.0.1', 'localhost'].includes(new URL(url).hostname));
const mcpUrl = process.env.ASTROPHOTO_TEST_MCP_URL || 'http://127.0.0.1:8765/mcp';
assert.equal(new URL(mcpUrl).hostname, '127.0.0.1');
let sessionId;
let next = 0;
async function rpc(method, params, notification = false) {
  const id = notification ? undefined : ++next;
  const response = await fetch(mcpUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json, text/event-stream',
      ...(sessionId ? { 'Mcp-Session-Id': sessionId } : {}),
      'MCP-Protocol-Version': '2025-11-25',
    },
    body: JSON.stringify({ jsonrpc: '2.0', ...(id === undefined ? {} : { id }), method, params }),
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw new Error(`${method}: HTTP ${response.status}`);
  sessionId = response.headers.get('mcp-session-id') || sessionId;
  if (notification) return;
  const text = await response.text();
  const payload = response.headers.get('content-type')?.includes('text/event-stream')
    ? text.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n')
    : text;
  const reply = JSON.parse(payload);
  if (reply.id !== id) throw new Error(`${method}: unexpected response id`);
  if (reply.error) throw new Error(JSON.stringify(reply.error));
  return reply.result;
}
async function closeMcp() {
  if (sessionId) {
    const response = await fetch(mcpUrl, { method: 'DELETE', headers: {
      'Mcp-Session-Id': sessionId, 'MCP-Protocol-Version': '2025-11-25',
    }, signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`MCP disconnect: HTTP ${response.status}`);
  }
}
async function tool(name, args = {}, raw = false) {
  const result = await rpc('tools/call', { name: 'call_tool', arguments: { name, arguments: args } });
  if (result.isError) throw new Error(result.content[0]?.text);
  if (raw) return result;
  return result.structuredContent ?? JSON.parse(result.content[0].text);
}

// User supplies an isolated foreground FileSource → MultiplyPixels → Result draft.
const canvas_id=process.env.ASTROPHOTO_TEST_CANVAS;
const node_id=Number(process.env.ASTROPHOTO_TEST_NODE);
assert(canvas_id && Number.isSafeInteger(node_id));
const target={canvas_id,node_id,port:'result',stretch:'none'};
async function observe(name,args,count){
  const reply=await tool(name,args,true);
  const images=reply.content.filter(block=>block.type==='image');
  assert.equal(images.length,count);
  for(const image of images){
    assert.equal(image.mimeType,'image/png');
    assert.equal(Buffer.from(image.data,'base64').subarray(0,8).toString('hex'),'89504e470d0a1a0a');
  }
  console.log(reply.structuredContent);
  return reply.structuredContent;
}
try {
  await rpc('initialize',{protocolVersion:'2025-11-25',capabilities:{},clientInfo:{name:'tuning-test',version:'1'}});
  await rpc('notifications/initialized',{},true);
  const node=await tool('node_inspect',{canvas_id,node_id});
  assert.equal(node.parameters.factor,2);
  const first=await observe('node_preview',target,1);
  assert.equal(first.best,first.current);
  for(const factor of [3,4]){
    const edit=await tool('node_update',{canvas_id,node_id,parameters:{factor},command_id:randomUUID()});
    assert.equal(edit.state,'completed');
    const pair=await observe('node_compare',{...target,frame_id:first.frame_id},2);
    assert.deepEqual(pair.images.map(row=>row.side),['best','current']);
    assert.equal(pair.images[1].parameters.factor,factor);
    const decision=await tool('node_decide',{canvas_id,node_id,port:'result',frame_id:first.frame_id,
      best:pair.best,current:pair.current,choice:factor===3?'accept_current':'keep_best',
      ...(factor===4?{finish:true,tuned_parameters:['factor'],command_id:randomUUID()}:{})});
    assert.equal(decision.finished,factor===4);
  }
  assert.equal((await tool('node_inspect',{canvas_id,node_id})).parameters.factor,3);
  const {revision}=await tool('workflow_get',{canvas_id});
  const request_id=randomUUID();
  console.log({request_id});
  const receipt=await tool('workflow_run',{canvas_id,revision,request_id});
  assert.equal(receipt.task_id,request_id);
  for(let attempt=0;attempt<60;attempt++){
    const status=await tool('workflow_status',{request_id});
    if(status.state==='completed'){
      const item=status.outputs.find(row=>row.node_id===String(node_id)&&row.port==='result');
      const file=await tool('artifact_get',{artifact_id:item.artifact_id});
      assert.equal(file.availability,'available');
      assert.equal((await readFile(file.metadata.path)).subarray(0,8).toString(),'SIMPLE  ');
      console.log({request_id,artifact:item.artifact_id});
      break;
    }
    assert(['pending','in_progress','unknown'].includes(status.state)&&attempt<59);
    await new Promise(resolve=>setTimeout(resolve,500));
  }
} finally {await closeMcp();}
