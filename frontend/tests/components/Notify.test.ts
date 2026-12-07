import { expect, test } from 'vitest';
import { notifyHost } from '../../src/host/notify';
import { app } from '../host';

test('host notifications use the confirmed duration matrix', () => {
  notifyHost('success', 'saved');
  notifyHost('warning', 'check this');
  notifyHost('error', 'needs attention');
  notifyHost('info', 'in progress');
  expect(app.extensionManager.toast.success.mock.calls[0][1]).toMatchObject({ duration: 4000 });
  expect(app.extensionManager.toast.warning.mock.calls[0][1]).toMatchObject({ duration: 8000 });
  expect(app.extensionManager.toast.error.mock.calls[0][1]).toMatchObject({ duration: Infinity });
  expect(app.extensionManager.toast.info.mock.calls[0][1]).toMatchObject({ duration: 4000 });
});
