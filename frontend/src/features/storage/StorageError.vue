<script setup lang="ts">
import { useIssueNotice } from '../../shared/IssueNotice';
import { useErrorText } from '../../i18n/errorText';

const props = withDefaults(defineProps<{ code: string; notify?: boolean; retry?: () => void }>(), { notify: true });
const message = useErrorText();
useIssueNotice(() => props.code && props.notify ? { title: message(props.code), code: props.code, retry: props.retry } : undefined);
</script>

<template>
  <span v-if="!notify">{{ message(code) }} <code>{{ code }}</code></span>
</template>
