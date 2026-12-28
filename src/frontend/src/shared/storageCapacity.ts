export const BYTES_PER_GIGABYTE = 1_000_000_000

export function convertGigabytesToBytes(inputGigabytes: number) {
  return Math.round(inputGigabytes * BYTES_PER_GIGABYTE)
}

export function formatStorageCapacity(storageBytes: number) {
  const unitIndex = Math.min(4, Math.floor(Math.log10(Math.max(1, storageBytes)) / 3))
  return (storageBytes / 1000 ** unitIndex).toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + ['B', 'kB', 'MB', 'GB', 'TB'][unitIndex]
}

export function calculateAvailableStorageBytes(freeBytes: number | null, minimumFreeBytes: number, reservedBytes: number) {
  return Math.max(0, (freeBytes ?? 0) - Math.max(reservedBytes, minimumFreeBytes))
}
