<script setup lang="ts">
import { computed, reactive } from 'vue'
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import {
  Checkbox,
  Input,
  NumberField,
  NumberFieldDecrement,
  NumberFieldIncrement,
  NumberFieldInput,
  SingleSelect,
  Switch,
  Textarea,
} from '@/shared/ui'

const { t } = useI18n()
const preview = reactive({
  workers: 4,
  resolution: 1024,
  name: 'ASI2600MC Pro',
  type: 'camera',
  defaultDevice: false,
  advanced: false,
  description: true,
  notes: '',
})
const appearanceFlags = ['advanced', 'description'] as const
const nameError = computed(() => preview.name.trim() ? '' : t('required'))
const devices = computed(() => ['camera', 'telescope', 'filter'].map(value => ({ value, name: t(value) })))
const numbers = [
  { key: 'workers', min: 1, max: 16, step: 1 },
  { key: 'resolution', min: 256, max: 4096, step: 256 },
] as const
</script>

<template>
  <div>
    <SettingGroup :title="t('equipment')">
      <FormItem
        id="ap-name"
        v-slot="{ control }"
        :label="t('name')"
        required
        :error="nameError"
      >
        <Input v-model="preview.name" v-bind="control" autocomplete="off" />
      </FormItem>
      <FormItem id="ap-type" v-slot="{ control }" :label="t('type')">
        <SingleSelect
          v-model="preview.type"
          v-bind="control"
          searchable
          :search-label="t('type')"
          :search-placeholder="t('type')"
          :empty-text="t('empty')"
          :accessible-label="t('type')"
          :options="devices"
        />
      </FormItem>
      <FormItem
        id="ap-default"
        v-slot="{ control }"
        :label="t('defaultDevice')"
        size="compact"
      >
        <Checkbox v-model="preview.defaultDevice" v-bind="control" />
      </FormItem>
      <Textarea
        v-model="preview.notes"
        :aria-label="t('notes')"
        :placeholder="t('notes')"
      />
    </SettingGroup>
    <SettingGroup :title="t('processing')">
      <FormItem
        v-for="{ key, min, max, step } in numbers"
        :id="'ap-' + key"
        :key="key"
        v-slot="{ control }"
        :label="t(key)"
        size="number"
      >
        <NumberField
          v-model="preview[key]"
          :min
          :max
          :step
          :format-options="{ useGrouping: false }"
        >
          <NumberFieldDecrement :aria-label="t('decrease', { field: t(key) })" />
          <NumberFieldInput v-bind="control" />
          <NumberFieldIncrement :aria-label="t('increase', { field: t(key) })" />
        </NumberField>
      </FormItem>
    </SettingGroup>
    <SettingGroup :title="t('appearance')">
      <FormItem
        v-for="key in appearanceFlags"
        :id="'ap-' + key"
        :key="key"
        v-slot="{ control }"
        :label="t(key)"
        size="compact"
      >
        <Switch v-model="preview[key]" v-bind="control" />
      </FormItem>
    </SettingGroup>
  </div>
</template>
