/** Host field IDs and physical slots are stable across locale changes. */
export type Source = {
  direction: 'input' | 'output'
  port: string
  slot: number
  sequence: boolean
}
export type Viewer = {
  id: string
  sources: Source[]
  default: number
  compareInputs?: boolean
}
export type Control = {
  id: string
  kind: 'slider' | 'number' | 'toggle' | 'select' | 'rect' | 'points'
    | 'file-source' | 'folder-source' | 'member' | 'members' | 'image-catalog' | 'folder-catalog'
  default: unknown
  min?: number
  max?: number
  step?: number
  options?: string[]
  view?: string
  relativeTo?: string
  cropOutput?: string
}
export type Definition = {
  viewers: Viewer[]
  controls: Control[]
  batch?: string
  inputs: string[]
  dynamicInputs?: string[]
  importSink?: boolean
  managedSoftware?: boolean
}
export type ResourceControl = 'file-source' | 'folder-source' | 'member' | 'members' | 'image-catalog' | 'folder-catalog'
export const resourceControls: readonly string[] = ['file-source', 'folder-source', 'member', 'members', 'image-catalog', 'folder-catalog']

export function isResettable(field: Control) {
  return field.default !== undefined && !resourceControls.includes(field.kind)
}

export type NamedSource = Source & { label: string }
export type Field = Control & { label: string; value: unknown; disabled: boolean }
export type DisplayMode = 'none' | 'normal' | 'strong'
export type Size = [number, number]
export type Rect = [number, number, number, number]
export type Picture = {
  url: string
  width: number
  height: number
  original: Size
  generation: number
  formal: boolean
  placement?: Rect
  independent: boolean
}
export type ViewState = {
  expanded: boolean
  inspector: boolean
  sources: NamedSource[]
  selected: number
  comparison: number
  frame: number
  count: number
  mode: DisplayMode
  linked: boolean
  busy: boolean
  status: string
  stale: boolean
  image?: Picture
  before?: Picture
}
export type ViewerActions = {
  expand(value: boolean): void
  inspect(value: boolean): void
  select(index: number): void
  compare(index: number): void
  frame(index: number): void
  display(mode: DisplayMode, linked: boolean): void
  native(): void
  refresh(): void
  reset(): void
  write(id: string, value: unknown): void
}
export type ViewProps = {
  title: string
  zh: boolean
  disabled: boolean
  subgraph: boolean
  fields: Field[]
  viewerId: string
  state: ViewState
  actions: ViewerActions
}
