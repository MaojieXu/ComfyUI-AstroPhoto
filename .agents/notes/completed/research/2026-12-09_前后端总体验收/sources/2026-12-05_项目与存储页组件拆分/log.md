# 项目与存储页组件拆分

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证。
- 目标：把项目页与存储页中已识别的高内聚区块拆成独立组件，拆分前后行为与 emit/ref 契约不变。
- 进度：`CatalogProjects.vue`（599 行）已拆出 `features/assets/projects/ProjectAssetPicker.vue`（含 `api.ts`）；`StoragePage.vue`（438 行）已拆出 `features/storage/DataRootSection.vue`。位置列表、编辑浮层、移除与目录浏览仍在 `StoragePage.vue` 内。
- 剩余工作：用组件用例确认拆分后行为不变；未拆部分由 `2026-12-05_暂缓拆分项继续落地` 承接，不在本 Feature 扩范围。
- 待决定：无。

## 当前需求
- R1：项目页按职责拆出树、编辑器、素材选择器；选择器接收父组件的刷新令牌并自行刷新列表（已确认，2026-12-05 拆分目标）。
- R2：存储页拆出位置列表、编辑、移除、目录浏览与数据目录区块；各区块通过 props/emit 与页面通信（已确认，其中数据目录区块本轮完成）。
- R3：拆分后行为、emit/ref 契约、类名与可访问属性不变（已确认）。
- R4：不在同一轮同时移动文件并重写行为（已确认的重构约束）。

## 方案与决策
- 已执行拆分：`projects/ProjectAssetPicker.vue` + `projects/api.ts`；`StoragePage.vue` 引入 `DataRootSection.vue` 并由页面传入 `onStarted` 回调触发生命周期刷新（历史决策，2026-12-05 实施结果）。
- 未执行拆分：`StoragePage.vue` 的位置列表/编辑/移除/目录浏览内聚保留，理由是本轮避免高风险重写（历史决策，已转入暂缓项记录）。
- 与 `CatalogProjects` 的边界：项目树行仍是自研行实现，行级交互不因拆分改变（见 `2026-11-27_项目树行保留自研行交互`）。

## 验收场景

### S1：素材选择器拆分后行为不变（关联 R1、R3）
- 前置条件：项目含多页子帧与可添加素材。
- 操作与输入：打开添加素材选择器，跨筛选选择、搜索、取消；在项目树中变更素材后返回选择器。
- 预期结果：选择与上限规则不变；列表按刷新令牌更新；emit 与 ref 契约与拆分前一致。
- 当前验证：未执行。`ProjectAssetSelection.test.ts`、`ProjectEditing.test.ts` 存在，本轮未运行；真实宿主未预览。
- 未覆盖项：真实宿主大列表性能。

### S2：存储页拆分后行为不变（关联 R2、R3）
- 前置条件：存储页含工作区与数据目录区块。
- 操作与输入：展开/收起数据目录区块；执行一次搬迁检查；编辑位置与排序。
- 预期结果：数据目录区块独立渲染并回传开始事件；位置编辑与排序行为与拆分前一致；无重复状态。
- 当前验证：未执行。`StorageSettings.test.ts`、`DataRootRelocation.test.ts` 存在，本轮未运行。
- 未覆盖项：真实宿主中的窄宽度布局。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/refactor/2026-12-05_项目与存储页组件拆分/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/assets/CatalogProjects.vue、frontend/src/features/assets/projects/ProjectAssetPicker.vue、frontend/src/features/storage/StoragePage.vue、frontend/src/features/storage/DataRootSection.vue｜仅记录已完成的拆分点。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的第 6 实施阶段（已完成部分）拆出。判定未验证：两个组件已抽出，行为回归用例未在本轮运行。
