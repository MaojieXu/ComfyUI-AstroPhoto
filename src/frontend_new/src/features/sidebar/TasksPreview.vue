<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogOverlay,
  DialogPortal,
  DialogTitle,
  Message,
  Skeleton,
  Spinner,
  TextTooltip,
} from '@/shared/ui'

const { t } = useI18n()
const state = ref<'running' | 'paused' | 'cancelled'>('running')
const confirm = ref(false)
const loading = ref(true)
const actions = { running: 'pause', paused: 'resume', cancelled: 'restart' } as const

function toggleTask() {
  state.value = state.value === 'running' ? 'paused' : 'running'
}

function cancelTask() {
  state.value = 'cancelled'
  confirm.value = false
}
</script>

<template>
  <div>
    <SettingGroup :title="t('stackTask')">
      <div class="ap-line">
        <span>NGC 7000 · 18 / 24</span>
        <Badge
          variant="pill"
          :severity="state === 'running' ? 'success' : 'secondary'"
        >{{ t(state) }}</Badge>
      </div>
      <progress :aria-label="t('stackTask')" :value="18" max="24" />
      <div class="ap-tools">
        <Button variant="primary" @click="toggleTask">
          {{ t(actions[state]) }}
        </Button>
        <Button
          variant="destructive"
          :disabled="state === 'cancelled'"
          @click="confirm = true"
        >{{ t('cancel') }}</Button>
        <TextTooltip :text="t('local')">
          <Button
            variant="muted-textonly"
            size="icon"
            icon="icon-[lucide--info]"
            :aria-label="t('local')"
          />
        </TextTooltip>
      </div>
    </SettingGroup>
    <SettingGroup :title="t('feedback')">
      <Message severity="info">{{ t('local') }}</Message>
      <Message severity="warning" closable :close-label="t('close')">{{ t('warning') }}</Message>
      <Message severity="success">{{ t('success') }}</Message>
      <Message severity="error" closable :close-label="t('close')">{{ t('failure') }}</Message>
    </SettingGroup>
    <SettingGroup :title="t('loading')">
      <div class="ap-line">
        <Spinner v-if="loading" class="busy" />
        <Badge v-else severity="success">{{ t('done') }}</Badge>
        <Button @click="loading = !loading">{{ t(loading ? 'finish' : 'restart') }}</Button>
      </div>
      <template v-if="loading">
        <Skeleton class="placeholder" />
        <Skeleton class="placeholder short" />
      </template>
      <template v-else>NGC7000_RGB.fit · 6248 × 4176</template>
    </SettingGroup>
    <Dialog v-model:open="confirm">
      <DialogPortal>
        <DialogOverlay />
        <DialogContent size="sm">
          <DialogHeader>
            <DialogTitle>{{ t('confirm') }}</DialogTitle>
            <DialogDescription>{{ t('local') }}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button @click="confirm = false">{{ t('back') }}</Button>
            <Button variant="destructive" @click="cancelTask">{{ t('cancel') }}</Button>
          </DialogFooter>
        </DialogContent>
      </DialogPortal>
    </Dialog>
  </div>
</template>

<style scoped>
progress { width: 100%; accent-color: var(--foreground); height: 0.5rem; }
.busy { width: 1.25rem; height: 1.25rem; }
.placeholder { height: 1rem; background: var(--secondary); border-radius: 0.25rem; }
.short { width: 65%; }
</style>
