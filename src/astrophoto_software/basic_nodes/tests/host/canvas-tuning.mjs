import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { tool, closeMcp, connect, observe, execute } from './canvas-client.mjs';

export async function tune(canvas_id,node_id) {
  assert(canvas_id && Number.isSafeInteger(node_id));
  const target={canvas_id,node_id,port:'result',stretch:'none'};
  const node=await tool('node_inspect',{canvas_id,node_id});
  assert.equal(node.parameters.factor,2);
  const first=await observe('node_preview',target,[51]);
  assert(first.current.startsWith("result:"));
  assert.equal(first.best,first.current);
  for(const factor of [3,4]){
    const edit=await tool('node_update',{canvas_id,node_id,parameters:{factor},command_id:randomUUID()});
    assert.equal(edit.state,'completed');
    const pair=await observe('node_compare',{...target,frame_id:first.frame_id},factor===3?[51,77]:[77,102]);
    assert.deepEqual(pair.images.map(row=>row.side),['best','current']);
    assert.equal(pair.images[1].parameters.factor,factor);
    const decision=await tool('node_decide',{canvas_id,node_id,port:'result',frame_id:first.frame_id,
      best:pair.best,current:pair.current,choice:factor===3?'accept_current':'keep_best',
      ...(factor===4?{finish:true,tuned_parameters:['factor'],command_id:randomUUID()}:{})});
    assert.equal(decision.finished,factor===4);
  }
  assert.equal((await tool('node_inspect',{canvas_id,node_id})).parameters.factor,3);
  // Each submission checks its own receipt and FITS pixels. Run directories are private.
  await execute(canvas_id,node_id,0.3);
  await execute(canvas_id,node_id,0.3);
}

if (import.meta.main) {
  try {
    await connect();
    await tune(process.env.ASTROPHOTO_TEST_CANVAS,Number(process.env.ASTROPHOTO_TEST_NODE));
  } finally { await closeMcp(); }
}
