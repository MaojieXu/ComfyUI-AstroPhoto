import assert from 'node:assert/strict';
import { randomUUID, createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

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
    sessionId = undefined;
  }
}
async function tool(name, args = {}, raw = false) {
  const result = await rpc('tools/call', { name: 'call_tool', arguments: { name, arguments: args } });
  if (result.isError) throw new Error(result.content[0]?.text);
  if (raw) return result;
  return result.structuredContent ?? JSON.parse(result.content[0].text);
}


export { url, tool, closeMcp };
export async function connect() {
  await rpc('initialize',{protocolVersion:'2025-11-25',capabilities:{},clientInfo:{name:'phase3-test',version:'1'}});
  await rpc('notifications/initialized',{},true);
  const list = await rpc('tools/list',{});
  assert.equal(list.tools.length,4);
  for (const name of ['usage_guide','list_tool_categories','list_category_tools']) {
    const reply = await rpc('tools/call',{name,arguments:name === 'list_category_tools' ? {category:'workflow'} : {}});
    assert(!reply.isError);
    if (name === 'list_category_tools') {
      const catalog = reply.structuredContent ?? JSON.parse(reply.content[0].text);
      const names = catalog.tools.map(t=>t.name);
      assert.equal(names.length,26,'Refresh the development host before running this script');
      for (const key of ['node_preview','node_compare','node_decide']) assert(names.includes(key));
    }
  }
}

function check(args,input) {
  const python = fileURLToPath(new URL(process.platform === 'win32' ? '../../../../.venv/Scripts/python.exe'
    : '../../../../.venv/bin/python',import.meta.url));
  const script = fileURLToPath(new URL('../../../../tests/host/canvas_samples.py',import.meta.url));
  execFileSync(python,[script,...args.map(String)],{input,timeout:30000});
}

export async function observe(name,args,expected) {
  const reply = await tool(name,args,true);
  const images = reply.content.filter(block=>block.type==='image');
  assert.equal(images.length,expected.length);
  const meta = reply.structuredContent;
  assert.equal(meta.images.length,images.length);
  for (const [i,image] of images.entries()) {
    assert.equal(image.mimeType,'image/png');
    assert.equal(meta.images[i].version,meta[meta.images[i].side]);
    assert(!('data' in meta.images[i]));
    const bytes=Buffer.from(image.data,'base64');
    assert.equal(bytes.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
    if(expected[i] !== null) check(['png','-',...[expected[i]].flat()],image.data);
    console.log(meta.images[i],createHash('sha256').update(bytes).digest('hex'));
  }
  return meta;
}

export async function execute(canvas_id,node_id,value) {
  const {revision}=await tool('workflow_get',{canvas_id});
  const request_id=randomUUID();
  console.log({request_id});
  const receipt=await tool('workflow_run',{canvas_id,revision,request_id});
  assert.equal(receipt.task_id,request_id,JSON.stringify(receipt));
  await closeMcp();
  await connect();
  for(let attempt=0;attempt<90;attempt++){
    const status=await tool('workflow_status',{request_id});
    assert.equal(status.task_id,request_id);
    if(status.state==='completed'){
      const item=status.outputs.find(row=>row.node_id===String(node_id)&&row.port==='result');
      assert(item,JSON.stringify(status));
      const file=await tool('artifact_get',{artifact_id:item.artifact_id});
      assert.equal(file.availability,'available');
      check(['fits',file.metadata.path,...(value===undefined?[]:[value])]);
      console.log({request_id,artifact:item.artifact_id,path:file.metadata.path});
      return file.metadata.path;
    }
    assert(['pending','in_progress','unknown'].includes(status.state),JSON.stringify(status));
    await new Promise(resolve=>setTimeout(resolve,500));
  }
  throw new Error('Timeout checking original submission '+request_id);
}

if (import.meta.main) {
  try {
    await connect();
    const {canvases}=await tool('workflow_canvases');
    console.log('Compatible MCP catalog. Open canvases:',canvases.length);
  } finally { await closeMcp(); }
}
