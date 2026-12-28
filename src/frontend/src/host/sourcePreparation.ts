import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { reactive } from 'vue'

export type SourcePreparationState = 'preparing' | 'ready' | 'disk_full' | 'cache_limit' | 'unavailable'
export const sourceCapacityByNode = reactive(new WeakMap<LGraphNode, { requiredBytes: number; availableBytes: number }>())

export const sourcePreparationByNode = reactive(new WeakMap<LGraphNode, SourcePreparationState>())
