import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'
import type { InjectionKey } from 'vue'

export type Confirm = (title: string, message: string) => Promise<boolean | null>
export const confirmKey: InjectionKey<Confirm> = Symbol('confirm')
export type ResolveResourceOwner = (canvasId: number, nodeId?: string) => { workflowTitle: string; nodeTitle?: string } | undefined
export const resourceOwnerKey: InjectionKey<ResolveResourceOwner> = Symbol('resourceOwner')
export type HostEvents = Pick<ComfyApp['api'], 'addEventListener' | 'removeEventListener' | 'addCustomEventListener' | 'removeCustomEventListener'>

export type Host = Pick<ComfyApp, 'registerExtension' | 'extensionManager' | 'ui'
  | 'rootGraphOrUndefined' | 'isGraphReady' | 'configuringGraph'> & {
  api: Pick<ComfyApp['api'], 'fetchApi'> & HostEvents
}
