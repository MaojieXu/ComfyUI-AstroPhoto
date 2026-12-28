import { computed, ref, shallowRef, watch, type Ref } from 'vue'
import type { ImportInput, ImportPlanResponse, MediaType, ImportPlanItemResponse } from '@/api/media/mediaTypes'
import type { createMediaService } from '@/api/media/mediaService'
import { ApiError } from '@/api/errors'
import { useAssetImportDetails } from './useAssetImportDetails'
import { moveImportFile as moveFileInList, sortImportFiles as sortFilesInList } from './importFiles'

type MediaApi = ReturnType<typeof createMediaService>

export function useAssetImportPlan(
  api: Ref<MediaApi | undefined>,
  enabled: Ref<boolean>,
  busy: Ref<boolean>,
  runImportRequest: (executeImportOperation: (signal: AbortSignal) => Promise<void>) => Promise<void>,
  appendTarget?: ImportInput['append_to'],
  sourceOverride?: ImportInput['source'],
  initialMediaType?: MediaType,
) {
  const mediaType = ref<MediaType>(initialMediaType ?? (appendTarget ? 'sequence' : sourceOverride?.kind === 'sequence_frame' ? 'image' : 'sequence'))
  const sourceLabel = ref('')
  const pickerIssue = ref<'busy' | 'unavailable'>()
  const plan = shallowRef<ImportPlanResponse>()
  const planItems = ref<ImportPlanItemResponse[]>([])
  const locationOverrides = ref<Record<number, number>>({})
  watch(plan, () => { locationOverrides.value = {} }, { flush: 'sync' })
  const importDestinations = computed(() => plan.value?.targets?.map(importDestination => {
    const selectedLocation = plan.value?.locations?.find(storageLocation => storageLocation.id === locationOverrides.value[importDestination.unit_index])
    return selectedLocation ? { unit_index: importDestination.unit_index, storage_location_id: selectedLocation.id,
      expected_version: selectedLocation.version } : importDestination
  }))
  function selectImportLocation(locationId: number, unitIndex?: number) {
    if (unitIndex === undefined) {
      locationOverrides.value = Object.fromEntries((plan.value?.targets ?? []).map(importDestination => [importDestination.unit_index, locationId]))
    } else locationOverrides.value[unitIndex] = locationId
  }
  const removedSourceIndices = ref<number[]>([])
  const phase = ref<'selecting' | 'review' | 'details' | 'accepted'>('selecting')
  let previewId: string | undefined
  const { fields, buildImportInput, applyPrefill, planEdited } = useAssetImportDetails(mediaType, plan, appendTarget)

  const canInspect = computed(() => enabled.value && !!sourceOverride)
  const activeItems = computed(() => {
    const excludedSourceIndices = new Set(removedSourceIndices.value)
    return planItems.value.filter(planItem => !excludedSourceIndices.has(planItem.source_index))
  })
  const selectionEdited = computed(() => removedSourceIndices.value.length > 0
    || planItems.value.some((planItem, planIndex) => planItem.source_index !== plan.value?.items[planIndex]?.source_index))
  const needsRecheck = computed(() => planEdited.value || selectionEdited.value)
  const canReview = computed(() => enabled.value && !!plan.value && plan.value.state !== 'checking'
    && activeItems.value.length > 0 && !busy.value)
  const canCommit = computed(() => (phase.value === 'details' || (!!appendTarget && phase.value === 'review')) && canReview.value && (!sourceOverride && !appendTarget || !needsRecheck.value)
    && plan.value?.allowed === true)

  function clearPlan(shouldResetNames = true) {
    plan.value = undefined
    sourceLabel.value = ''
    pickerIssue.value = undefined
    planItems.value = []
    removedSourceIndices.value = []
    if (shouldResetNames) {
      fields.itemNames.value = {}
      fields.name.value = ''
    }
    planEdited.value = false
  }

  watch(mediaType, () => {
    if (sourceOverride) return
    clearPlan()
    phase.value = 'selecting'
  }, { flush: 'sync' })

  async function pickImportSources(sourceKind: 'files' | 'folder', language: 'zh' | 'en', shouldStartNewSequence = false, shouldReplaceFiles = false) {
    const importService = api.value
    if (!importService || sourceOverride || busy.value || !enabled.value || phase.value === 'accepted') return
    const selectedType = mediaType.value
    const basePlan = shouldReplaceFiles ? undefined : plan.value
    pickerIssue.value = undefined
    await runImportRequest(async signal => {
      const pickerResponse = await importService.pickImportSources(
        sourceKind, selectedType, language, signal, appendTarget, basePlan?.preview_id, shouldStartNewSequence,
      )
      signal.throwIfAborted()
      if (pickerResponse.status !== 'selected') {
        if (pickerResponse.status !== 'cancelled') pickerIssue.value = pickerResponse.status
        return
      }
      const next = pickerResponse.plan
      const selectedFiles = await loadAllPlanPages(importService, next, signal)
      signal.throwIfAborted()
      if (selectedType !== mediaType.value) return
      await revokePreview(importService, signal)
      signal.throwIfAborted()
      previewId = next.preview_id
      sourceLabel.value = basePlan ? '' : pickerResponse.label
      if (shouldReplaceFiles) fields.itemNames.value = {}
      plan.value = { ...next, items: selectedFiles, next_cursor: null }
      planItems.value = selectedFiles
      if (selectedType === 'sequence') {
        if (!basePlan?.items.length) fields.name.value = selectedFiles[0]?.asset_name ?? ''
        for (const sourceFile of selectedFiles) {
          if (sourceFile.unit_index !== selectedFiles[0]?.unit_index && fields.itemNames.value[sourceFile.unit_index] === undefined)
            fields.itemNames.value[sourceFile.unit_index] = sourceFile.asset_name
        }
      } else {
        fields.itemNames.value = Object.fromEntries(selectedFiles.map(sourceFile => [
          sourceFile.source_index, fields.itemNames.value[sourceFile.source_index] ?? sourceFile.asset_name,
        ]))
      }
      planEdited.value = false
      phase.value = appendTarget ? 'review' : 'details'
    })
  }

  async function clearImportSelection() {
    const importService = api.value
    if (!importService || sourceOverride || busy.value || !enabled.value || phase.value === 'accepted' || !plan.value) return
    await runImportRequest(signal => releaseDraft(importService, signal))
  }

  function buildImportSelection(previewId: string) {
    return buildImportInput({ kind: 'plan', preview_id: previewId, indices: activeItems.value.map(sourceFile => sourceFile.source_index) }, true)
  }

  async function loadAllPlanPages(api: MediaApi, first: ImportPlanResponse, signal: AbortSignal) {
    const planPageItems = [...first.items]
    const targetEntriesByUnit = new Map(first.targets?.map(importDestination => [importDestination.unit_index, importDestination]))
    let cursor = first.next_cursor
    const seenCursors = new Set<string>()
    while (cursor) {
      if (seenCursors.has(cursor)) throw new TypeError('Repeated import plan cursor')
      seenCursors.add(cursor)
      if (signal.aborted) throw new DOMException('Request cancelled', 'AbortError')
      const next = await api.readPlan(first.preview_id, cursor, signal)
      planPageItems.push(...next.items)
      for (const importDestination of next.targets ?? []) targetEntriesByUnit.set(importDestination.unit_index, importDestination)
      cursor = next.next_cursor
    }
    if (targetEntriesByUnit.size) first.targets = [...targetEntriesByUnit.values()]
    return planPageItems
  }

  async function refreshImportLocations() {
    const currentPlan = plan.value
    const importService = api.value
    if (!importService || !currentPlan || busy.value) return
    await runImportRequest(async signal => {
      const updatedPlan = await importService.readPlan(currentPlan.preview_id, undefined, signal)
      await loadAllPlanPages(importService, updatedPlan, signal)
      signal.throwIfAborted()
      if (plan.value === currentPlan) plan.value = { ...currentPlan, locations: updatedPlan.locations, targets: updatedPlan.targets, size_warning: updatedPlan.size_warning }
    })
  }

  async function check(checkMode: 'initial' | 'recheck' | 'refresh') {
    if (!api.value || !canInspect.value || busy.value || phase.value === 'accepted') return
    const previous = plan.value
    if (checkMode === 'initial') {
      if (phase.value !== 'selecting') return
      if (previous) {
        phase.value = 'review'
        return
      }
    } else if (!previous || phase.value === 'selecting' || (checkMode === 'recheck' && !canReview.value)) return

    const importService = api.value
    await runImportRequest(async signal => {
      let next: ImportPlanResponse
      if (previous) {
        next = checkMode === 'refresh'
          ? await importService.readPlan(previous.preview_id, undefined, signal)
          : await importService.preview(buildImportInput({
            kind: 'plan', preview_id: previous.preview_id,
            indices: activeItems.value.map(planItem => planItem.source_index),
          }, phase.value === 'details'), signal)
      } else {
        if (!sourceOverride) return
        next = await importService.preview(buildImportInput(sourceOverride, false), signal)
      }
      signal.throwIfAborted()
      // A new preview supersedes the old ID even if loading a later page fails.
      previewId = next.preview_id
      plan.value = next
      planItems.value = []
      removedSourceIndices.value = []
      // Retained names are drafts until the user can edit them and confirm alternatives.
      if (checkMode !== 'refresh') {
        planEdited.value = phase.value !== 'details' && !appendTarget
          && (!!fields.name.value.trim() || Object.values(fields.itemNames.value).some(name => name.trim()))
      }
      if (!previous) phase.value = 'review'
      const loadedPlanItems = await loadAllPlanPages(importService, next, signal)
      signal.throwIfAborted()
      plan.value = { ...next, items: loadedPlanItems, total: loadedPlanItems.length, next_cursor: null }
      planItems.value = loadedPlanItems
      if (sourceOverride) applyPrefill(next)
    })
  }

  function removeImportFile(sourceIndex: number) {
    if (phase.value === 'review' && canReview.value && !removedSourceIndices.value.includes(sourceIndex))
      removedSourceIndices.value = [...removedSourceIndices.value, sourceIndex]
  }

  function moveImportFile(sourceIndex: number, delta: number) {
    if (mediaType.value === 'sequence' && canReview.value) {
      const visibleFiles = activeItems.value
      planItems.value = moveFileInList(visibleFiles, visibleFiles.findIndex(planItem => planItem.source_index === sourceIndex), delta)
    }
  }

  function sortImportFiles(direction: 'ascending' | 'descending' | 'reverse') {
    if (mediaType.value === 'sequence' && canReview.value) planItems.value = sortFilesInList(activeItems.value, direction)
  }

  function editPlanDetails() {
    if (phase.value === 'review' && canReview.value && !selectionEdited.value) phase.value = 'details'
  }

  function returnToSelection() {
    if (phase.value !== 'review' || busy.value) return
    phase.value = 'selecting'
  }

  async function revokePreview(importService: MediaApi, signal?: AbortSignal) {
    if (previewId) {
      try {
        await importService.cancelPreview(previewId, signal)
      } catch (cause) {
        if (!(cause instanceof ApiError && (cause.status === 404 || cause.status === 410))) throw cause
      }
      previewId = undefined
    }
  }

  async function releaseDraft(importService: MediaApi, signal?: AbortSignal) {
    await revokePreview(importService, signal)
    if (plan.value) {
      clearPlan()
      phase.value = 'selecting'
    }
  }

  return {
    releaseDraft,
    draft: {
      ...fields, mediaType, pickImportSources, clearImportSelection, sourceLabel, pickerIssue, buildImportSelection,
      plan, activeItems, phase, canInspect, canCommit, canReview, needsRecheck, selectionEdited,
      importDestinations, selectImportLocation, refreshImportLocations,
      inspect: () => check('initial'), refreshPlan: () => check('refresh'), refreshEditedPlan: () => check('recheck'),
      removeImportFile, moveImportFile, sortImportFiles, editPlanDetails, returnToSelection,
    },
  }
}
