<script setup lang="ts">
import FeedbackDetails from '@/shared/components/FeedbackDetails.vue'
import { ApiError } from '@/api/errors'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { reference } from '../feedback'

const props = defineProps<{ error: unknown }>()
const { t } = useI18n()
const details = computed(() => {
  const error = props.error
  if (!(error instanceof ApiError)) return ''
  const id = reference(error)
  return [
    /^[A-Z][A-Z0-9_]{1,63}$/.test(error.code) && error.code,
    error.status && `HTTP ${error.status}`,
    id && t('requestReference', { id }),
  ].filter(Boolean).join(' · ')
})
</script>

<template>
  <FeedbackDetails v-if="details" :text="details" />
</template>
