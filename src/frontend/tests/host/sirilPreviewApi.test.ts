import { afterEach, expect, test, vi } from 'vitest';
import { cancelPreview, renderCandidate } from '../../../astrophoto_software/siril/frontend/api';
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
    if (path.endsWith('/' + job + '?wait=1') && request.method === 'GET') return Response.json({ state: 'ready', before: true });
    if (path.endsWith('/before')) return makeResponse();
    throw new Error('unexpected request');
  });
  await expect(renderCandidate('autostretch', 'C:/input.fit', job, { targetbg: 0.25 },
    new AbortController().signal, 2)).rejects.toMatchObject(expected);
});

test('aborting a preview requests cancellation once and diagnoses an unconfirmed cancellation', async () => {
  const warning = vi.spyOn(console, 'warn').mockImplementation(() => {});
  let polling = false;
  let cancellations = 0;
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/siril/gauss')) return Response.json({ job_id: job });
    if (path.endsWith('/cancel')) { cancellations++; throw new TypeError('connection lost'); }
    if (path.endsWith('/' + job + '?wait=1') && request.method === 'GET') {
      polling = true;
      return new Promise((_, reject) => request.signal!.addEventListener('abort',
        () => reject(new DOMException('Aborted', 'AbortError')), { once: true }));
    }
    throw new Error('unexpected request');
  });
  const controller = new AbortController();
  const result = renderCandidate('gauss', 'C:/input.fit', job, { sigma: 0.25 }, controller.signal, 2);
  await vi.waitFor(() => expect(polling).toBe(true));
  controller.abort();
  await expect(result).rejects.toMatchObject({ name: 'AbortError' });
  await vi.waitFor(() => expect(warning).toHaveBeenCalledWith('AstroPhoto preview cancellation was not confirmed',
    expect.objectContaining({ code: 'network' })));
  expect(cancellations).toBe(1);
});

test('ready preview reuse uses the server result ID and avoids a status or image request', async () => {
  const cached = { state: 'ready', jobId: job, before: 'blob:before', after: 'blob:after' };
  const requests: string[] = [];
  app.api.fetchApi.mockImplementation(async (path: string) => {
    requests.push(path);
    return Response.json({ job_id: job, state: 'ready' });
  });
  const reused = await renderCandidate('autostretch', 'C:/input.fit', job, { targetbg: .25 },
    new AbortController().signal, 2, undefined, false, id => id === job ? cached : undefined);
  expect(reused).toBe(cached);
  expect(requests).toEqual(['/astrophoto/v1/previews/siril/autostretch']);
});

test('both preview images start together and a partial result releases its image URL', async () => {
  const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:after');
  const release = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  let failBefore: ((response: Response) => void) | undefined;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/siril/autostretch')) return Response.json({ job_id: job });
    if (path.endsWith('?wait=1')) return Response.json({ state: 'ready', before: true, after: true });
    if (path.endsWith('/before')) return new Promise<Response>(resolve => { failBefore = resolve; });
    if (path.endsWith('/after')) return new Response('png', { headers: { 'content-type': 'image/png' } });
    throw new Error('unexpected request');
  });
  const result = renderCandidate('autostretch', 'C:/input.fit', job, { targetbg: 0.25 },
    new AbortController().signal, 2);
  await vi.waitFor(() => expect(create).toHaveBeenCalledOnce());
  failBefore?.(Response.json({ error: { code: 'PREVIEW_NOT_FOUND' } }, { status: 404 }));
  await expect(result).rejects.toMatchObject({ code: 'PREVIEW_NOT_FOUND' });
  expect(release).toHaveBeenCalledWith('blob:after');
});

test('an early display is shown before the FITS receipt and its images are reused', async () => {
  vi.spyOn(URL, 'createObjectURL').mockReturnValueOnce('blob:before').mockReturnValueOnce('blob:after');
  const images: string[] = [];
  const show = vi.fn();
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/siril/autostretch')) return Response.json({ job_id: job });
    if (path.endsWith('?wait=1&display=1')) {
      return Response.json({ state: 'running', display_ready: true, before: true, after: true });
    }
    if (path.endsWith('?wait=1')) {
      expect(show).toHaveBeenCalledWith(expect.objectContaining({ after: 'blob:after', imagePath: undefined, jobId: undefined }));
      return Response.json({ state: 'ready', before: true, after: true, image_path: 'C:/result.fit' });
    }
    images.push(path);
    return new Response('png', { headers: { 'content-type': 'image/png' } });
  });
  const result = await renderCandidate('autostretch', 'C:/input.fit', job, { targetbg: 0.25 },
    new AbortController().signal, 2, undefined, false, undefined, show);
  expect(result).toMatchObject({ jobId: job, imagePath: 'C:/result.fit', after: 'blob:after' });
  expect(images.map(path => path.split('/').at(-1))).toEqual(['before', 'after']);
});

test('cancelPreview reports whether the server accepted the request', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => {
    expect(path).toBe('/astrophoto/v1/previews/jobs/' + job + '/cancel');
    return Response.json({ job_id: job, state: 'running', cancel_requested: true });
  });
  const result = await cancelPreview(job, new AbortController().signal);
  expect(result).toEqual({ state: 'running', cancel_requested: true });
});
