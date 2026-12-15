import { expect,test,vi } from 'vitest';
import { bindImportReceipts } from '../../src/host/importReceipts';
import { importTargets } from '../../src/host/importPreflight';

const output=(catalog:object)=>({'2':{class_type:'AstroPhotoCollectFolder',inputs:{catalog:JSON.stringify({catalog})}},
  '3':{class_type:'AstroPhotoCollectResult',inputs:{catalog:JSON.stringify({catalog:{name:'M42',kind:'image_result'}})}}});
test.each([['light','equipment_train_id'],['flat','equipment_train_id'],['dark','camera_id'],['bias','camera_id'],['unknown','frame_type']])(
  '%s blocks only the targeted submission before POST',async(frame_type,field)=>{
    const send=vi.fn().mockResolvedValue({prompt_id:'run'});
    const host={api:Object.assign(new EventTarget(),{queuePrompt:send}),extensionManager:{workflow:{activeWorkflow:{}}}};
    bindImportReceipts(host as never);
    const data={output:output({name:'A',kind:'subframe_collection',frame_type})};
    expect(importTargets(data.output)).toEqual(['2','3']);
    await expect(host.api.queuePrompt(0,data)).rejects.toThrow(field);
    expect(send).not.toHaveBeenCalled();
    await host.api.queuePrompt(0,data,{partialExecutionTargets:['3']});
    expect(send).toHaveBeenCalledOnce();
});
