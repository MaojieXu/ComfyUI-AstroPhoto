import type { PreviewActivity } from './nodeEditor'

/** A live render or trial can wait on the host while its previous image remains visible. */
export type PreviewRequestActivity = PreviewActivity & { resourceWaitReason?: string }
