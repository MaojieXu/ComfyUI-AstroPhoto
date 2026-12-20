import { useI18n } from 'vue-i18n'

const messages = {
  en: {
    filterProjects: 'Filter projects', contents: 'Assets', empty: 'Empty projects', populated: 'Projects with assets',
    thisYear: 'This year', direct: 'Direct assets', children: 'Subfolders', importNew: 'Import new assets',
    more: 'More actions · {name}', overview: 'Basic information', filtered: 'No projects match these filters.',
    createProject: 'New project', editProject: 'Edit project', deleteProject: 'Delete project',
    projectName: 'Project name', projectNotes: 'Notes', projectInfo: 'Project details · {name}',
    createFolder: 'New folder', renameFolder: 'Rename folder', deleteFolder: 'Delete folder',
    folderName: 'Folder name', addHere: 'Add to {name}',
    addAssets: 'Add existing assets', removeReference: 'Remove reference',
    removePosition: 'Remove {name} from {folder}? Other references and the original files will be kept.',
    deleteImpact: 'Delete {name}? This removes {folders} folders and {positions} references. All assets and files will be kept.',
    addResult: 'Added {added} references, skipped {skipped} already present.',
    noProjects: 'No projects yet', noMatches: 'No matching projects',
    unavailable: 'Projects are unavailable for this library.', readFailed: 'Could not load project data.',
    duplicateName: 'This name is already in use.', rejected: 'Could not save the change.',
    changed: 'The project changed. Review the latest data before trying again.',
    unconfirmed: 'The change could not be confirmed. Check the project before trying again.',
    discard: 'Discard unsaved changes?', count: '{count} distinct assets', createdLabel: 'Created', updatedLabel: 'Updated',
  },
  zh: {
    filterProjects: '筛选项目', contents: '素材情况', empty: '空项目', populated: '包含素材的项目',
    thisYear: '今年', direct: '直接包含的素材', children: '子文件夹', importNew: '导入新素材',
    more: '更多操作 · {name}', overview: '基本信息', filtered: '没有符合条件的项目。',
    createProject: '新建项目', editProject: '编辑项目', deleteProject: '删除项目',
    projectName: '项目名称', projectNotes: '备注', projectInfo: '项目资料 · {name}',
    createFolder: '新建文件夹', renameFolder: '重命名文件夹', deleteFolder: '删除文件夹',
    folderName: '文件夹名称', addHere: '添加到「{name}」',
    addAssets: '从素材库添加', removeReference: '从此位置移除',
    removePosition: '从「{folder}」移除「{name}」的引用？保留其他位置的引用和原文件。',
    deleteImpact: '删除「{name}」？将移除 {folders} 个文件夹和 {positions} 处引用，保留所有素材和文件。',
    addResult: '新增 {added} 处引用，跳过已有的 {skipped} 处。',
    noProjects: '还没有项目', noMatches: '未找到匹配的项目',
    unavailable: '当前素材库暂时无法使用项目。', readFailed: '读取项目信息失败。',
    duplicateName: '名称已存在。', rejected: '未能保存修改。',
    changed: '项目已变化，请核对最新内容后重新操作。',
    unconfirmed: '无法确认操作结果，请先核对项目再决定是否重试。',
    discard: '放弃未保存的修改？', count: '去重后共 {count} 份素材', createdLabel: '创建时间', updatedLabel: '更新时间',
  },
}

export function useProjectText() {
  const { t: common, locale } = useI18n({ useScope: 'global' })
  const { t } = useI18n({ useScope: 'local', messages })
  return { common, t, locale }
}
