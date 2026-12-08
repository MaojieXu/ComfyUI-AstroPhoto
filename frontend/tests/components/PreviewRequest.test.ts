import { expect, test, vi } from 'vitest';
import { app } from '../host';
import { requestFitsPreview } from '../../src/node_components/preview/fitsPreview';

const png = () => new Uint8Array([0x89, 0x50, 0x4e, 0x47]);

test('a preview response without the declared headers is rejected', async () => {
  app.api.fetchApi.mockResolvedValue(new Response(png(), { headers: { 'Content-Type': 'image/png' } }));
  await expect(requestFitsPreview('C:/frames/a.fit', new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });

  app.api.fetchApi.mockResolvedValue(new Response(png(), {
    headers: {
      'Content-Type': 'image/png', 'X-Preview-Width': '8', 'X-Preview-Height': '4',
    },
  }));
  await expect(requestFitsPreview('C:/frames/a.fit', new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});

test('a JSON body posing as a preview is rejected', async () => {
  app.api.fetchApi.mockResolvedValue(new Response(new TextEncoder().encode('{"png":"..."}'), {
    headers: {
      'Content-Type': 'application/json', 'X-Preview-Width': '8', 'X-Preview-Height': '4', 'X-Preview-Channels': '1',
    },
  }));
  await expect(requestFitsPreview('C:/frames/a.fit', new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});

test('a declared PNG response is accepted', async () => {
  const fetchApi = app.api.fetchApi.mockResolvedValue(new Response(png(), {
    headers: {
      'Content-Type': 'image/png', 'X-Preview-Width': '8', 'X-Preview-Height': '4', 'X-Preview-Channels': '1',
    },
  }));
  const reply = await requestFitsPreview('C:/frames/a.fit', new AbortController().signal);
  expect([reply.width, reply.height, reply.channels]).toEqual([8, 4, 1]);
  expect(fetchApi).toHaveBeenCalledTimes(1);
});
