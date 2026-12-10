# 导入页不选项目

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动，**未实现**（2026-12-06 建档）；现行导入表单仍提供「导入项目」选择并随导入请求提交。
- 目标：素材导入页只做素材登记与绑定，不选择项目；项目组织在导入完成后的项目页进行。
- 当前进度：需求来自 2026-11-24 源 PRD 与交互稿，现行代码相反。
- 剩余工作：由用户确认是否保留现行「导入时可选项目」；确认去掉则删除表单字段与请求字段，并改对应组件用例。
- 待决定事项：导入时是否允许顺带建立项目引用（`payload.project`），当前无新决定覆盖原需求。

## 当前需求

- R1（已确认，历史 PRD FR-06 统一素材导入体验）：「导入页不选择项目，之后在项目中组织素材。」
- R2（已确认，历史交互稿 类型驱动导入）：「导入页不选项目」，选型后直接配置素材属性。
- R3（现行，未对齐）：`frontend/src/features/assets/ImportAssets.vue:33-35` 读取项目列表并维护 `projectId`，`:429-433` 渲染「导入项目」下拉，`:318` 在预检负载中写入 `payload.project`。

## 方案与决策

- 历史方案：导入只处理文件与素材属性，项目引用在项目页的「添加已有素材」中完成（`frontend/src/features/assets/AssetPicker.vue`、`ProjectSubframes.vue`）。
- 现行实现保留导入即引用：预检与提交可带 `project` 字段，直传路径写入项目节点（`astrophoto/assets/direct_imports/service.py` 的项目结果字段）。
- 判定：需求有原文依据、当前无撤销决定，实现与需求相反，因此不判完成也不判放弃，进活动目录等用户确认。

## 验收场景

### S1：导入页不出现项目选择（关联 R1、R2）

- 前置条件：素材库已有至少一个项目；打开素材导入。
- 操作与输入：进入导入面板，选择任一素材类型并填写名称。
- 预期结果：表单中没有项目选择控件，预检与提交请求不含 `project` 字段；导入后素材出现在素材库，项目引用需在项目页添加。
- 当前验证：未通过。静态阅读 `ImportAssets.vue:33-35,318,429-433` 显示项目下拉与 `payload.project` 仍存在；本轮未运行前端用例，也未在真实宿主操作。
- 未覆盖项：去掉字段后 MCP 导入是否同样不带项目；历史截图 `evidence/` 中的批量导入页显示旧版页面已含 Project 字段，说明该偏离由来已久。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-24_导入页不选项目/log.md`｜单一场景活动记录。
- 2026-12-06｜移动｜`evidence/reference-import-browses-server-files-and-directories-as-absolute-paths.png`｜原 `assets/test-runs/RUN-001/`，批量导入页含 Project 与 Classification 字段。
- 2026-12-06｜移动｜`evidence/top-level-tabs-return-to-Projects-and-the-settings-list-while-the-import-shortcut-opens-Storage.png`｜同上，与上一张字节相同（同一画面两个用例名）。
- 2026-12-06｜移动｜`evidence/UX-03-04-08--selected-files-and-relative-folder-entries-stage-as-File-bodies--and-abandoned-staging-is-released.png`｜暂存两文件（含相对文件夹条目）与 Project 未指定的导入页。
- 2026-12-06｜移动｜`evidence/reference-import-adds-the-path-returned-by-the-native-picker.png`｜同一批量导入页的错误态。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-23：DEV-026 移除导入页的存储设置入口，未移除项目选择。
- 2026-12-06：本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S9 拆出（来源目录 `2026-11-24-03-asset-equipment-storage-integration`），并按现行代码核对为「未实现」。
