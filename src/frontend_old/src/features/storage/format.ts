const UNITS = ['B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'] as const;

/** Format a byte value with IEC units and a unit chosen for the magnitude. */
export function formatBytes(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value) || value < 0) return '—';
  if (value < 1024) return `${Math.round(value)} B`;
  let unit = 0;
  let scaled = value;
  while (scaled >= 1024 && unit < UNITS.length - 1) {
    scaled /= 1024;
    unit += 1;
  }
  let rounded = Math.round(scaled * 10) / 10;
  if (rounded >= 1024 && unit < UNITS.length - 1) {
    scaled /= 1024;
    unit += 1;
    rounded = Math.round(scaled * 10) / 10;
  }
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(rounded)} ${UNITS[unit]}`;
}
