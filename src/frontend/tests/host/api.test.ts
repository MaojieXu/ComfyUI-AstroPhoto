import { expect, test, vi } from 'vitest';
import { getJson, requestJson } from '../../src/api/client';
import { writeDirectFile } from '../../src/features/assets/imports/api';
import { fetchStatus, parseStatus } from '../../src/api/status';
import { nodeCatalog } from '../../src/features/nodes/api';
import { status, definitions } from './fixtures';
import { app } from '../host';
test.each([401, 403, 404, 500])('preserves HTTP %s', async code => {
  app.api.fetchApi.mockResolvedValue({ ok: false, status: code });
  await expect(getJson('/astrophoto/v1/status')).rejects.toMatchObject({ code: 'http', status: code });
});
test('bad JSON and disconnection differ', async () => {
  app.api.fetchApi.mockResolvedValue(new Response('invalid JSON', { status: 200 }));
  await expect(getJson('/status')).rejects.toMatchObject({ code: 'json' });
  app.api.fetchApi.mockRejectedValue(new TypeError());
  await expect(getJson('/status')).rejects.toMatchObject({ code: 'network' });
});
test('caught business request failures report actual response evidence and exclude diagnostic calls', async () => {
  const reportPath = '/astrophoto/v1/diagnostics/frontend-errors';
  let invalidSyntax = true;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === reportPath) return new Response(null, { status: 202 });
    if (path.endsWith('/status')) {
      return new Response(invalidSyntax ? 'invalid JSON' : '{}', {
        status: 201, headers: { 'X-Request-ID': invalidSyntax ? '12345678-1234-4234-8234-123456789abc' : '12345678-1234-4234-8234-123456789abd' },
      });
    }
    throw new TypeError('connection unavailable');
  });
  await expect(getJson('/astrophoto/v1/status')).rejects.toMatchObject({ code: 'json', status: 201 });
  invalidSyntax = false;
  const clock = vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 6000);
  try {
    await expect(fetchStatus()).rejects.toMatchObject({ code: 'schema', status: 201, requestId: '12345678-1234-4234-8234-123456789abd' });
  } finally { clock.mockRestore(); }
  await expect(writeDirectFile('job', { id: 'entry', index: 0, name: 'a.fit', size_bytes: 1,
    workspace_id: 'disk', lane: 'disk', status: 'pending', error: null },
  new File(['1'], 'a.fit'), 'disk', new AbortController().signal)).rejects.toMatchObject({ code: 'network' });
  await expect(getJson('/astrophoto/v1/diagnostics/session-log')).rejects.toMatchObject({ code: 'network' });
  const reports = app.api.fetchApi.mock.calls.filter(([path]) => path === reportPath)
    .map(([, options]) => JSON.parse(options.body));
  expect(reports).toEqual([
    expect.objectContaining({ kind: 'response_decode_error', request_id: '12345678-1234-4234-8234-123456789abc', http_status: 201 }),
    expect.objectContaining({ kind: 'response_decode_error', request_id: '12345678-1234-4234-8234-123456789abd', http_status: 201 }),
    expect.objectContaining({ kind: 'network_error' }),
  ]);
});
test('request serialization errors are not reported as network failures', async () => {
  const body: Record<string, unknown> = {};
  body.self = body;
  await expect(requestJson('/astrophoto/v1/test', 'POST', body)).rejects.toBeInstanceOf(TypeError);
  expect(app.api.fetchApi).not.toHaveBeenCalled();
  const controller = new AbortController();
  controller.abort();
  await expect(requestJson('/astrophoto/v1/test', 'POST', body, controller.signal)).rejects.toMatchObject({ name: 'AbortError' });
});
test('JSON and streaming requests preserve the same error envelope', async () => {
  const error = { code: 'SOURCE_CHANGED', details: { fields: { path: 'invalid' }, remaining: 2 } };
  app.api.fetchApi.mockImplementation(async () => Response.json({ error, request_id: '12345678-1234-4234-8234-123456789abc' }, { status: 409 }));
  const expected = { code: 'SOURCE_CHANGED', status: 409, fields: { path: 'invalid' },
    details: error.details, requestId: '12345678-1234-4234-8234-123456789abc' };
  await expect(getJson('/astrophoto/v1/test')).rejects.toMatchObject(expected);
  await expect(writeDirectFile('job', { id: 'entry', index: 0, name: 'a.fit', size_bytes: 1,
    workspace_id: 'disk', lane: 'disk', status: 'pending', error: null },
  new File(['1'], 'a.fit'), 'disk', new AbortController().signal)).rejects.toMatchObject(expected);
});
test('timeout and caller abort cancel the host request', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation((_path, { signal }) => new Promise((_resolve, reject) => signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))));
  const timed = expect(getJson('/status')).rejects.toMatchObject({ code: 'timeout' });
  vi.advanceTimersByTime(10000); await timed;
  const controller = new AbortController();
  const aborted = expect(getJson('/status', controller.signal)).rejects.toMatchObject({ name: 'AbortError' });
  controller.abort(); await aborted;
  expect(vi.getTimerCount()).toBe(0); vi.useRealTimers();
});
test('status and node response guards reject invalid contracts', () => {
  expect(parseStatus(status)).toEqual(status);
  for (const value of [null, [], { ...status, api_version: 'v2' }, { ...status, runtime: {} }, { ...status, capabilities: { assets: { available: 'yes' } } }]) expect(() => parseStatus(value)).toThrow();
  expect(nodeCatalog(definitions, 'custom_nodes.ComfyUI_AstroPhoto')).toEqual({ partial: false, nodes: [{
    id: 'AstroPhotoFixture', title: 'Fixture', category: 'AstroPhoto', description: '', aliases: [],
    inputs: [['source', 'STRING']], outputs: [['path', 'IMAGE_PATH']],
  }] });
  expect(nodeCatalog({}, 'custom_nodes.ComfyUI_AstroPhoto')).toEqual({ nodes: [], partial: false });
  expect(() => nodeCatalog([], 'custom_nodes.ComfyUI_AstroPhoto')).toThrow();
});

test('CASE-02: a renamed installation keeps valid ports and skips invalid and foreign definitions', () => {
  const owned = 'custom_nodes.Renamed-AstroPhoto';
  const result = nodeCatalog({
    ...definitions,
    AstroPhotoImagePath: {
      name: 'AstroPhotoImagePath', python_module: owned, display_name: '',
      input: { required: { path: ['STRING'], invalid: false } },
      output: [false, 'IMAGE_PATH'], output_name: ['ignored', 'image_path'],
    },
    Incomplete: { name: null, python_module: owned },
    Example: { name: 'Example', python_module: owned, category: 'examples/science' },
    OtherPackage: { name: 'OtherPackage', python_module: 'custom_nodes.other' },
  }, owned);
  expect(result).toEqual({ partial: true, nodes: [{
    id: 'AstroPhotoImagePath', title: 'AstroPhotoImagePath', category: '', description: '', aliases: [],
    inputs: [['path', 'STRING']], outputs: [['image_path', 'IMAGE_PATH']],
  }] });
});

test('foreign invalid definitions do not make the AstroPhoto catalog partial', () => {
  expect(nodeCatalog({ broken: { python_module: 'custom_nodes.other', name: null, input: false } },
    'custom_nodes.ComfyUI_AstroPhoto')).toEqual({ nodes: [], partial: false });
});

test('invalid owned port names retain usable outputs and mark the catalog partial', () => {
  const node = { name: 'Node', python_module: 'custom_nodes.AstroPhoto', category: 'AstroPhoto',
    input: { required: {} }, output: ['IMAGE_PATH'], output_name: [null] };
  const result = nodeCatalog({ Node: node }, 'custom_nodes.AstroPhoto');
  expect(result.partial).toBe(true);
  expect(result.nodes[0].outputs).toEqual([['0', 'IMAGE_PATH']]);
});
