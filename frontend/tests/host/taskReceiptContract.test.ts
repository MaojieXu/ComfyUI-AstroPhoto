import { expect, test } from 'vitest';
import { fetchOperations, fetchReceipt } from '../../src/api/storage';
import { app } from '../host';

test('task responses reject empty top-level error codes', async () => {
  const operation = { operation_id: 'task', kind: 'import' as const, phase: 'failed' };
  const data = { ...operation, error: { code: '' }, effective_import_mode: null, receipt: {} };
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ operations: [data] }));
  await expect(fetchOperations(new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
  app.api.fetchApi.mockResolvedValueOnce(Response.json(data));
  await expect(fetchReceipt(operation, new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});
