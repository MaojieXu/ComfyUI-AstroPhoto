<script setup lang="ts">
import { watch } from 'vue';
import { notifyHost } from '../../host/notify';
import { useI18n } from 'vue-i18n';
import Message from '@comfyorg/design-system/message/Message';

const props = withDefaults(defineProps<{ code: string; notify?: boolean }>(), { notify: true });
const { t } = useI18n();
const message = (code: string) => t('storage.errors.' + code, t('errors.' + code, t('storage.error')));
watch(() => props.code, code => { if (code && props.notify !== false) notifyHost('error', message(code) + ' · ' + code); }, { immediate: true });
</script>

<template>
  <Message severity="error">{{ message(code) }} <code>{{ code }}</code></Message>
</template>
