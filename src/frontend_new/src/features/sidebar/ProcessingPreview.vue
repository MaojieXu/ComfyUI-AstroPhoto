<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  Knob,
  RadioGroup,
  RadioGroupItem,
  SingleSelect,
  Slider,
  Switch,
  ToggleGroup,
  ToggleGroupItem,
} from '@/shared/ui'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import InputSlider from '@/shared/components/InputSlider.vue'
import StarComparison from './StarComparison.vue'

const { t } = useI18n()
const settings = reactive({
  strength: 0.35,
  radius: 2,
  gamma: 1,
  automatic: true,
  metadata: false,
  stretch: 'auto',
})
const previewFlags = ['automatic', 'metadata'] as const
const range = ref([5, 95])
const channel = ref('RGB')
const stack = ref('median')
const stretches = computed(() => ['auto', 'linear', 'asinh'].map(value => ({ value, name: t(value) })))
</script>

<template>
  <div>
    <SettingGroup :title="t('adjust')">
      <FormItem
        id="ap-strength"
        v-slot="{ control }"
        :label="t('strength')"
        size="slider"
      >
        <InputSlider
          v-model="settings.strength"
          v-bind="control"
          :label="t('strength')"
          :min="0"
          :max="1"
          :step="0.01"
        />
      </FormItem>
      <FormItem
        id="ap-radius"
        v-slot="{ control }"
        :label="t('radius')"
        size="slider"
      >
        <InputSlider
          v-model="settings.radius"
          v-bind="control"
          :label="t('radius')"
          :min="0"
          :max="20"
          :step="0.5"
        />
      </FormItem>
      <div class="ap-line">
        <span>{{ t('levels') }}</span>
        <output>{{ range[0] }} – {{ range[1] }}%</output>
      </div>
      <Slider
        v-model="range"
        :aria-label="t('levels')"
        :min="0"
        :max="100"
        :min-steps-between-thumbs="1"
      />
      <div class="ap-line">
        <span>{{ t('gamma') }}</span>
        <div class="ap-tools">
          <output>{{ settings.gamma.toFixed(2) }}</output>
          <Knob
            v-model="settings.gamma"
            :min="0.1"
            :max="3"
            :step="0.05"
            :aria-label="t('gamma')"
          />
        </div>
      </div>
    </SettingGroup>
    <SettingGroup :title="t('preview')">
      <FormItem
        v-for="key in previewFlags"
        :id="'ap-' + key"
        :key="key"
        v-slot="{ control }"
        :label="t(key)"
        size="compact"
      >
        <Switch v-model="settings[key]" v-bind="control" />
      </FormItem>
      <FormItem id="ap-stretch" v-slot="{ control }" :label="t('stretch')">
        <SingleSelect
          v-model="settings.stretch"
          v-bind="control"
          :accessible-label="t('stretch')"
          :options="stretches"
        />
      </FormItem>
      <div class="ap-line">
        <span>{{ t('channel') }}</span>
        <ToggleGroup
          v-model="channel"
          type="single"
          :aria-label="t('channel')"
          :allow-empty="false"
        >
          <ToggleGroupItem
            v-for="item in ['RGB', 'R', 'G', 'B']"
            :key="item"
            :value="item"
          >
            {{ item }}
          </ToggleGroupItem>
        </ToggleGroup>
      </div>
    </SettingGroup>
    <SettingGroup :title="t('stack')">
      <RadioGroup v-model="stack" class="ap-tools" :aria-label="t('stack')">
        <label
          v-for="item in ['median', 'mean', 'sigma']"
          :key="item"
          class="ap-tools"
        >
          <RadioGroupItem :value="item" :aria-label="t(item)" />{{ t(item) }}
        </label>
      </RadioGroup>
    </SettingGroup>
    <StarComparison />
  </div>
</template>
