<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'

defineProps<{ message: string; busy: boolean }>()
const emit = defineEmits<{ verify: [] }>()
const { t } = useI18n()
</script>

<template>
  <section class="retry-pending" role="alert">
    <p>{{ message }}</p>
    <Button type="button" size="sm" variant="secondary" :disabled="busy" @click="emit('verify')">{{ t('checkOperationStatus') }}</Button>
  </section>
</template>

<style scoped>
.task-detail .retry-pending p { margin: 0; }
</style>
