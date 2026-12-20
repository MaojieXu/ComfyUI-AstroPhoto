import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'
import type { AssetDetail, AssetRelation, AssetSummary, FilePage, Owner, ReferencePage, SourcePage, Sync } from '../model/types'
import { assetService } from '../services/assetService'

export function useAssetDetail(owner: Owner, sync: Sync, active: Ref<boolean>) {
  const selectedId = ref<number>()
  const selectedMatch = ref<AssetSummary['match']>(null)
  const filePageBusy = ref(false)
  const filePageError = shallowRef<unknown>()
  let fileRequest: AbortController | undefined
  const fileCursors = new Set<string>()
  function resetFilePage() {
    fileRequest?.abort()
    fileRequest = undefined
    filePageBusy.value = false
    filePageError.value = undefined
    fileCursors.clear()
  }
  onScopeDispose(() => fileRequest?.abort())

  const detailObserver = sync.observe<AssetDetail>('library', (target, signal) => {
    if (!selectedId.value) return Promise.reject(new Error('No asset selected'))
    return assetService(owner.client, target).detail(selectedId.value, signal)
  }, { capability: 'assets' })
  const detail = detailObserver.state
  const filesObserver = sync.observe<FilePage>('library', (target, signal) => {
    const current = detail.value.phase === 'ready' ? detail.value.data : undefined
    if (!current || current.id !== selectedId.value) return Promise.reject(new Error('Asset details are unavailable'))
    return assetService(owner.client, target).files(current.id, current.row_version, {
      limit: 100, start_position: selectedMatch.value?.position,
    }, signal)
  }, { capability: 'assets' })
  function observeReferences(relation: AssetRelation) {
    return sync.observe<ReferencePage>('library', (target, signal) => {
      if (!selectedId.value) return Promise.reject(new Error('No asset selected'))
      return assetService(owner.client, target).references(selectedId.value, relation, signal)
    }, { capability: 'asset_relations' })
  }
  const referencesObserver = observeReferences('derived_result')
  const projectsObserver = observeReferences('project')
  const provenanceObserver = sync.observe<SourcePage>('library', (target, signal) => {
    if (!selectedId.value) return Promise.reject(new Error('No asset selected'))
    return assetService(owner.client, target).provenance(selectedId.value, signal)
  }, { capability: 'asset_relations' })
  const files = filesObserver.state
  watch(files, state => {
    if (state.phase !== 'ready') resetFilePage()
  }, { flush: 'sync' })
  const matchedFileId = computed(() => {
    const match = selectedMatch.value
    const page = files.value.phase === 'ready' ? files.value.data : undefined
    if (!match || !page || page.asset_id !== selectedId.value) return undefined
    const first = page.items[0]
    return first?.position === match.position && first.file_id === match.file_id ? first.file_id : undefined
  })
  const matchMissing = computed(() => !!selectedMatch.value && files.value.phase === 'ready' && matchedFileId.value === undefined)
  function showAllFiles() {
    selectedMatch.value = null
    filesObserver.refresh()
  }
  const references = referencesObserver.state
  const projects = projectsObserver.state
  const provenance = provenanceObserver.state
  const currentDetail = computed(() => detail.value.phase === 'ready' && detail.value.data.id === selectedId.value
    ? detail.value.data : undefined)
  const currentFiles = computed(() => files.value.phase === 'ready' && files.value.data.asset_id === selectedId.value
    ? files.value.data : undefined)

  watch([active, selectedId], ([visible, id], [, previous]) => {
    if (id !== previous) detailObserver.setVisible(false)
    detailObserver.setVisible(visible && id !== undefined)
  }, { immediate: true })
  watch([active, currentDetail], ([visible, asset]) => {
    const loaded = visible && !!asset
    filesObserver.setVisible(loaded)
    referencesObserver.setVisible(loaded)
    projectsObserver.setVisible(loaded)
    provenanceObserver.setVisible(loaded)
  }, { immediate: true })
  onScopeDispose(detailObserver.dispose)
  onScopeDispose(filesObserver.dispose)
  onScopeDispose(referencesObserver.dispose)
  onScopeDispose(projectsObserver.dispose)
  onScopeDispose(provenanceObserver.dispose)

  async function loadFilePage(after: string) {
    const current = detail.value.phase === 'ready' ? detail.value.data : undefined
    const page = files.value.phase === 'ready' ? files.value.data : undefined
    const target = owner.availableStorageTarget('assets')
    if (!active.value || !current || !page || !target || !after || page.next_cursor !== after || filePageBusy.value || filePageError.value
      || selectedId.value !== current.id || page.asset_id !== current.id || page.row_version !== current.row_version) return
    const controller = new AbortController()
    const stillCurrent = () => !controller.signal.aborted && target === owner.availableStorageTarget('assets')
      && selectedId.value === current.id && detail.value.phase === 'ready' && detail.value.data === current
      && files.value.phase === 'ready' && files.value.data === page
    fileRequest = controller
    filePageBusy.value = true
    try {
      const next = await assetService(owner.client, target).files(current.id, current.row_version, { after, limit: 100 }, controller.signal)
      if (!stillCurrent()) return
      if (next.next_cursor && (next.next_cursor === after || fileCursors.has(next.next_cursor))) throw new TypeError('Repeated file cursor')
      const ids = new Set(page.items.map(item => item.file_id))
      const items = [...page.items]
      for (const file of next.items) {
        if (ids.has(file.file_id)) continue
        ids.add(file.file_id)
        items.push(file)
      }
      fileCursors.add(after)
      filesObserver.accept({ ...next, items })
    } catch (error) {
      if (stillCurrent()) filePageError.value = error
    } finally {
      if (fileRequest === controller) {
        fileRequest = undefined
        filePageBusy.value = false
      }
    }
  }

  function retryFilePage() {
    const after = files.value.phase === 'ready' ? files.value.data.next_cursor : null
    if (!after) return
    filePageError.value = undefined
    return loadFilePage(after)
  }

  return {
    selectedId, selectedMatch, detail, files, references, projects, projectsObserver, provenance, currentDetail, currentFiles,
    referencesObserver, provenanceObserver, acceptDetail: detailObserver.accept,
    retryDetail: detailObserver.refresh, retryFiles: filesObserver.refresh, matchedFileId, matchMissing, showAllFiles,
    filePageBusy, filePageError, retryFilePage, loadFilePage,
  }
}
