<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import {
  Button,
  Menu,
  MultiSelect,
  Pagination,
  SearchInput,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TagsInput,
  TagsInputInput,
  TagsInputItem,
  TagsInputItemDelete,
  TagsInputItemText,
  Tree,
  TreeItem,
} from '@/shared/ui'

const { t } = useI18n()
const filters = ['R', 'G', 'B', 'Hα', 'OIII', 'SII'].map(value => ({ value, name: value }))
const selected = ref<typeof filters>([])
const query = ref('')
const tags = ref(['NGC 7000', 'RGB'])
const expanded = ref(['NGC 7000'])
const targets = ['NGC 7000', 'M 42', 'M 31']
const folders = targets.map(name => ({
  name,
  children: ['Light', 'Dark', 'Flat'].map(kind => ({ name: name + ' / ' + kind })),
}))
const folder = ref<{ name: string }>()
const descending = ref(false)
const sortItems = computed(() => [
  { label: t('asc'), command: () => { descending.value = false } },
  { label: t('desc'), command: () => { descending.value = true } },
])
const page = ref(1)
const pageSize = 3
const frames = computed(() => {
  const target = (folder.value?.name ?? targets[0]).replace(' / ', '_')
  const files = filters.map(({ value }, index) => ({
    file: target.replace(' ', '') + '_' + value + '.fit',
    filter: value,
    exposure: index < 3 ? 120 : 300,
  })).filter(row => (!selected.value.length || selected.value.some(item => item.value === row.filter))
    && row.file.toLowerCase().includes(query.value.trim().toLowerCase()))
  files.sort((a, b) => a.file.localeCompare(b.file))
  return descending.value ? files.reverse() : files
})
watch(frames, () => { page.value = 1 })
const visible = computed(() => frames.value.slice((page.value - 1) * pageSize, page.value * pageSize))
</script>

<template>
  <div>
    <SettingGroup :title="t('projects')">
      <Tree
        v-model:expanded="expanded"
        v-model:selected="folder"
        v-slot="{ flattenItems }"
        :items="folders"
        :get-key="item => item.name"
        :aria-label="t('projects')"
      >
        <TreeItem v-for="item in flattenItems" :key="item._id" v-bind="item.bind">
          {{ item.value.name.split(' / ').at(-1) }}
        </TreeItem>
      </Tree>
    </SettingGroup>
    <SettingGroup :title="t('frames')">
      <SearchInput
        v-model="query"
        :accessible-label="t('search')"
        :placeholder="t('search')"
        :clear-label="t('clear')"
      />
      <MultiSelect
        v-model="selected"
        :options="filters"
        :accessible-label="t('filters')"
        :label="t('filters')"
        :empty-text="t('empty')"
        show-clear-button
        :clear-all-label="t('clear')"
        show-search-box
        :search-label="t('search')"
      />
      <div class="ap-line">
        <span>{{ t('count', { count: frames.length }) }}</span>
        <Menu :items="sortItems">
          <template #trigger>
            <Button size="sm" icon="icon-[lucide--chevron-down]">{{ t('sort') }}</Button>
          </template>
        </Menu>
      </div>
      <Table v-if="frames.length">
        <TableHeader>
          <TableRow>
            <TableHead>{{ t('file') }}</TableHead>
            <TableHead>{{ t('exposure') }}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="frame in visible" :key="frame.file">
            <TableCell>{{ frame.file }}</TableCell>
            <TableCell>{{ frame.exposure }} s</TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <p v-else>{{ t('empty') }}</p>
      <div v-if="frames.length > pageSize" class="pages">
        <Pagination
          v-model:page="page"
          :items-per-page="pageSize"
          :total="frames.length"
          :items-per-page-options="[]"
          :items-per-page-label="t('pageSize')"
          :previous-label="t('prev')"
          :next-label="t('next')"
          :format-page-label="n => t('page', { n })"
        />
      </div>
    </SettingGroup>
    <SettingGroup :title="t('tags')">
      <TagsInput v-model="tags" always-editing>
        <TagsInputItem v-for="tag in tags" :key="tag" :value="tag">
          <TagsInputItemText />
          <TagsInputItemDelete :aria-label="t('removeTag', { tag })" />
        </TagsInputItem>
        <TagsInputInput :placeholder="t('addTag')" :aria-label="t('tags')" />
      </TagsInput>
    </SettingGroup>
  </div>
</template>

<style scoped>
.pages {
  overflow-x: auto;
  min-width: 0;
}
</style>
