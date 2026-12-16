# 暂缓拆分项继续落地

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未实现。
- 目标：把上一轮明确暂缓的大文件职责拆分继续做完：`ImportAssets.vue`、`SirilNodes.tsx`、`StoragePage.vue` 的位置/编辑/目录浏览、项目树与编辑器。
- 进度：未动手。现状：`frontend/src/features/assets/ImportAssets.vue` 533 行、`extension/siril/frontend/SirilNodes.tsx` 1255 行、`frontend/src/features/storage/StoragePage.vue` 438 行；项目侧只抽出 `projects/ProjectAssetPicker.vue`。
- 剩余工作：逐文件制定拆分边界 → 拆分 → 全量前端回归与真实宿主预览。
- 待决定：拆分优先级与是否按节点家族拆 `SirilNodes`（需求上已确认要拆，顺序未定）。

## 当前需求
- R1：`ImportAssets` 拆成表单与选择状态两部分；`SirilNodes` 拆成展示/预览/控件/注册四块；`StoragePage` 拆出位置列表、编辑、移除、目录浏览（已确认，2026-12-05 拆分目标被明确记为「暂缓」而非取消）。
- R2：拆分后行为不变，`SirilNodes` 的钩子顺序（`onExecuted`/`onConfigure`/`onRemove`/`onConnectionsChange`）逐块保留（已确认，历史风险记录）。
- R3：项目树/编辑器拆分留作独立变更，不与行为修改同轮进行（已确认的重构约束）。
- R4：拆分需要共享节点状态模块时属高风险改动，需单独变更而不是塞进本轮（已确认，未完成项记录）。

## 方案与决策
- 暂缓理由：同时移动大量文件并重写行为违反重构约束；`SirilNodes` 的钩子顺序耦合度高（历史决策，2026-12-05）。
- 拆分顺序建议（历史记录，未确认）：先 `StoragePage` 的展示区块（低耦合），再 `ImportAssets` 表单/状态分离，最后 `SirilNodes` 按节点家族拆。
- 与已完成拆分的关系：`CatalogProjects` → `ProjectAssetPicker`、`StoragePage` → `DataRootSection` 已完成，见 `2026-12-05_项目与存储页组件拆分`；本 Feature 只承载未完成部分。

## 验收场景

### S1：拆分后行为不变（关联 R1、R2）
- 前置条件：拆分实施完成。
- 操作与输入：分别操作素材导入表单、Siril 节点参数与预览、存储位置编辑与排序；运行前端全量用例。
- 预期结果：交互与回执不变；`SirilNodes` 钩子按原顺序触发；用例全绿；单文件职责收敛。
- 当前验证：未执行且当前不可满足。静态核对行数（533/1255/438）确认拆分未发生；用例未运行。
- 未覆盖项：拆分方案本身、真实宿主中的节点注册与预览。

### S2：不回退已完成拆分（关联 R3）
- 前置条件：同上。
- 操作与输入：核对项目侧与存储页已抽出的组件仍在使用。
- 预期结果：`ProjectAssetPicker.vue`、`DataRootSection.vue` 仍被引用，未被重新内联。
- 当前验证：静态执行。本次确认 `StoragePage.vue` 导入并在模板中使用 `DataRootSection`；项目侧 `projects/ProjectAssetPicker.vue` 存在。
- 未覆盖项：无。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/refactor/2026-12-05_暂缓拆分项继续落地/log.md｜拆出的单一场景记录。
- 2026-12-06｜未改动｜frontend/src/features/assets/ImportAssets.vue、extension/siril/frontend/SirilNodes.tsx、frontend/src/features/storage/StoragePage.vue｜登记待拆分现状。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的「暂缓」段与未完成项拆出。判定未实现：需求明确记为暂缓而非取消，代码现状未拆分。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-05_暂缓拆分项继续落地` → `completed/refactor/2026-12-05_暂缓拆分项继续落地`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`ImportAssets.vue`、`SirilNodes.tsx`、`StoragePage.vue` 仍存在，拆分目标未变但未实施。
- 已完成与证据：本文件记录待拆分目标；本次只读核对三个文件仍存在。
- 未完成与遗留：拆分边界、拆分与回归均未开始
- 未执行验证：全量前端回归与真实宿主预览未执行
- 承接：后续承接待定
