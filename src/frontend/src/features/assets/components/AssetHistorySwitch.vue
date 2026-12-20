<script setup lang="ts">
import { useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import { Switch } from '@/shared/ui'

defineProps<{ disabled?: boolean }>()
const historical = defineModel<boolean>({ required: true })
const id = useId()
const { t } = useI18n()
</script>

<template>
  <FormItem :id v-slot="{ control }" size="compact" :label="t('historicalImport')" :tooltip="t('assetHistoricalEquipment')">
    <Switch v-bind="control" v-model="historical" :aria-label="t('historicalImport')" :disabled />
  </FormItem>
</template>
