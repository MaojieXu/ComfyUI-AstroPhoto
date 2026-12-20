// Adapted from Comfy-Org/ComfyUI_frontend c62d747 LGraphNodePreview.vue (GPL-3.0).
import { isRecord } from '@/api/errors'

// Read the host's normalized node definition without constructing a node or running widgets.
export function nodePreview(id: string) {
  const definition: unknown = window.LiteGraph?.registered_node_types?.[id]?.nodeData
  const inputs: { name: string; type: string; port: boolean }[] = []
  const outputs: { name: string; type: string }[] = []
  const widgets: { name: string; value: string }[] = []
  if (!isRecord(definition)) return { inputs, outputs, widgets, description: '' }

  const registry = window.app?.widgets
  if (isRecord(definition.inputs)) {
    for (const [name, input] of Object.entries(definition.inputs)) {
      if (!isRecord(input) || input.hidden || typeof input.type !== 'string') continue
      const port = !registry?.[input.type]
      inputs.push({ name, type: input.type, port })
      if (!port && !input.advanced) {
        const choices = input.type === 'COMBO' && Array.isArray(input.options) ? input.options : undefined
        widgets.push({ name, value: String(input.default ?? choices?.[0] ?? '') })
      }
    }
  }
  if (Array.isArray(definition.outputs)) {
    for (const output of definition.outputs) {
      if (typeof output === 'string') outputs.push({ name: output, type: output })
      else if (isRecord(output)) outputs.push({
        name: String(output.name || output.label || output.localized_name || output.type || ''),
        type: String(output.type || ''),
      })
    }
  }
  return { inputs, outputs, widgets, description: typeof definition.description === 'string' ? definition.description : '' }
}
