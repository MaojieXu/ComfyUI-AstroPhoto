import { computed, ref, shallowRef, watch, type Ref } from 'vue'
import type { ImportInput, ImportPlan, MediaType, PlanItem } from '@/api/media/mediaTypes'
import type { mediaService } from '@/api/media/mediaService'
import { ApiError } from '@/api/errors'
import { useAssetImportDetails } from './useAssetImportDetails'

export type ImportSourceKind = 'browser' | 'host_paths' | 'host_directory' | 'library_source'
type MediaApi = ReturnType<typeof mediaService>

export function useAssetImportPlan(
  api: Ref<MediaApi | undefined>,
  enabled: Ref<boolean>,
  busy: Ref<boolean>,
  runRequest: (action: (signal: AbortSignal) => Promise<void>) => Promise<void>,
  appendTarget?: ImportInput['append_to'],
  sourceOverride?: ImportInput['source'],
  initialMediaType?: MediaType,
  projectTarget?: ImportInput['project_target'],
) {
  const mediaType = ref<MediaType>(initialMediaType ?? (appendTarget ? 'sequence' : sourceOverride?.kind === 'sequence_frame' ? 'image' : 'sequence'))
  const sourceKind = ref<ImportSourceKind>(sourceOverride ? 'library_source' : 'browser')
  const files = ref<File[]>([])
  const hostPaths = ref('')
  const hostDirectory = ref('')
  const plan = shallowRef<ImportPlan>()
  const planItems = ref<PlanItem[]>([])
  const removed = ref<number[]>([])
  const phase = ref<'selecting' | 'review' | 'details' | 'accepted'>('selecting')
  const uploaded = new Set<string>()
  // Retain ownership even if returning to selection invalidates the displayed plan.
  let previewId: string | undefined
  const uploadedCount = ref(0)
  const { fields, input: draft, applyPrefill, planEdited } = useAssetImportDetails(mediaType, plan, appendTarget)

  const canInspect = computed(() => enabled.value && (
    !!sourceOverride
    || (sourceKind.value === 'browser' && files.value.length > 0)
    || (sourceKind.value === 'host_paths' && hostPaths.value.split(/\r?\n/).some(value => value.trim()))
    || (sourceKind.value === 'host_directory' && !!hostDirectory.value.trim())
  ))
  const uploading = ref(false)
  const activeItems = computed(() => {
    const excluded = new Set(removed.value)
    return planItems.value.filter(item => !excluded.has(item.source_index))
  })
  const selectionEdited = computed(() => removed.value.length > 0
    || planItems.value.some((item, index) => item.source_index !== plan.value?.items[index]?.source_index))
  const needsRecheck = computed(() => planEdited.value || selectionEdited.value)
  const canReview = computed(() => enabled.value && !!plan.value && plan.value.state !== 'checking'
    && activeItems.value.length > 0 && !busy.value)
  const canCommit = computed(() => (phase.value === 'details' || (!!appendTarget && phase.value === 'review')) && canReview.value && !needsRecheck.value
    && plan.value?.allowed === true)

  function clearPlan() {
    plan.value = undefined
    planItems.value = []
    removed.value = []
    fields.itemNames.value = {}
    fields.name.value = ''
    planEdited.value = false
  }

  watch([mediaType, sourceKind, files, hostPaths, hostDirectory], () => {
    if (plan.value && phase.value === 'selecting') clearPlan()
  }, { flush: 'sync' })

  async function uploadFiles(api: MediaApi, signal: AbortSignal) {
    const items: { upload_id: string; name: string }[] = []
    uploadedCount.value = 0
    uploading.value = true
    for (const file of files.value) {
      signal.throwIfAborted()
      const uploadId = crypto.randomUUID()
      uploaded.add(uploadId)
      const receipt = await api.upload(file, signal, uploadId)
      signal.throwIfAborted()
      items.push({ upload_id: receipt.upload_id, name: file.name })
      uploadedCount.value = items.length
    }
    uploading.value = false
    return items
  }

  function input(source: ImportInput['source']) {
    const data = draft(source)
    if (projectTarget) data.project_target = projectTarget
    return data
  }

  function sourceWithoutUpload(): ImportInput['source'] | undefined {
    if (sourceOverride) return sourceOverride
    if (sourceKind.value === 'host_directory') {
      const directory = hostDirectory.value.trim()
      return directory ? { kind: 'host_directory', directory } : undefined
    }
    if (sourceKind.value === 'host_paths') {
      const paths = hostPaths.value.split(/\r?\n/).map(value => value.trim()).filter(Boolean)
      return paths.length ? { kind: 'host_paths', paths } : undefined
    }
    return undefined
  }

  async function loadAllPlanPages(api: MediaApi, first: ImportPlan, signal: AbortSignal) {
    const items = [...first.items]
    let cursor = first.next_cursor
    const seen = new Set<string>()
    while (cursor) {
      if (seen.has(cursor)) throw new TypeError('Repeated import plan cursor')
      seen.add(cursor)
      if (signal.aborted) throw new DOMException('Request cancelled', 'AbortError')
      const next = await api.readPlan(first.preview_id, cursor, signal)
      items.push(...next.items)
      cursor = next.next_cursor
    }
    return items
  }

  async function check(mode: 'initial' | 'recheck' | 'refresh') {
    if (!api.value || !canInspect.value || busy.value || phase.value === 'accepted') return
    const previous = plan.value
    if (mode === 'initial') {
      if (phase.value !== 'selecting') return
      if (previous) {
        phase.value = 'review'
        return
      }
    } else if (!previous || phase.value === 'selecting' || (mode === 'recheck' && !canReview.value)) return

    const service = api.value
    await runRequest(async signal => {
      try {
        let next: ImportPlan
        if (previous) {
          next = mode === 'refresh'
            ? await service.readPlan(previous.preview_id, undefined, signal)
            : await service.preview(input({
              kind: 'plan', preview_id: previous.preview_id,
              indices: activeItems.value.map(item => item.source_index),
            }), signal)
        } else {
          await releaseDraft(service, signal)
          signal.throwIfAborted()
          const source = sourceWithoutUpload() ?? { kind: 'uploads' as const, items: await uploadFiles(service, signal) }
          signal.throwIfAborted()
          next = await service.preview(input(source), signal)
        }
        signal.throwIfAborted()
        // A new preview supersedes the old ID even if loading a later page fails.
        previewId = next.preview_id
        plan.value = next
        planItems.value = []
        removed.value = []
        planEdited.value = false
        if (!previous) phase.value = 'review'
        const items = await loadAllPlanPages(service, next, signal)
        signal.throwIfAborted()
        plan.value = { ...next, items, total: items.length, next_cursor: null }
        planItems.value = items
        if (sourceOverride) applyPrefill(next)
      } catch (cause) {
        uploading.value = false
        if (!signal.aborted && !previewId) await releaseUploads(service, signal)
        throw cause
      }
    })
  }

  function removeItem(sourceIndex: number) {
    if (phase.value === 'review' && canReview.value && !removed.value.includes(sourceIndex))
      removed.value = [...removed.value, sourceIndex]
  }

  function moveItem(sourceIndex: number, delta: number) {
    if (phase.value !== 'review' || mediaType.value !== 'sequence' || !canReview.value) return
    const visible = activeItems.value
    const index = visible.findIndex(item => item.source_index === sourceIndex)
    const targetIndex = index + delta
    if (index < 0 || targetIndex < 0 || targetIndex >= visible.length) return
    const next = [...visible]
    const [moved] = next.splice(index, 1)
    if (!moved) return
    next.splice(targetIndex, 0, moved)
    planItems.value = next
  }

  function sortItems(direction: 'ascending' | 'descending' | 'reverse') {
    if (phase.value !== 'review' || mediaType.value !== 'sequence' || !canReview.value) return
    const items = [...activeItems.value]
    if (direction === 'reverse') items.reverse()
    else {
      const order = new Intl.Collator(undefined, { numeric: true })
      items.sort((a, b) => order.compare(a.name, b.name) * (direction === 'ascending' ? 1 : -1))
    }
    planItems.value = items
  }

  function editPlanDetails() {
    if (phase.value === 'review' && canReview.value && !selectionEdited.value) phase.value = 'details'
  }

  function returnToSelection() {
    if (phase.value === 'review' && !busy.value) phase.value = 'selecting'
  }

  async function releaseDraft(service: MediaApi, signal?: AbortSignal) {
    if (previewId) {
      try {
        await service.cancelPreview(previewId, signal)
      } catch (cause) {
        if (!(cause instanceof ApiError && (cause.status === 404 || cause.status === 410))) throw cause
      }
      previewId = undefined
      // Revocation is final even if a later upload release needs a retry.
      if (plan.value) {
        clearPlan()
        phase.value = 'selecting'
      }
      if (!api.value || signal?.aborted) return
    }
    await releaseUploads(service, signal)
  }

  async function releaseUploads(api: MediaApi, signal?: AbortSignal) {
    // A failed selection can contain more uploads than a single plan permits.
    const ids = [...uploaded]
    const batchSize = 1000
    for (let offset = 0; offset < ids.length; offset += batchSize) {
      const batch = ids.slice(offset, offset + batchSize)
      await api.releaseUploads(batch, signal)
      for (const id of batch) uploaded.delete(id)
    }
  }

  function setFiles(value: FileList | null) {
    files.value = value
      ? [...value].sort((left, right) => (left.webkitRelativePath || left.name).localeCompare(right.webkitRelativePath || right.name, undefined, { numeric: true }))
      : []
  }

  return {
    releaseDraft,
    draft: {
      ...fields, mediaType, sourceKind, files, hostPaths, hostDirectory, uploadedCount, uploading, setFiles,
      plan, activeItems, phase, canInspect, canCommit, canReview, needsRecheck, selectionEdited,
      inspect: () => check('initial'), refreshPlan: () => check('refresh'), rerecheck: () => check('recheck'),
      removeItem, moveItem, sortItems, editPlanDetails, returnToSelection,
    },
  }
}
