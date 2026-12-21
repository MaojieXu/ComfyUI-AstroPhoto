export function assetSource(instanceId: string, id: number, fileId?: number) {
  return `asset:${instanceId}:${id}${fileId === undefined ? '' : ':' + fileId}`
}

export function readAssetSource(value: string) {
  const match = /^asset:([^:]+):(\d+)(?::(\d+))?$/.exec(value)
  if (match) return { instanceId: match[1], id: Number(match[2]), fileId: match[3] === undefined ? undefined : Number(match[3]) }
}
