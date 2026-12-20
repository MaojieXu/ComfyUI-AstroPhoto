import { defineComponent,h } from 'vue';
import { expect,test } from 'vitest';
import { app } from '../host';
import { mountWidget } from '../../src/host/mountWidget';

test.each(['setup','render'])('failed %s can mount in the same element again',stage=>{
  const target=document.createElement('div');
  app.api.fetchApi.mockImplementation(async()=>new Response(null,{status:202}));
  const broken=defineComponent(()=>{
    if (stage==='setup') throw new Error(stage);
    return ()=>{throw new Error(stage)};
  });
  expect(()=>mountWidget(app,target,broken,{})).toThrow(stage);
  const dispose=mountWidget(app,target,defineComponent(()=>()=>h('button','Recovered')),{});
  expect(target.querySelectorAll('button')).toHaveLength(1);
  expect(target.textContent).toBe('Recovered');
  dispose();
  expect(target.childElementCount).toBe(0);
});
