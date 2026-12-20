import { expect, test } from 'vitest';
import { allCatalogRows } from '../../src/features/assets/api';
import { app } from '../host';

test('catalog paging returns all valid pages', async () => {
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ items: [{ id: 'a', name: 'A' }], next: 'a' }));
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ items: [{ id: 'b', name: 'B' }], next: null }));
  await expect(allCatalogRows('/catalog', new AbortController().signal)).resolves.toEqual([
    { id: 'a', name: 'A' }, { id: 'b', name: 'B' },
  ]);
});

test.each([
  { items: [] },
  { items: [], next: '' },
  { items: [{ id: 'a' }], next: null },
])('catalog paging rejects malformed envelopes or records', async response => {
  app.api.fetchApi.mockResolvedValueOnce(Response.json(response));
  await expect(allCatalogRows('/catalog', new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});

test('catalog paging rejects a repeated cursor', async () => {
  app.api.fetchApi.mockImplementation(async () => Response.json({ items: [], next: 'same' }));
  await expect(allCatalogRows('/catalog', new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
  expect(app.api.fetchApi).toHaveBeenCalledTimes(2);
});
