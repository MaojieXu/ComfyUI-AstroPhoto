import { computed, onActivated, onDeactivated, ref, shallowRef, watch } from 'vue'
import { readPixelFrame } from '@/api/pixelFrame'
import type { PixelFrame } from '@/contracts/pixelFrame'
import type { AssetSummary, Owner } from '../model/types'

interface PreviewInput {
  owner: Owner
  asset: AssetSummary
  fileId?: number
  hover?: boolean
}

export function useAssetPreview(input: PreviewInput) {
  const visible = ref(true)
  onActivated(() => { visible.value = true })
  onDeactivated(() => { visible.value = false })
  const target = computed(() => visible.value && input.asset.media_type !== 'video'
    ? input.owner.availableStorageTarget('asset_preview') : undefined)
  const frame = shallowRef<PixelFrame>()
  const failed = ref(false)
  const attempt = ref(0)
  const preferences = computed(() => input.owner.state.value.snapshot?.preview)
  watch([() => preferences.value?.max_edge, () => input.hover && preferences.value?.hover_delay_ms, target, () => input.asset.id, () => input.asset.row_version, () => input.fileId, attempt],
    ([, , bound, id, version, fileId], _, cleanup) => {
      frame.value = undefined
      failed.value = false
      if (!bound) return
      const controller = new AbortController()
      async function load() {
        const params = new URLSearchParams({ expected_version: String(version) })
        if (fileId !== undefined) params.set('file_id', String(fileId))
        try {
          const response = await input.owner.client.binary('/assets/' + id + '/preview?' + params, {
            target: bound, signal: controller.signal,
          })
          if (controller.signal.aborted || bound !== target.value) return
          frame.value = readPixelFrame(response)
        } catch {
          if (!controller.signal.aborted) failed.value = true
        }
      }
      const timer = input.hover ? setTimeout(load, preferences.value?.hover_delay_ms ?? 120) : undefined
      if (!input.hover) void load()
      cleanup(() => {
        clearTimeout(timer)
        controller.abort()
        frame.value = undefined
      })
    }, { immediate: true, flush: 'sync' })
  return { frame, failed, target, retry: () => { attempt.value++ } }
}
