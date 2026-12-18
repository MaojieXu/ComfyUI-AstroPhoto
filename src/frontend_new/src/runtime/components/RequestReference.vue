<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { reference } from '../feedback'

const props = defineProps<{ error: unknown }>()
const { t } = useI18n()
const id = computed(() => reference(props.error))
</script>

<template>
  <small v-if="id">{{ t('requestReference', { id }) }}</small>
</template>
