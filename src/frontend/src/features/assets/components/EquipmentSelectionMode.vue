<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { ToggleGroup, ToggleGroupItem } from '@/shared/ui'
const { t } = useI18n()
const isSetupMode = defineModel<boolean>({ required: true })
</script>

<template>
  <ToggleGroup class="w-full" type="single" :allow-empty="false" :aria-label="t('assetDeviceFilter')"
    :model-value="isSetupMode ? 'setup' : 'individual'" @update:model-value="isSetupMode = $event === 'setup'">
    <ToggleGroupItem class="flex-1" value="setup">{{ t('equipmentSetup') }}</ToggleGroupItem>
    <ToggleGroupItem class="flex-1" value="individual">{{ t('individualEquipment') }}</ToggleGroupItem>
  </ToggleGroup>
</template>
