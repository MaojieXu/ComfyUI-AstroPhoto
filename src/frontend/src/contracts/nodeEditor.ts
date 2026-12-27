import type { PixelFrame } from './pixelFrame'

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
  linearDisplay?: boolean
}
export type VisibleWhen = {
  field: string
  values: (string | boolean)[]
}
export type LocalizedHelpText = {
  en: string
  zh: string
}
export type ParameterHelp = {
  summary?: LocalizedHelpText
  description?: LocalizedHelpText
  tips?: LocalizedHelpText[]
}
export type Control = {
  id: string
  kind: 'slider' | 'number' | 'toggle' | 'select' | 'rect' | 'points' | 'regions'
    | 'matrix-source' | 'file-source' | 'folder-source' | 'member' | 'members' | 'image-catalog' | 'folder-catalog'
  default: unknown
  min?: number
  max?: number
  step?: number
  options?: string[]
  group?: { en: string; zh: string }
  optionLabels?: { value: string; en: string; zh: string }[]
  segmented?: boolean
  view?: string
  regions?: { autoFilter?: string; grid: string | null; defaultSize: Size; overrides: Record<string, string>; indicators: string[] }
  relativeTo?: string
  cropOutput?: string
  advanced?: boolean
  visibleWhen?: VisibleWhen
  help?: ParameterHelp
}
export type Definition = {
  viewers: Viewer[]
  controls: Control[]
  batch?: string
  inputs: string[]
  optionalInputs?: string[]
  dynamicInputs?: string[]
  importSink?: boolean
  managedSoftware?: boolean
}
export type ResourceControl = 'matrix-source' | 'file-source' | 'folder-source' | 'member' | 'members' | 'image-catalog' | 'folder-catalog'
export const resourceControls: readonly string[] = ['matrix-source', 'file-source', 'folder-source', 'member', 'members', 'image-catalog', 'folder-catalog']

export function isResettable(field: Control) {
  return field.default !== undefined && !resourceControls.includes(field.kind)
}

export type NamedSource = Source & { label: string }
export type Field = Control & { label: string; value: unknown; disabled: boolean }
export function isFieldVisible(field: Control, fields: readonly Field[]) {
  const condition = field.visibleWhen
  if (!condition) return true
  const source = fields.find(item => item.id === condition.field)
  return (typeof source?.value === 'string' || typeof source?.value === 'boolean') && condition.values.includes(source.value)
}
export type DisplayMode = 'none' | 'normal' | 'strong'
export type Size = [number, number]
export type Rect = [number, number, number, number]
export type RegionReport = {
  index: number
  total: number
  valid: number[]
  levels: (number | null)[]
  dispersion: (number | null)[]
  residual_sigma: (number | null)[]
  accepted: boolean[]
  reason: string
}
export type Picture = PixelFrame & {
  readPixel?: (x: number, y: number, signal: AbortSignal) => Promise<string>
  loadView?: (size: Size | Rect, signal: AbortSignal, level?: number) => Promise<PixelFrame>
  original: Size
  reports?: RegionReport[]
  detected?: boolean
  samplingSize?: Size
  generation: number
  formal: boolean
  placement?: Rect
  independent: boolean
}
export type PreviewActivity = {
  phase: 'waiting' | 'queued' | 'computing' | 'loading' | 'painting' | 'updated' | 'failed' | 'manual'
  startedAtMs: number
  elapsedMs?: number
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
  sharedStretch?: boolean
  busy: boolean
  status: string
  stale: boolean
  previewActivity?: PreviewActivity
  image?: Picture
  before?: Picture
}
export type ViewerActions = {
  expand(value: boolean): void
  inspect(value: boolean): void
  select(index: number): void
  compare(index: number): void
  frame(index: number): void
  display(mode: DisplayMode, linked: boolean, sharedStretch?: boolean): void
  refresh(): void
  confirmPreviewPaint?(picture: Picture): void
  detectRegions?(): void
  beginSlider?(): void
  endSlider?(): void
  reset(ids?: string[]): void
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
export type NodeViewProps = ViewProps & {
  advancedOpen?: boolean
  toggleAdvanced?: () => void
}
