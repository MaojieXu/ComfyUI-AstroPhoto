/** Isolated PT3.5 page. Never adopt a canvas from a previously connected client. */
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { join, isAbsolute } from 'node:path';
import { createRequire } from 'node:module';
const frontend = createRequire(new URL('../../../../frontend/package.json', import.meta.url));
const { chromium } = frontend('playwright');
import { connect, closeMcp, tool, url } from './canvas-client.mjs';

export const fixtures = process.env.ASTROPHOTO_TEST_FIXTURES;
const canvases = async () => (await tool('workflow_canvases')).canvases;
const sessions = async () => (await tool('canvas_list_sessions')).sessions;
export const command = () => ({ command_id: randomUUID() });

async function uniqueNew(read, key, known, ready) {
  const deadline = Date.now()+20000;
  let rows;
  do {
    rows = (await read()).filter(item=>!known.has(item[key]) && ready(item));
    assert(rows.length<=1,'Ambiguous new test page');
    if(rows.length) return rows[0][key];
    await new Promise(resolve=>setTimeout(resolve,200));
  } while (Date.now()<deadline);
  throw new Error('No new '+key+' from isolated page');
}

export async function withDraft(exercise) {
  assert(fixtures && isAbsolute(fixtures),'Set ASTROPHOTO_TEST_FIXTURES to an absolute generated fixture directory');
  const browser = await chromium.launch();
  const page = await browser.newPage();
  let previous;
  try {
    await connect();
    const existing = new Set((await sessions()).map(row=>row.session_id));
    await page.goto(url);
    await page.waitForFunction(()=>window.comfyAPI?.app?.app?.isGraphReady);
    const session_id = await uniqueNew(sessions,'session_id',existing,row=>row.state==='completed');
    previous = await page.evaluate(()=>window.comfyAPI.app.app.extensionManager.setting.get('Comfy.VueNodes.Enabled'));
    await page.evaluate(async enabled=>{
      const app = window.comfyAPI.app.app;
      if (app.ui.autoQueueEnabled) throw new Error('Disable auto queue on the isolated host first');
      await app.extensionManager.setting.set('Comfy.VueNodes.Enabled',enabled);
    },process.argv.includes('--nodes-2'));
    const fresh = async () => {
      const before = new Set((await canvases()).map(row=>row.canvas_id));
      const created = await tool('workflow_new',{session_id,request_id:randomUUID()});
      assert.equal(created.state,'completed',JSON.stringify(created));
      return uniqueNew(canvases,'canvas_id',before,row=>row.active);
    };
    const canvas_id = await fresh();
    const target = {canvas_id};
    const read = () => tool('workflow_get',target);
    assert.equal((await read()).workflow.nodes.length,0);
    console.log({session_id,canvas_id,vue:process.argv.includes('--nodes-2')});
    const catalog = await tool('node_search',{canvas_id,query:'AstroPhotoMultiplyPixels'});
    assert(catalog.items.some(row=>row.node_type==='AstroPhotoMultiplyPixels' && row.addable));
    assert.equal((await tool('node_describe',{canvas_id,node_type:'AstroPhotoFileSource'})).addable,true);
    async function replace(spec) {
      // Build native serializations off-graph. Only the MCP call edits the draft.
      const workflow = await page.evaluate(spec=>{
        const nodes = spec.map(([id,type,fields],index)=>{
          const node=window.LiteGraph.createNode(type);
          if (!node) throw new Error('Missing type '+type);
          node.id=id;
          const row=node.serialize();
          row.pos=[50+index*400,100];
          row.widgets_values_named=fields;
          delete row.widgets_values;
          return row;
        });
        const links=[];
        for(const [id,,,edges] of spec) {
          for(const [input,[from,slot]] of Object.entries(edges??{})) {
            const source=nodes.find(n=>n.id===from).outputs[slot];
            const dest=nodes.find(n=>n.id===id);
            const to=dest.inputs.findIndex(p=>p.name===input);
            if(to<0) throw new Error('Missing input '+input);
            const index=links.length+1;
            (source.links??=[]).push(index);
            dest.inputs[to].link=index;
            links.push([index,from,slot,id,to,source.type]);
          }
        }
        return {version:0.4,last_node_id:Math.max(...nodes.map(n=>n.id)),last_link_id:links.length,
          nodes,links,groups:[],config:{},extra:{}};
      },spec);
      const receipt = await tool('workflow_replace',{canvas_id,workflow,...command()});
      assert.equal(receipt.render,'load',JSON.stringify(receipt));
      const live = (await read()).workflow;
      assert.deepEqual(live.nodes.map(n=>n.id).sort(),workflow.nodes.map(n=>n.id).sort());
      assert.equal(live.links.length,workflow.links.length);
    }
    await exercise({page,canvas_id,session_id,read,fresh,replace});
  } finally {
    try {
      if (typeof previous==='boolean' && !page.isClosed())
        await page.evaluate(value=>window.comfyAPI.app.app.extensionManager.setting.set('Comfy.VueNodes.Enabled',value),previous);
    } finally {
      await browser.close();
      await closeMcp();
    }
  }
}

export function multiply() {
  return [[1,'AstroPhotoFileSource',{source:join(fixtures,'red.fit')}],
    [12,'AstroPhotoMultiplyPixels',{factor:2},{image:[1,0]}],[15,'AstroPhotoResult',{},{image:[12,0]}]];
}

async function drafts({page,canvas_id,session_id,read,fresh,replace}) {
  const writes = [];
  page.on('request',request=>{
    if(request.method()==='POST' && new URL(request.url()).pathname.endsWith('/prompt')) writes.push(request.url());
  });
  await replace(multiply());
  const index=(await read()).workflow.nodes.findIndex(n=>n.id===12);
  const patch=[{op:'replace',path:'/nodes/'+index+'/pos/0',value:550}];
  assert.equal((await tool('workflow_patch',{canvas_id,...command(),patch})).render,'local');
  const update=factor=>tool('node_update',{canvas_id,...command(),node_id:12,parameters:{factor}});
  assert.equal((await update(3)).render,'local');
  const current=await read();
  assert.equal(current.workflow.nodes[index].pos[0],550);
  const originalId = await page.evaluate(()=>window.comfyAPI.app.app.extensionManager.workflow.activeWorkflow.instanceId);
  const b=await fresh();
  assert.notEqual(b,canvas_id);
  assert.equal((await update(4)).error,'CANVAS_TARGET_CHANGED');
  assert.equal((await tool('workflow_get',{canvas_id:b})).workflow.nodes.length,0);
  await page.evaluate(async id=>{
    const store=window.comfyAPI.app.app.extensionManager.workflow;
    const original=store.openWorkflows.find(item=>item.instanceId===id);
    if (!original) throw new Error('Original test draft closed');
    const second=store.activeWorkflow;
    await window.comfyAPI.app.app.loadGraphData(original.activeState,true,true,original);
    await store.closeWorkflow(second);
  },originalId);
  // Closing a tab returns before the bridge publishes the restored graph.
  await uniqueNew(canvases,'canvas_id',new Set(),row=>row.canvas_id===canvas_id && row.active);
  const restored = await tool('node_inspect',{canvas_id,node_id:12});
  assert.equal(restored.parameters?.factor,3,JSON.stringify(restored));
  if(process.argv.includes('--save')) {
    const path = 'PT3-'+randomUUID()+'.json';
    console.log({path});
    const saved=await tool('workflow_save_as',{canvas_id,path,...command()});
    assert.equal(saved.state,'completed',JSON.stringify(saved));
    await update(4);
    const disk = () => tool('workflow_file_get',{session_id,path});
    assert.equal((await disk()).file_revision,saved.file_revision);
    const second=await tool('workflow_save',{canvas_id,...command()});
    assert.equal(second.state,'completed');
    assert.notEqual(second.file_revision,saved.file_revision);
    assert.equal((await disk()).file_revision,second.file_revision);
    async function closeSaved(){
      await page.evaluate(async path=>{
        const store=window.comfyAPI.app.app.extensionManager.workflow;
        if(store.activeWorkflow.path!=='workflows/'+path) throw new Error('Test tab no longer active');
        await store.closeWorkflow(store.activeWorkflow);
      },path);
    }
    await closeSaved();
    const known=new Set((await canvases()).map(row=>row.canvas_id));
    const opened=await tool('workflow_open',{session_id,path,request_id:randomUUID()});
    assert.equal(opened.state,'completed');
    const reopened=await uniqueNew(canvases,'canvas_id',known,row=>row.active);
    assert.notEqual(reopened,canvas_id);
    assert.equal((await tool('node_inspect',{canvas_id:reopened,node_id:12})).parameters.factor,4);
    await closeSaved();
    assert.equal((await tool('workflow_delete',{path,session_id,expected_file_revision:second.file_revision,
      request_id:randomUUID()})).deleted,true);
  }
  assert.equal(writes.length,0);
}

if(import.meta.main) await withDraft(drafts);
