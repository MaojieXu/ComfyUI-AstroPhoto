import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { reactive } from 'vue'

export type SourcePreparationState = 'preparing' | 'ready' | 'disk_full' | 'unavailable'

export const sourcePreparationByNode = reactive(new WeakMap<LGraphNode, SourcePreparationState>())
