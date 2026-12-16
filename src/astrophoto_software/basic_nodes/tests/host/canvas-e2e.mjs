/** PT3.5: real MCP image delivery, readback, execution and draft-only tuning. */
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { tool, observe, execute } from './canvas-client.mjs';
import { withDraft, fixtures, command, multiply } from './canvas-drafts.mjs';
import { tune } from './canvas-tuning.mjs';

await withDraft(async ({page,canvas_id,replace}) => {
  const prompts = [];
  page.on('request',request=>{
    if(request.method()==='POST' && new URL(request.url()).pathname.endsWith('/prompt')) prompts.push(request.url());
  });
  const file=(name,id=1)=>[id,'AstroPhotoFileSource',{source:join(fixtures,name+'.fit')}];
  const end=[15,'AstroPhotoResult',{},{image:[12,0]}];
  const update=(parameters,node_id=12)=>tool('node_update',{canvas_id,node_id,parameters,...command()});
  const target={canvas_id,node_id:12,port:'result',stretch:'none'};
  await replace(multiply());
  await tune(canvas_id,12);
  assert.equal(prompts.length,2);
  await replace([file('stars'),[12,'AstroPhotoGaussianDenoise',{sigma:1.5,strength:0.30},{image:[1,0]}],end]);
  const first=await observe('node_preview',target,[null]);
  let pair;
  for(const [strength,choice] of [[0.45,'accept_current'],[0.55,'keep_best'],[0.50,'undecided']]){
    assert.equal((await update({strength})).state,'completed');
    const current=await observe('node_compare',{...target,frame_id:first.frame_id},[null,null]);
    assert.deepEqual(current.images.map(row=>row.side),['best','current']);
    assert.equal(current.images[1].parameters.strength,strength);
    pair={canvas_id,node_id:12,port:'result',frame_id:first.frame_id,best:current.best,current:current.current};
    assert.equal((await tool('node_decide',{...pair,choice})).state,'completed');
  }
  const restored=await tool('node_decide',{...pair,choice:'keep_best',finish:true,tuned_parameters:['strength'],...command()});
  assert(restored.finished && restored.current===restored.best);
  assert.deepEqual((await tool('node_inspect',{canvas_id,node_id:12})).parameters,{sigma:1.5,strength:0.45});
  assert.equal(prompts.length,2);

  const folder=[1,'AstroPhotoFolderSource',{source:join(fixtures,'lights')}];
  const names=Array.from({length:100},(_,i)=>'Light_'+String(i+1).padStart(4,'0')+'.fit');
  const selection=n=>JSON.stringify(names.slice(0,n));
  const select=[2,'AstroPhotoExtractFiles',{selection:selection(17)},{folder_path:[1,0]}];
  const batch=[3,'AstroPhotoMultiplyPixelsBatch',{factor:2},{image:[2,0]}];
  await replace([folder,select,batch,[12,'AstroPhotoExtractFile',{selection:names[5]},{folder_path:[3,0]}],end]);
  const frame=await observe('node_preview',{...target,node_id:1,port:'folder_path',index:31},[null]);
  assert.equal(frame.filename,names[31]);
  const info=await tool('node_inspect',{canvas_id,node_id:3});
  assert.equal(info.preview_ports.find(p=>p.port==='result').count,17);
  await replace([folder,select,batch,[12,'AstroPhotoAverage',{},{frames:[3,0]}],end]);
  for(const [count,value] of [[17,18],[12,13],[100,101]]) {
    assert.equal((await update({selection:selection(count)},2)).state,'completed');
    await execute(canvas_id,12,value);
  }
  await replace([file('red'),file('green',2),file('blue',3),
    [12,'AstroPhotoMergeRGB',{},{red:[1,0],green:[2,0],blue:[3,0]}],end]);
  await observe('node_preview',target,[[26,51,77]]);
  await replace([file('grid'),[3,'AstroPhotoCrop',{area:[2,2,8,4]},{image:[1,0]}],
    [12,'AstroPhotoSubtractPointMean',{sample_points:[[0,0],[2,2]]},{image:[3,0]}],end]);
  await execute(canvas_id,12);
  assert.equal(prompts.length,6);
});
