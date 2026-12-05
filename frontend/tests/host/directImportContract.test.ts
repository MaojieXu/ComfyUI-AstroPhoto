import { expect, test } from 'vitest';
import { readDirectImport, startDirectImport } from '../../src/features/assets/imports/api';
import { app } from '../host';

const entry = { id: 'entry', index: 0, name: 'frame.fit', size_bytes: 3,
  workspace_id: 'workspace', lane: 'lane', status: 'pending', error: null };
const valid = { id: 'job', phase: 'paused', group_id: null, binding_error: null, entries: [entry] };

test('direct import responses preserve valid missing timestamps and binding errors', async () => {
  const result = { ...valid, binding_error: { code: 'INVALID_CALIBRATION_MASTER', master_ids: ['master'] } };
  app.api.fetchApi.mockResolvedValue(Response.json(result));
  await expect(readDirectImport('job', new AbortController().signal)).resolves.toEqual(result);
});

test.each([
  { ...valid, id: 'another-job' },
  { ...valid, phase: ['paused'] },
  { ...valid, group_id: false },
  { ...valid, binding_error: { code: 'INVALID', master_ids: [null] } },
  { ...valid, entries: [{ ...entry, status: ['pending'] }] },
  { ...valid, entries: [{ ...entry, status: 'failed', error: null }] },
  { ...valid, entries: [{ ...entry, last_modified_ms: 1.5 }] },
  { ...valid, entries: [entry, { ...entry, id: 'other' }] },
  { ...valid, entries: [entry, { ...entry, index: 1 }] },
])('direct import rejects malformed or mismatched job data', async data => {
  app.api.fetchApi.mockResolvedValue(Response.json(data));
  await expect(readDirectImport('job', new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});

test('direct import start must return the preview identity', async () => {
  app.api.fetchApi.mockResolvedValue(Response.json(valid));
  await expect(startDirectImport({ preview_id: 'other', idempotency_key: 'key' },
    new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});
