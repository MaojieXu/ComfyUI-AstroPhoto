export function assetSource(instanceId: string, id: number) {
  return `asset:${instanceId}:${id}`
}

export function readAssetSource(value: string) {
  const match = /^asset:([^:]+):(\d+)$/.exec(value)
  if (match) return { instanceId: match[1], id: Number(match[2]) }
}
