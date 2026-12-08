<script setup lang="ts">
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import type { StorageLifecycleController } from './useStorageLifecycle';

const { controller, showReset = true } = defineProps<{ controller: StorageLifecycleController; showReset?: boolean }>();
const { lifecycle, recoveryBusy, phase, canReset, confirmingReset, confirmReset } = controller;
const { t } = useI18n();
</script>

<template>
  <div v-if="lifecycle?.reset?.step === 'completed'" class="ap-scroll" role="status">
    <p>{{ t('storageLifecycle.resetSteps.completed') }}</p>
    <p v-if="lifecycle.reset.backup_path">{{ t('storageLifecycle.backupPath') }}: <code class="ap-storage-path">{{ lifecycle.reset.backup_path }}</code></p>
    <p v-if="lifecycle.reset.workspace_path">{{ t(lifecycle.reset.workspace_created
      ? 'storageLifecycle.newWorkspace' : 'storageLifecycle.reusedWorkspace', { path: lifecycle.reset.workspace_path }) }}</p>
  </div>
  <div v-if="showReset && (canReset || phase === 'resetting')" class="ap-storage-actions">
    <Button class="ap-native-button" variant="secondary" size="md" type="button"
      :disabled="recoveryBusy || confirmingReset || phase === 'resetting'" @click="confirmReset()">
      {{ t('storageLifecycle.reset') }}
    </Button>
  </div>
</template>

<style scoped>
.ap-storage-actions { padding-block: .5rem; }
</style>
