import { expect,test,vi } from 'vitest';
import { app } from '../host';
import { storageStatus } from './fixtures';
import { startStorageSession } from '../../src/features/storage/storageSession';
import { defaultPreviewFactor } from '../../src/node_components/preview/settings';

test('page startup observes ready without opening the panel, reconnect fetches settings again',async()=>{
  const fetch=app.api.fetchApi.mockImplementation(async(path:string)=>Response.json(path.endsWith('/settings')
    ? {revision:10,canvas:{width:480,max_height:320},canvas_min:64,canvas_max:4096,default_factor:4}
    : {...storageStatus('ready'),lifecycle_status:'ready',step:null,next_retry_at:null,notices:[],error:null}));
  const session=startStorageSession(app);
  expect(startStorageSession(app)).toBe(session);
  await vi.waitFor(()=>expect(defaultPreviewFactor.value).toBe(4));
  expect(session.ready.value).toBe(true);
  app.api.dispatchEvent(new Event('reconnecting'));
  expect(session.ready.value).toBe(false);
  app.api.dispatchEvent(new Event('reconnected'));
  await vi.waitFor(()=>expect(session.ready.value).toBe(true));
  expect(fetch.mock.calls.map(([path])=>path.split('/').pop())).toEqual(['lifecycle','settings','lifecycle','settings']);
});
