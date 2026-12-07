import { expect, test } from 'vitest';
import { formatBytes } from '../../src/features/storage/format';

test('formats bytes with an IEC unit chosen for the magnitude', () => {
  expect(formatBytes(0)).toBe('0 B');
  expect(formatBytes(300 * 1024)).toBe('300 KiB');
  expect(formatBytes(5 * 1024 ** 2)).toBe('5 MiB');
  expect(formatBytes(1024 ** 3)).toBe('1 GiB');
  expect(formatBytes(1023.95 * 1024 ** 3)).toBe('1 TiB');
  expect(formatBytes(null)).toBe('—');
});
