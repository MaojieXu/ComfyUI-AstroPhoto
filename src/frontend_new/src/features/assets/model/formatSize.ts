export function formatSize(bytes: number) {
  const unit = Math.min(4, Math.floor(Math.log2(Math.max(1, bytes)) / 10))
  return (bytes / 1024 ** unit).toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + ['B','KiB','MiB','GiB','TiB'][unit]
}
