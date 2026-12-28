import { shallowRef } from 'vue'
import { isRecord } from './errors'
import type { SoftwareOwner } from './software'

type ProductAction = 'inspect' | 'refresh' | 'activate' | 'download' | 'progress'

function parseProductCatalog(catalogResponse: unknown) {
  if (!isRecord(catalogResponse) || !Array.isArray(catalogResponse.products) || !Array.isArray(catalogResponse.devices))
    throw new TypeError('Invalid product catalog')
  const products = catalogResponse.products.map((product: unknown) => {
    if (!isRecord(product) || typeof product.name !== 'string' || typeof product.status !== 'string'
      || !Array.isArray(product.versions) || !product.versions.every(Number.isFinite))
      throw new TypeError('Invalid product')
    return {
      name: product.name, status: product.status, versions: product.versions as number[],
      installed: typeof product.installed === 'string' ? product.installed : undefined,
      latest: typeof product.latest === 'string' ? product.latest : undefined,
      days: typeof product.days === 'number' ? product.days : undefined,
    }
  })
  const devices = catalogResponse.devices.map((device: unknown) => {
    if (!isRecord(device) || typeof device.index !== 'number' || typeof device.name !== 'string')
      throw new TypeError('Invalid compute device')
    return { index: device.index, name: device.name }
  })
  return {
    products, devices,
    received: typeof catalogResponse.received === 'number' ? catalogResponse.received : undefined,
    total: typeof catalogResponse.total === 'number' ? catalogResponse.total : undefined,
  }
}

export type ProductCatalog = ReturnType<typeof parseProductCatalog>
export const modelTransferProgress = shallowRef<Pick<ProductCatalog, 'received' | 'total'>>()

export async function requestSoftwareProducts(
  owner: SoftwareOwner, bundleId: string, productAction: Exclude<ProductAction, 'progress'>, code?: string,
) {
  const runtimeTarget = owner.getRuntimeTarget()
  function dispatchProductAction(operation: ProductAction) {
    return owner.softwareClient.json('/software/' + encodeURIComponent(bundleId) + '/products', {
      method: 'POST', target: runtimeTarget, timeoutMs: operation === 'progress' ? 5000 : 1810000,
      body: operation === 'activate' ? { action: operation, code } : { action: operation },
      parse: parseProductCatalog,
    })
  }
  if (productAction === 'inspect' || productAction === 'refresh') return dispatchProductAction(productAction)
  if (modelTransferProgress.value) throw new Error('Product action in progress')
  modelTransferProgress.value = { received: undefined, total: undefined }
  let isPending = true
  let progressTimer: ReturnType<typeof setTimeout> | undefined
  async function observeTransfer() {
    try {
      const progress = await dispatchProductAction('progress')
      if (isPending && runtimeTarget === owner.getRuntimeTarget()) modelTransferProgress.value = progress
    } catch {
      // Missing counters do not imply that the vendor operation failed.
    } finally {
      if (isPending && runtimeTarget === owner.getRuntimeTarget()) progressTimer = setTimeout(observeTransfer, 750)
    }
  }
  progressTimer = setTimeout(observeTransfer, 500)
  try {
    return await dispatchProductAction(productAction)
  } finally {
    isPending = false
    clearTimeout(progressTimer)
    modelTransferProgress.value = undefined
  }
}
