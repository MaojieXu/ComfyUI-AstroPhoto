import { afterEach, expect, test, vi } from 'vitest';
import { renderCandidate } from '../../../extension/siril/frontend/api';
import { app } from '../host';

const job = '00000000-0000-4000-8000-000000000001';

afterEach(() => vi.restoreAllMocks());

test.each([
  ['http', () => Response.json({ error: { code: 'PREVIEW_NOT_FOUND' }, request_id: 'req-1' }, { status: 404 }),
    { code: 'PREVIEW_NOT_FOUND', status: 404, requestId: 'req-1' }],
  ['schema', () => new Response('not png', { headers: { 'content-type': 'text/plain' } }), { code: 'schema' }],
  ['network', () => { throw new TypeError('connection lost'); }, { code: 'network' }],
  ['body network', () => {
    const response = new Response('image', { headers: { 'content-type': 'image/png' } });
    vi.spyOn(response, 'blob').mockRejectedValue(new TypeError('stream disconnected'));
    return response;
  }, { code: 'network' }],
] as const)('preview image %s failure keeps its real error category', async (_name, makeResponse, expected) => {
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/siril/autostretch')) return Response.json({ job_id: job });
    if (path.endsWith('/cancel')) return Response.json({});
    if (path.endsWith('/' + job) && request.method === 'GET') return Response.json({ state: 'ready', before: true });
    if (path.endsWith('/before')) return makeResponse();
    throw new Error('unexpected request');
  });
  await expect(renderCandidate('autostretch', 'C:/input.fit', job, { targetbg: 0.25 },
    new AbortController().signal)).rejects.toMatchObject(expected);
});

test('aborting a preview requests cancellation once and diagnoses an unconfirmed cancellation', async () => {
  const warning = vi.spyOn(console, 'warn').mockImplementation(() => {});
  let polling = false;
  let cancellations = 0;
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/siril/gauss')) return Response.json({ job_id: job });
    if (path.endsWith('/cancel')) { cancellations++; throw new TypeError('connection lost'); }
    if (path.endsWith('/' + job) && request.method === 'GET') {
      polling = true;
      return new Promise((_, reject) => request.signal!.addEventListener('abort',
        () => reject(new DOMException('Aborted', 'AbortError')), { once: true }));
    }
    throw new Error('unexpected request');
  });
  const controller = new AbortController();
  const result = renderCandidate('gauss', 'C:/input.fit', job, { sigma: 0.25 }, controller.signal);
  await vi.waitFor(() => expect(polling).toBe(true));
  controller.abort();
  await expect(result).rejects.toMatchObject({ name: 'AbortError' });
  await vi.waitFor(() => expect(warning).toHaveBeenCalledWith('AstroPhoto preview cancellation was not confirmed',
    expect.objectContaining({ code: 'network' })));
  expect(cancellations).toBe(1);
});
