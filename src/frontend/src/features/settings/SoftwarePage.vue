<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadSoftware, software } from '@/api/software'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import { Button, Switch } from '@/shared/ui'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus> }>()
const emit = defineEmits<{ back: [] }>()
const { t, locale } = useI18n()
const language = computed(() => locale.value === 'zh' ? 'zh' : 'en')
const selected = ref('')
const detail = computed(() => software.value?.items.find(item => item.id === selected.value))
const busy = ref(false)
const failed = ref(false)

async function refresh(change?: { id: string; enabled: boolean }) {
  if (busy.value) return
  busy.value = true
  failed.value = false
  try {
    await loadSoftware(props.owner, change)
  } catch {
    failed.value = true
    if (change) await loadSoftware(props.owner).catch(() => undefined)
  } finally {
    busy.value = false
  }
}
onMounted(() => refresh())
</script>

<template>
  <section class="ap-panel software">
    <ResourceDetailHeader :title="detail?.name[language] ?? t('software')"
      @back="detail ? selected = '' : emit('back')" />
    <div class="ap-scroll-body">
      <div v-if="failed" role="alert">
        {{ t('softwareFailed') }}
        <Button variant="muted-textonly" @click="refresh()">{{ t('retry') }}</Button>
      </div>
      <p v-else-if="!software">{{ t('loading') }}</p>
      <p v-else-if="!software.items.length">{{ t('softwareEmpty') }}</p>
      <template v-if="detail">
        <p>{{ detail.description[language] }}</p>
        <dl>
          <dt>{{ t('softwareStatus') }}</dt><dd>{{ t(detail.enabled ? 'softwareOn' : 'softwareOff') }}</dd>
          <dt>{{ t('softwareBase') }}</dt><dd>{{ detail.count }}</dd>
          <dt>{{ t('softwareBatch') }}</dt><dd>{{ detail.nodeIds.length - detail.count }}</dd>
        </dl>
        <h4>{{ t('softwareGroups') }}</h4>
        <dl>
          <template v-for="group in detail.groups" :key="group.name.en">
            <dt>{{ group.name[language] }}</dt><dd>{{ group.count }}</dd>
          </template>
        </dl>
      </template>
      <template v-else>
        <article v-for="item in software?.items" :key="item.id">
          <button type="button" @click="selected = item.id">
            <strong>{{ item.name[language] }}</strong>
            <small>{{ item.description[language] }}</small>
            <small role="status"><i :class="{ enabled: item.enabled }" />
              {{ t(item.enabled ? 'softwareOn' : 'softwareOff') }} · {{ t('softwareTypes', { count: item.nodeIds.length }) }}
              <span aria-hidden="true">›</span>
            </small>
          </button>
          <Switch :aria-label="item.name[language]" :model-value="item.enabled" :disabled="busy || failed"
            @update:model-value="enabled => refresh({ id: item.id, enabled })" />
        </article>
      </template>
    </div>
  </section>
</template>

<style scoped>
.software { display: flex; flex-direction: column; }
.ap-scroll-body { flex: 1; }
article { display: flex; align-items: center; gap: .75rem; padding: .9rem; margin-bottom: .5rem; border: 1px solid var(--border-color, var(--border)); border-radius: .65rem; }
article button { flex: 1; text-align: start; color: inherit; background: transparent; padding: 0; border: none; cursor: pointer; }
article button:hover strong { text-decoration: underline; }
small, dt, p { color: var(--muted-foreground); }
small { display: block; margin-top: .45rem; }
i { display: inline-block; width: .5rem; height: .5rem; border-radius: 50%; background: currentColor; margin-right: .25rem; }
.enabled { background: #39ba80; }
span { margin-left: .25rem; }
dl { display: grid; grid-template-columns: 1fr auto; gap: .75rem; margin: 1rem 0; }
dd { margin: 0; text-align: end; }
</style>
