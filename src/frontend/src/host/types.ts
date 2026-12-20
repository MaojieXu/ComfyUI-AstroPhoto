import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'
import type { InjectionKey } from 'vue'

export type Confirm = (title: string, message: string) => Promise<boolean | null>
export const confirmKey: InjectionKey<Confirm> = Symbol('confirm')
export type HostEvents = Pick<ComfyApp['api'], 'addEventListener' | 'removeEventListener' | 'addCustomEventListener' | 'removeCustomEventListener'>

export type Host = Pick<ComfyApp, 'registerExtension' | 'extensionManager' | 'ui'> & {
  api: Pick<ComfyApp['api'], 'fetchApi'> & HostEvents
}
