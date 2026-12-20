import { inject, type InjectionKey } from 'vue'
import type { Host } from './types'

type Severity = 'info' | 'warning' | 'error' | 'success'
export type Notify = (severity: Severity, message: string) => void
export const notifyKey: InjectionKey<Notify> = Symbol('hostNotifications')

export function hostNotifications(toast: Host['extensionManager']['toast']): Notify {
  return (severity, message) => {
    try {
      toast[severity](message)
    } catch {
      // Presentation failure must not turn a committed change into a retry.
      console.warn('AstroPhoto: host notification unavailable')
    }
  }
}

export function useHostNotifications() {
  return inject(notifyKey, undefined)
}
