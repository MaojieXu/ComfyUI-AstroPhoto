import { expect, test } from 'vitest';
import { dependencies, effectiveInput, graphInputs } from '../../src/node_components/preview/graph';

const type='FOLDER_PATH';
function link(id:number, parent?:ReturnType<typeof source>) {
  return {...source(id),inputs:[{name:'folder',type,link:1}], getInputNode:()=>parent,getInputLink:()=>parent && ({origin_slot:0})};
}
function source(id:number) {
  return {id,graph:{},mode:0,comfyClass:'Folder',inputs:[],outputs:[{type}]};
}
test('detached widgets wait for graph attachment before reading links',()=>{
  const node={...link(2,source(1)),graph:null,getInputLink:()=>{throw new Error('detached');}};
  expect(effectiveInput(node as never,0)).toBeUndefined();
});
test('unchanged links follow bypass, nested bypass, mute and restored modes',()=>{
  const a=source(1), b=link(2,a), c=link(3,b), end=link(4,c);
  const host={rootGraphOrUndefined:{nodes:[a,b,c,end]}};
  const bindings=new Map([['Folder',{mode:'declared',definition:{inputs:[{id:'folder'}],parameters:[],extra_inputs:[],outputs:[{id:'frames'}]}}]]);
  const read=()=>graphInputs(host as never,bindings as never)['4'].inputs.folder;
  const before=dependencies(end as never);
  expect(read()).toEqual({node:'3',port:'frames'});
  c.mode=4;
  expect(read()).toEqual({node:'2',port:'frames'});
  expect(dependencies(end as never)).not.toEqual(before);
  b.mode=4;
  expect(read()).toEqual({node:'1',port:'frames'});
  b.mode=2;
  expect(read()).toBeUndefined();
  b.mode=c.mode=0;
  expect(read()).toEqual({node:'3',port:'frames'});
  c.inputs[0].type='IMAGE_PATH';
  c.mode=4;
  expect(effectiveInput(end as never,0)).toBeUndefined();
});
test('bypass prefers corresponding slot then exact type',()=>{
  const parents=[source(1),source(2)];
  const mid={...link(3),mode:4,outputs:[{type},{type}],inputs:[{type},{type}],
    getInputNode:(i:number)=>parents[i],getInputLink:()=>({origin_slot:0})};
  const end={...link(4),getInputNode:()=>mid,getInputLink:()=>({origin_slot:1})};
  expect(effectiveInput(end as never,0)?.parent).toBe(parents[1]);
  mid.inputs[1].type='IMAGE_PATH';
  expect(effectiveInput(end as never,0)?.parent).toBe(parents[0]);
});
