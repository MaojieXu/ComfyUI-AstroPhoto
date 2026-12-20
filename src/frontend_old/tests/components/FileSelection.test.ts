import { expect,test,vi } from 'vitest';
import { page } from 'vitest/browser';
import { app } from '../host';
import { mountSelectionWidget } from '../../src/node_components/selectionWidget';

vi.mock('../../src/host/workflowCache',()=>({workflowCache:()=>undefined,cacheNode:async()=>({node_id:'2',tab_id:'tab'})}));

test('a late folder cannot replace new candidates and search changes only matching files',async()=>{
  const deferred=Promise.withResolvers<Response>();
  const source={id:1,comfyClass:'Source',widgets:[{name:'path',value:'A'}],inputs:[]};
  const node={id:2,comfyClass:'Select',graph:{change:vi.fn()},inputs:[{name:'folder',type:'FOLDER_PATH',link:1}],
    getInputLink:()=>({origin_slot:0}),getInputNode:()=>source,size:[320,200],computeSize:()=>[320,200],setSize:vi.fn(),
    addDOMWidget(name,type,element,opts){
      document.body.append(element);
      return {...opts,element,name,node:this,get value(){return opts.getValue()},set value(v){opts.setValue(v)}};
    }};
  const canvas={read_only:false};
  const host={...app,canvas,rootGraphOrUndefined:{nodes:[source,node]}};
  function binding(node_type,inputs,outputs,parameters=[]){
    const definition={inputs,outputs,parameters,extra_inputs:[],components:[]};
    return {node_type,definition,zh:definition,mode:'declared'};
  }
  const names=Array.from({length:30},(_,i)=>(i<6?'Ha_':'OIII_')+i+'.fit');
  const replies=vi.fn(async(path,options)=>{
    if (path.endsWith('widgets')) return Response.json({nodes:[
      binding('Source',[{id:'path'}],[{id:'out'}]),
      binding('Select',[{id:'folder'}],[],[{id:'selection',relative_to:{port:'folder'}}])
    ]});
    const body=JSON.parse(options.body);
    if (body.graph['1'].inputs.path==='A') return deferred.promise;
    return Response.json({frames:names.map(name=>({name,id:name}))});
  });
  app.api.fetchApi.mockImplementation(replies);
  const {widget}=mountSelectionWidget(host,node,'selection',false);
  try {
    widget.value=JSON.stringify([names[0],names[6]]);
    await vi.waitFor(()=>expect(replies).toHaveBeenCalledTimes(2));
    source.widgets[0].value='B';
    await vi.waitFor(()=>expect(widget.element.textContent).toContain('2 / 30'));
    deferred.resolve(Response.json({frames:[{name:'stale.fit'}]}));
    await page.getByLabelText('Select files…').click();
    const search=document.querySelector<HTMLInputElement>('input[placeholder]')!;
    search.value='Ha_';
    search.dispatchEvent(new Event('input',{bubbles:true}));
    const click=async(label:string)=>{
      const find=()=>[...widget.element.querySelectorAll('button')].find(b=>b.textContent?.trim()===label);
      await vi.waitFor(()=>expect(find()).toBeDefined());
      find()!.click();
    };
    await click('Select matches');
    expect(JSON.parse(widget.value)).toHaveLength(7);
    await click('Invert matches');
    expect(JSON.parse(widget.value)).toEqual([names[6]]);
    await click('Select entire folder');
    expect(JSON.parse(widget.value)).toEqual(names);
    canvas.read_only=true;
    await click('Clear');
    expect(JSON.parse(widget.value)).toEqual(names);
  } finally {widget.onRemove();}
});
