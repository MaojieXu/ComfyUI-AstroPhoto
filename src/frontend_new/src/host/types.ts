import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'

export type Host = Pick<ComfyApp, 'registerExtension' | 'extensionManager' | 'ui'> & {
  api: Pick<ComfyApp['api'], 'fetchApi'>
}
