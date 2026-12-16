// Opt-in host serialization on a detached graph in a fresh browser context.
import { createRequire } from 'node:module';
const frontend = createRequire(new URL('../../../../frontend/package.json', import.meta.url));
const { chromium } = frontend('playwright');
const { build } = frontend('vite');
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const url = new URL(process.env.COMFYUI_TEST_URL);
assert.equal(url.origin, 'http://127.0.0.1:8188');
const repo = fileURLToPath(new URL('../../../../../',import.meta.url));
const built = await build({configFile:false,logLevel:'error',
  define:{'process.env.NODE_ENV':JSON.stringify('production')},
  resolve:{alias:{'@':repo+'src/frontend/src'}},
  plugins:[{name:'host-app',resolveId(id){if(id==='comfy:app') return id;},
    load(id){if(id==='comfy:app') return 'export const app=window.app';}}],
  build:{write:false,lib:{entry:repo+'src/frontend/src/node_components/preview/graph.ts',name:'PreviewGraph',formats:['iife']}}});
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const writes = [];
  page.on('request', req => {
    if (req.method() === 'POST' && /\/(prompt|storage\/open)$/.test(new URL(req.url()).pathname)) writes.push(req.url());
  });
  await page.goto(url.href);
  await page.waitForFunction(()=>window.LiteGraph?.registered_node_types?.AstroPhotoMultiplyPixelsBatch && window.app?.rootGraph);
  const entry = built[0].output.find(chunk => chunk.type === 'chunk' && chunk.isEntry);
  assert(entry, 'Missing preview graph bundle');
  await page.addScriptTag({content:entry.code + '\nwindow.PreviewGraph = PreviewGraph;'});
  const results = await page.evaluate(async()=>{
    const response=await window.app.api.fetchApi('/astrophoto/v1/node-components/widgets');
    const {nodes}=await response.json();
    const bindings=new Map(nodes.map(node=>[node.node_type,node]));
    const graph = new window.app.rootGraph.constructor();
    const create = name => {
      const node = window.LiteGraph.createNode(name);
      graph.add(node);
      return node;
    };
    const source = create('AstroPhotoFolderSource');
    const select = create('AstroPhotoExtractFiles');
    const batch = create('AstroPhotoMultiplyPixelsBatch');
    const average=create('AstroPhotoAverage');
    const result=create('AstroPhotoResult');
    batch.connect(0,average,average.inputs.findIndex(field=>field.name==='frames'));
    average.connect(0,result,result.inputs.findIndex(field=>field.name==='image'));
    const target = batch.inputs.findIndex(field=>field.name==='image');
    source.connect(0,select,select.inputs.findIndex(field=>field.name==='folder_path'));
    select.connect(0,batch,target);
    const rows=[];
    const write=(node,name,value)=>{
      const widget=node.widgets.find(item=>item.name===name);
      if(!widget) throw new Error('Missing widget '+name);
      widget.value=value;
    };
    write(source,'source','__SAMPLE_FOLDER__');
    write(select,'selection',JSON.stringify(Array.from({length:17},(_,i)=>'Light_'+String(i+1).padStart(4,'0')+'.fit')));
    write(batch,'factor',2);
    for (const mode of [0,4,2,0]) {
      select.mode=mode;
      const {output}=await window.app.graphToPrompt(graph);
      const link=output[batch.id].inputs.image;
      const preview=window.PreviewGraph.graphInputs({rootGraphOrUndefined:graph},bindings);
      const upstream=preview[batch.id].inputs.image;
      rows.push({
        edge:Array.isArray(link)?[output[link[0]].class_type,link[1]]:null,
        previewEdge:upstream?[preview[upstream.node].type,upstream.port]:null});
    }
    graph.clear();
    return rows;
  });
  assert.deepEqual(results.map(row=>row.edge),[['AstroPhotoExtractFiles',0],['AstroPhotoFolderSource',0],null,['AstroPhotoExtractFiles',0]]);
  assert.deepEqual(writes,[]);
  for(const {edge,previewEdge} of results)
    assert.deepEqual(previewEdge,edge?[edge[0],'folder_path']:null);
  console.log('Detached native graphToPrompt',results.map(row=>row.edge));
} finally {
  await browser.close();
}
