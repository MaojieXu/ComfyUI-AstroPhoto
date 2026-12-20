import { computed, ref, shallowRef, watch, type Ref } from 'vue'
import type { ImportInput, ImportPlan, MediaType, PlanItem } from '@/api/media/mediaTypes'
import type { mediaService } from '@/api/media/mediaService'
import { ApiError } from '@/api/errors'
import { useAssetImportDetails } from './useAssetImportDetails'
import { movedFiles, sortedFiles, useImportFiles } from './importFiles'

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
  const selection = useImportFiles()
  const { files } = selection
  let indexedFiles: File[] = []
  const hostPaths = ref('')
  const hostDirectory = ref('')
  const plan = shallowRef<ImportPlan>()
  const planItems = ref<PlanItem[]>([])
  const removed = ref<number[]>([])
  const phase = ref<'selecting' | 'review' | 'details' | 'accepted'>('selecting')
  const uploaded = new Set<string>()
  const receipts = new Map<string, { file: File; expires: number }>()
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

  function clearPlan(resetNames = true) {
    plan.value = undefined
    planItems.value = []
    removed.value = []
    if (resetNames) {
      fields.itemNames.value = {}
      fields.name.value = ''
    }
    planEdited.value = false
  }

  watch([mediaType, sourceKind, hostPaths, hostDirectory], () => {
    if (phase.value === 'selecting') clearPlan()
  }, { flush: 'sync' })

  // Review indices refer to the original upload order, even after a reorder.
  function updateSelection(next: File[], previous: File[]) {
    const original = plan.value ? indexedFiles : previous
    const positions = new Map(original.map((file, index) => [file, index]))
    const names: Record<number, string> = {}
    next.forEach((file, index) => {
      const prior = positions.get(file)
      if (prior !== undefined && fields.itemNames.value[prior]) names[index] = fields.itemNames.value[prior]
    })
    fields.itemNames.value = names
    if (!next.some(file => positions.has(file))) fields.name.value = ''
    if (plan.value) clearPlan(false)
  }

  watch(files, (next, previous) => {
    if (phase.value === 'selecting') updateSelection(next, previous)
  }, { flush: 'sync' })

  // Reuse only the actual File objects from this draft, never a duplicate hint.
  function reusableIds() {
    const ids = new Map<File, string[]>()
    const now = Date.now()
    for (const [id, receipt] of receipts) {
      if (receipt.expires <= now || !Number.isFinite(receipt.expires)) continue
      const bucket = ids.get(receipt.file)
      if (bucket) bucket.push(id)
      else ids.set(receipt.file, [id])
    }
    return files.value.map(file => ids.get(file)?.pop())
  }

  async function uploadFiles(api: MediaApi, signal: AbortSignal) {
    const reuse = reusableIds()
    await releaseUploads(api, signal, new Set(reuse))
    indexedFiles = files.value
    const items: { upload_id: string; name: string }[] = []
    uploadedCount.value = 0
    uploading.value = true
    for (const [index, file] of indexedFiles.entries()) {
      signal.throwIfAborted()
      let id = reuse[index]
      if (!id) {
        const uploadId = crypto.randomUUID()
        uploaded.add(uploadId)
        const receipt = await api.upload(file, signal, uploadId)
        signal.throwIfAborted()
        id = receipt.upload_id
        receipts.set(id, { file, expires: Date.parse(receipt.expires_at_utc) })
      }
      items.push({ upload_id: id, name: file.name })
      uploadedCount.value = items.length
    }
    uploading.value = false
    return items
  }

  function input(source: ImportInput['source']) {
    const data = draft(source, phase.value === 'details')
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
    if (mode === 'initial' && phase.value === 'selecting' && sourceKind.value === 'browser') {
      selection.resolveDuplicates(false)
      if (plan.value?.expires_at_utc && Date.parse(plan.value.expires_at_utc) <= Date.now())
        updateSelection(files.value, indexedFiles)
    }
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
          await revokePreview(service, signal)
          if (sourceKind.value !== 'browser') await releaseUploads(service, signal)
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
        // Retained names are drafts until the user can edit them and confirm alternatives.
        if (mode !== 'refresh') {
          planEdited.value = phase.value !== 'details' && !appendTarget
            && (!!fields.name.value.trim() || Object.values(fields.itemNames.value).some(name => name.trim()))
        }
        if (!previous) phase.value = 'review'
        const items = await loadAllPlanPages(service, next, signal)
        signal.throwIfAborted()
        plan.value = { ...next, items, total: items.length, next_cursor: null }
        planItems.value = items
        if (sourceOverride) applyPrefill(next)
      } catch (cause) {
        uploading.value = false
        if (!signal.aborted && !previewId) {
          // Keep successful transfers for retry but release unconfirmed upload IDs.
          await releaseUploads(service, signal, new Set(receipts.keys()))
        }
        throw cause
      }
    })
  }

  function removeItem(sourceIndex: number) {
    if (phase.value === 'selecting' && !busy.value) {
      if (files.value.length === 1) selection.clearFiles()
      else files.value = files.value.filter((_, i) => i !== sourceIndex)
      return
    }
    if (phase.value === 'review' && canReview.value && !removed.value.includes(sourceIndex))
      removed.value = [...removed.value, sourceIndex]
  }

  function moveItem(sourceIndex: number, delta: number) {
    if (phase.value === 'selecting' && !busy.value) {
      files.value = movedFiles(files.value, sourceIndex, delta)
    } else if (mediaType.value === 'sequence' && canReview.value) {
      const visible = activeItems.value
      planItems.value = movedFiles(visible, visible.findIndex(item => item.source_index === sourceIndex), delta)
    }
  }

  function sortItems(direction: 'ascending' | 'descending' | 'reverse') {
    if (phase.value === 'selecting' && !busy.value) files.value = sortedFiles(files.value, direction)
    else if (mediaType.value === 'sequence' && canReview.value) planItems.value = sortedFiles(activeItems.value, direction)
  }

  function editPlanDetails() {
    if (phase.value === 'review' && canReview.value && !selectionEdited.value) phase.value = 'details'
  }

  function returnToSelection() {
    if (phase.value !== 'review' || busy.value) return
    if (sourceKind.value === 'browser' && activeItems.value.length && !plan.value?.next_cursor) {
      files.value = activeItems.value.map(item => indexedFiles[item.source_index]!)
    }
    phase.value = 'selecting'
  }

  async function revokePreview(service: MediaApi, signal?: AbortSignal) {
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
    }
  }

  async function releaseDraft(service: MediaApi, signal?: AbortSignal) {
    await revokePreview(service, signal)
    if (api.value && !signal?.aborted) await releaseUploads(service, signal)
  }

  async function releaseUploads(api: MediaApi, signal?: AbortSignal, keep?: Set<string | undefined>) {
    // A failed selection can contain more uploads than a single plan permits.
    const ids = [...uploaded].filter(id => !keep?.has(id))
    const batchSize = 1000
    for (let offset = 0; offset < ids.length; offset += batchSize) {
      const batch = ids.slice(offset, offset + batchSize)
      await api.releaseUploads(batch, signal)
      for (const id of batch) {
        uploaded.delete(id)
        receipts.delete(id)
      }
    }
  }

  return {
    releaseDraft,
    draft: {
      ...fields, ...selection, mediaType, sourceKind, hostPaths, hostDirectory, uploadedCount, uploading,
      plan, activeItems, phase, canInspect, canCommit, canReview, needsRecheck, selectionEdited,
      inspect: () => check('initial'), refreshPlan: () => check('refresh'), rerecheck: () => check('recheck'),
      removeItem, moveItem, sortItems, editPlanDetails, returnToSelection,
    },
  }
}
