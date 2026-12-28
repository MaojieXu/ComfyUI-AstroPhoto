<script setup lang="ts">
import { ref, watch } from 'vue'
import { Input } from '@/shared/ui'

// Keep the draft editable until change. NumberField clamps out-of-bounds coordinates.
const props = defineProps<{ coordinate: number; minimum: number; label: string; disabled?: boolean }>()
const emit = defineEmits<{ commit: [coordinate: number]; cancel: [] }>()
const coordinateDraft = ref<string | number>(props.coordinate)
watch(() => props.coordinate, coordinate => { coordinateDraft.value = coordinate })

function commitCoordinate(event: Event) {
  const coordinateInput = event.currentTarget as HTMLInputElement
  const draftCoordinate = coordinateInput.valueAsNumber
  // Restore the accepted value first. Only the editor can validate the entire rectangle.
  coordinateDraft.value = props.coordinate
  coordinateInput.value = String(props.coordinate)
  if (draftCoordinate !== props.coordinate) emit('commit', draftCoordinate)
}

function finishCoordinateEdit(event: KeyboardEvent) {
  if (event.key !== 'Escape' && event.key !== 'Enter') return
  event.preventDefault()
  event.stopPropagation()
  const coordinateInput = event.currentTarget as HTMLInputElement
  if (event.key === 'Escape') {
    coordinateDraft.value = props.coordinate
    coordinateInput.value = String(props.coordinate)
    emit('cancel')
  }
  coordinateInput.blur()
}
</script>

<template>
  <Input v-model="coordinateDraft" type="number" class="h-8 px-2 py-1" :min="minimum" step="1" :disabled
    :aria-label="label" @change="commitCoordinate" @keydown="finishCoordinateEdit" />
</template>
