import { expect, test, vi } from 'vitest';
import { app } from '../host';
import { notifyHost } from '../../src/host/notify';
import {
  beginNotificationObservation, initializeNotificationReporting, observeNotificationGeneration, reportPresentedNotification,
} from '../../src/api/notificationReporting';

const PATH = '/astrophoto/v1/diagnostics/notifications';
const STATUS = '/astrophoto/v1/status';

function bodies() {
  return app.api.fetchApi.mock.calls
    .filter(([path]) => path === PATH)
    .map(([, request]) => JSON.parse(String(request?.body)));
}

test('one logical notification keeps its id while a new one gets a new id', async () => {
  app.api.fetchApi.mockReset();
  const generation = crypto.randomUUID();
  app.api.fetchApi.mockImplementation(async path => path === STATUS
    ? Response.json({ notification_generation: generation }) : Response.json({ status: 'accepted' }, { status: 202 }));
  await initializeNotificationReporting();
  const evidence = { area: 'tasks' as const, key: 'error:FILE_COPY_FAILED', operationId: crypto.randomUUID(),
    errorCode: 'FILE_COPY_FAILED' };
  notifyHost('error', 'Import failed', { description: 'Copy failed' }, evidence);
  notifyHost('error', 'Import failed', { description: 'Copy failed' }, evidence);
  await vi.waitFor(() => expect(bodies()).toHaveLength(1));
  const [first] = bodies();
  expect(first.kind).toBe('error');
  expect(first.area).toBe('tasks');
  expect(first.operation_id).toBe(evidence.operationId);
  expect(first.error_code).toBe('FILE_COPY_FAILED');
  expect(first.generation).toBe(generation);

  reportPresentedNotification('error', { ...evidence, key: 'error:SOURCE_NOT_FOUND', errorCode: 'SOURCE_NOT_FOUND' });
  await vi.waitFor(() => expect(bodies()).toHaveLength(2));
  expect(bodies()[1].event_id).not.toBe(first.event_id);
});

test('the first opened store reuses a notification presented before attachment and ignores older status', async () => {
  app.api.fetchApi.mockReset();
  app.api.fetchApi.mockImplementation(async () => new Response(null, { status: 202 }));
  const provisional = crypto.randomUUID();
  const confirmed = crypto.randomUUID();
  observeNotificationGeneration(provisional);
  const older = beginNotificationObservation();
  const failure = { key: 'attachment', area: 'storage' as const };
  reportPresentedNotification('error', failure);
  await vi.waitFor(() => expect(bodies()).toHaveLength(1));
  observeNotificationGeneration(confirmed, provisional);
  reportPresentedNotification('error', failure);
  observeNotificationGeneration(provisional, null, older);
  reportPresentedNotification('error', { ...failure, key: 'after-attachment' });
  await vi.waitFor(() => expect(bodies()).toHaveLength(2));
  expect(bodies()[1].generation).toBe(confirmed);
});

test('retries a transient write failure with the original generation, time and event id', async () => {
  vi.useFakeTimers();
  try {
    app.api.fetchApi.mockReset();
    const generation = crypto.randomUUID();
    let available = false;
    app.api.fetchApi.mockImplementation(async path => path === STATUS
      ? Response.json({ notification_generation: generation })
      : new Response(null, { status: available ? 202 : 503 }));
    await initializeNotificationReporting();
    reportPresentedNotification('error', { key: 'offline', area: 'storage', errorCode: 'FILE_COPY_FAILED' });
    await vi.advanceTimersByTimeAsync(0);
    expect(bodies()).toHaveLength(1);
    available = true;
    await vi.advanceTimersByTimeAsync(5_000);
    expect(bodies()).toHaveLength(2);
    expect(bodies()[1]).toEqual(bodies()[0]);
  } finally { vi.useRealTimers(); }
});

test('a reset drops stale notifications and refreshes the generation for new ones', async () => {
  vi.useFakeTimers();
  try {
    app.api.fetchApi.mockReset();
    let generation = crypto.randomUUID();
    let available = false;
    app.api.fetchApi.mockImplementation(async (path, request) => {
      if (path === STATUS) return Response.json({ notification_generation: generation });
      if (!available) return new Response(null, { status: 503 });
      return JSON.parse(String(request?.body)).generation === generation ? new Response(null, { status: 202 })
        : Response.json({ error: { code: 'TARGET_INSTANCE_MISMATCH' } }, { status: 409 });
    });
    await initializeNotificationReporting();
    reportPresentedNotification('error', { key: 'before-reset-1', area: 'storage' });
    reportPresentedNotification('error', { key: 'before-reset-2', area: 'storage' });
    await vi.advanceTimersByTimeAsync(0);
    generation = crypto.randomUUID();
    observeNotificationGeneration(generation);
    available = true;
    await vi.advanceTimersByTimeAsync(5_000);
    expect(bodies()).toHaveLength(2);
    expect(bodies()[0]).toEqual(bodies()[1]);
    reportPresentedNotification('error', { key: 'after-reset', area: 'storage' });
    await vi.waitFor(() => expect(bodies()).toHaveLength(3));
    expect(bodies()[2].generation).toBe(generation);
  } finally { vi.useRealTimers(); }
});

test('notifications without a host toast are not reported', () => {
  app.api.fetchApi.mockReset();
  notifyHost('success', 'Copied');
  expect(bodies()).toHaveLength(0);
});
