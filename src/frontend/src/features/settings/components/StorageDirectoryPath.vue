<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useHostNotifications } from '@/host/notifications'
import { Button } from '@/shared/ui'

const props = defineProps<{ directoryPath: string }>()
const { t } = useI18n()
const notify = useHostNotifications()
const displayPath = computed(() => {
  const directoryPath = props.directoryPath
  return directoryPath.length > 42 ? directoryPath.slice(0, 12) + '…' + directoryPath.slice(-23) : directoryPath
})

async function copyStorageDirectory() {
  try {
    await navigator.clipboard.writeText(props.directoryPath)
    notify?.('success', t('envCopied'))
  } catch {
    notify?.('error', t('envCopyFailed'))
  }
}
</script>

<template>
  <div class="directory">
    <small :title="directoryPath" :aria-label="directoryPath">{{ displayPath }}</small>
    <Button size="icon" variant="muted-textonly" type="button" icon="icon-[lucide--copy]" :aria-label="t('envCopyPath')" @click="copyStorageDirectory" />
  </div>
</template>

<style scoped>
.directory { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: .25rem; }
small { overflow-wrap: anywhere; user-select: text; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
</style>
