import { mount, type ComponentMountingOptions } from '@vue/test-utils'
import { h, type Component } from 'vue'
import { TooltipProvider } from '@/shared/ui'

// Standalone forms need the same provider that Sidebar gives its children.
export function mountWithTooltips<T extends Component & (new () => { $props: object })>(component: T, options: ComponentMountingOptions<T>) {
  const { attachTo, global, props, slots } = options
  const host = mount(TooltipProvider, {
    attachTo, global,
    slots: { default: () => h(component, props ?? {}, slots) },
  })
  const child = host.getComponent(component)
  return Object.assign(child, { unmount: () => host.unmount() })
}
