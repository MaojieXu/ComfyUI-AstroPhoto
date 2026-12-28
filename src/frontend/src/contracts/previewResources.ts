import type { PreviewActivity } from './nodeEditor'

/** A live render or trial can wait on the host while its previous image remains visible. */
export type ResourceWaitStatus = { waitReason: string; memoryDeficitBytes: number | null }
export type PreviewRequestActivity = PreviewActivity & { resourceWaitStatus?: ResourceWaitStatus }
