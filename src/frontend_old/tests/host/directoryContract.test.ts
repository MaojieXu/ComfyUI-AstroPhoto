import { expect, test } from 'vitest';
import { browseDirectory } from '../../src/api/storage';
import { app } from '../host';

test('directory browsing distinguishes root and file-list contracts', async () => {
  const signal = new AbortController().signal;
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ path: null, parent: null, directories: [] }));
  await expect(browseDirectory(null, true, signal)).resolves.toEqual({ path: null, parent: null, directories: [], files: [] });
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ path: '/images', parent: '/', directories: [], files: [] }));
  await expect(browseDirectory('/images', true, signal)).resolves.toMatchObject({ path: '/images', files: [] });
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ path: '/images', parent: '/', directories: [] }));
  await expect(browseDirectory('/images', false, signal)).resolves.toMatchObject({ path: '/images', files: [] });
});

test.each([
  [null, { path: '/images', parent: '/', directories: [], files: [] }],
  ['/images', { path: null, parent: null, directories: [] }],
  ['/images', { path: '/images', parent: '/', directories: [] }],
])('directory browsing rejects mismatched or incomplete response', async (path, response) => {
  app.api.fetchApi.mockResolvedValueOnce(Response.json(response));
  await expect(browseDirectory(path, true, new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});
