<script lang="ts">
import type { FolderGroup, ProjectDetail } from '../model/projects'

type RecordAction = { kind: 'editProject' | 'deleteProject'; project: ProjectDetail }
type FolderAction = { kind: 'createFolder' | 'renameFolder' | 'deleteFolder' | 'addAssets'; project: ProjectDetail; folder: FolderGroup }
export type ProjectAction = { kind: 'createProject' } | RecordAction | FolderAction
  | { kind: 'removeReference'; project: ProjectDetail; folder: FolderGroup; asset: { id: number; name: string } }
</script>

<script setup lang="ts">
import FieldHelp from '@/shared/components/FieldHelp.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import FormActions from '@/shared/components/FormActions.vue'
import { computed, inject, ref, shallowRef, useId } from 'vue'
import { ApiError } from '@/api/errors'
import { confirmKey } from '@/host/types'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button, Input, Textarea } from '@/shared/ui'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import FormItem from '@/shared/components/FormItem.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import type { Owner, Sync } from '../composables/useProjects'
import { subtreeImpact } from '../model/projects'
import { useProjectText } from '../model/messages'
import { projectService, type AddSource } from '../services/projectService'

const props = defineProps<{
  action: ProjectAction; owner: Owner; sync: Sync; current?: ProjectDetail; disabled: boolean
}>()
const emit = defineEmits<{ close: []; saved: [id?: number, message?: string] }>()
defineSlots<{
  assets?(props: { select: (assets: { id: number; name: string }[]) => void; cancel: () => void }): unknown
}>()
const { t, common } = useProjectText()
const confirm = inject(confirmKey, undefined)
const id = useId()
const action = props.action
const original = 'project' in action ? action.project : undefined
const folder = 'folder' in action ? action.folder : undefined
const profile = action.kind === 'createProject' || action.kind === 'editProject'
const named = profile || action.kind === 'createFolder' || action.kind === 'renameFolder'
const initialName = action.kind === 'editProject' ? action.project.name : action.kind === 'renameFolder' ? action.folder.label : ''
const initialNotes = profile ? original?.notes ?? '' : ''
const name = ref(initialName)
const notes = ref(initialNotes)
const dirty = computed(() => name.value !== initialName || notes.value !== initialNotes)
const source = shallowRef<AddSource>()
const sourceLabel = ref('')
const picking = computed(() => !source.value && (action.kind === 'addAssets'))
const target = computed(() => props.owner.availableStorageTarget('projects'))
const authorized = shallowRef(props.owner.storageTarget())
const guard = useDraftGuard<{ name: string; notes: string | null; source?: AddSource }>({
  target: authorized.value, id: original?.id ?? 0, version: original?.row_version ?? 0,
}, () => target.value && !props.disabled ? {
  target: target.value, id: props.current?.id ?? 0, version: props.current?.row_version ?? 0,
} : undefined)
const { receipt } = guard
const busy = computed(() => receipt.value.kind === 'pending')
const failure = computed(() => receipt.value.kind === 'rejected' || receipt.value.kind === 'unknown' ? receipt.value.error : undefined)
const conflict = computed(() => (props.current && original?.row_version !== props.current.row_version)
  || (failure.value instanceof ApiError && failure.value.code === 'REVISION_CONFLICT'))
const issue = computed(() => {
  if (receipt.value.kind === 'unknown') return 'unconfirmed'
  if (conflict.value) return 'changed'
  if (!target.value) return 'unavailable'
  if (target.value !== authorized.value) return 'draftRestart'
  if (failure.value instanceof ApiError && failure.value.fields?.name === 'already_exists') return 'duplicateName'
  if (failure.value) return 'rejected'
  return undefined
})
const locked = computed(() => busy.value || receipt.value.kind === 'unknown')
const canSave = computed(() => !props.disabled && !locked.value && !conflict.value && authorized.value === target.value
  && !picking.value && (!named || (dirty.value && !!name.value.trim())))
const impact = computed(() => {
  if (action.kind === 'deleteFolder') return t('deleteImpact', { name: action.folder.label, ...subtreeImpact(action.folder) })
  if (action.kind === 'deleteProject') return t('deleteImpact', {
    name: action.project.name, folders: action.project.folders.length - 1,
    positions: action.project.folders.reduce((total, item) => total + item.asset_count, 0),
  })
  if (action.kind === 'removeReference') return t('removePosition', { name: action.asset.name, folder: action.folder.label })
  return ''
})

function selectAssets(assets: { id: number; name: string }[]) {
  source.value = { asset_ids: assets.map(asset => asset.id) }
  sourceLabel.value = assets.map(asset => asset.name + ' #' + asset.id).join(', ')
}


async function close() {
  if (busy.value) return
  if (dirty.value && confirm && !await confirm(t(action.kind), t('discard'))) return
  if (!busy.value) emit('close')
}
function resume() {
  if (target.value && guard.resume()) authorized.value = target.value
}

async function submit() {
  if (!canSave.value) return
  let projectId = original?.id
  let message: string | undefined
  const result = await guard.submit({ name: name.value.trim(), notes: notes.value.trim() || null, source: source.value },
    async ({ target }, { name, notes, source }) => {
      const service = projectService(props.owner.client, target)
      if (action.kind === 'createProject') {
        projectId = (await service.create({ name, notes })).id
        return
      }
      const project = action.project
      switch (action.kind) {
        case 'editProject': return service.update(project, { name, notes })
        case 'deleteProject':
          await service.deleteProject(project)
          projectId = undefined
          return
        case 'createFolder': return service.createFolder(project, action.folder.filters.project_folder_id, name)
        case 'renameFolder': return service.renameFolder(project, action.folder.filters.project_folder_id, name)
        case 'deleteFolder': {
          await service.deleteFolder(project, action.folder.filters.project_folder_id)
          return
        }
        case 'removeReference': {
          await service.remove(project, action.folder.filters.project_folder_id, action.asset.id)
          return
        }
        case 'addAssets': {
          const result = await service.add(project, action.folder.filters.project_folder_id, source!)
          if (result.skipped) message = t('addResult', result)
        }
      }
    })
  if (authorized.value.instanceId !== props.owner.state.value.snapshot?.storage.instance_id) return
  if (result || receipt.value.kind === 'unknown' || conflict.value) props.sync.invalidateScope('library')
  if (result && target.value === authorized.value) emit('saved', projectId, message)
}
</script>

<template>
  <section class="action">
    <ResourceDetailHeader :title="t(action.kind)" @back="close" />
    <p v-if="original">{{ original.name }}<template v-if="folder"> / {{ folder.label }}</template>
      <FieldHelp v-if="action.kind === 'addAssets'" :label="t('addAssets')" :text="common('helpProjectReference')" />
    </p>
    <p v-if="issue" role="alert">
      {{ issue === 'draftRestart' ? common(issue) : t(issue) }} <RequestReference :error="failure" />
      <Button v-if="issue === 'draftRestart'" variant="secondary" size="sm" :disabled="busy || disabled" @click="resume">{{ common('continueDraft') }}</Button>
    </p>
    <slot v-if="picking && action.kind === 'addAssets'" name="assets" :select="selectAssets" :cancel="close" />
    <form v-else @submit.prevent="submit">
      <FormLayout>
        <SettingGroup v-if="named" responsive>
          <FormItem size="text" :id="id + '-name'" v-slot="{ control }" :label="t(profile ? 'projectName' : 'folderName')"
            :tooltip="profile ? undefined : common('helpProjectFolder')" required>
            <Input v-model="name" v-bind="control" :disabled="locked" maxlength="128" required />
          </FormItem>
          <FormItem size="notes" v-if="profile" :id="id + '-notes'" v-slot="{ control }" :label="t('projectNotes')">
            <Textarea v-model="notes" v-bind="control" :disabled="locked" maxlength="2000" />
          </FormItem>
        </SettingGroup>
        <p v-if="impact">{{ impact }}</p>
        <p v-if="source">{{ sourceLabel }}</p>
        <FormActions :cancel-label="common('cancel')" :cancel-disabled="busy" @cancel="close">
          <Button type="submit" size="md" :disabled="!canSave">{{ named ? common('save') : t(action.kind) }}</Button>
        </FormActions>
      </FormLayout>
    </form>
  </section>
</template>

<style scoped>
.action { display: flex; flex-direction: column; flex: 1; min-height: 0; gap: .75rem; overflow-y: auto; padding: .75rem 1rem; overflow-wrap: anywhere; }
form { flex: none; }
</style>
