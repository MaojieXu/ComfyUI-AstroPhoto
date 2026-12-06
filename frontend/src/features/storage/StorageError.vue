<script setup lang="ts">
import { useI18n } from 'vue-i18n';
import { useIssueNotice } from '../../shared/IssueNotice';

const props = withDefaults(defineProps<{ code: string; notify?: boolean; retry?: () => void }>(), { notify: true });
const { t } = useI18n();
const message = (code: string) => t('storage.errors.' + code, t('errors.' + code, t('storage.error')));
useIssueNotice(() => props.code && props.notify ? { title: message(props.code), code: props.code, retry: props.retry } : undefined);
</script>

<template>
  <span v-if="!notify">{{ message(code) }} <code>{{ code }}</code></span>
</template>
