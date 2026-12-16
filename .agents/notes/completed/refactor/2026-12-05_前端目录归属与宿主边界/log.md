# 前端目录归属与宿主边界

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证。
- 目标：`frontend/src` 按职责分层：`host/` 只封装宿主能力、不放业务页面；业务在各自 feature；跨 feature 的展示/交互组件在 `shared/`；不引入 Pinia 等全局状态库。
- 进度：目录结构已按目标成立；`features/library` 已不存在，页面归 `features/equipment`，跨 feature 组件归 `shared/`。
- 剩余工作：用边界用例与一次构建确认没有跨层反向依赖残留。
- 待决定：无。

## 当前需求
- R1：`host/` 只封装宿主能力（comfy/app、locale、sidebar、canvas、拖放、对话框、通知等），不放业务页面（已确认，2026-12-05 结构重构目标）。
- R2：业务页面归各自 `features/*`；跨 feature 复用的展示组件进 `shared/`；`features/library` 不再存在（已确认）。
- R3：状态不引入 Pinia；必须跨侧栏卸载存活的 `taskState`、画布连接状态保留模块级单例，其余留在组件/组合式函数（已确认）。
- R4：目录迁移后 import、typecheck、lint、构建全部通过（已确认，属回归要求）。

## 方案与决策
- 迁移路径：`features/library/pages/*` → `features/equipment/pages/*`；`DetailAccordion`/`RecordRows`/`ResourceContent` → `shared/`；`equipmentFields`/`deviceSpecifications` → `features/equipment/components/`；`useMutation` → `shared/`，`confirmAction` → `host/dialog.ts`（历史决策，2026-12-05）。
- 业务挂载归 feature：`host/fitsSource.tsx` → `features/nodes/sources/fitsSource.tsx`；`declaredPreview` → `features/nodes/preview/declaredPreview.tsx`；`drawing` 已随绘图能力下线删除（历史决策）。
- 单例白名单只有两个：任务状态与画布连接状态；其余不提升到模块级（历史决策）。

## 验收场景

### S1：目录分层事实核对（关联 R1、R2、R3）
- 前置条件：工作树当前状态。
- 操作与输入：列出 `frontend/src` 一级与二级目录；检查 `host/` 内是否有业务页面；检查依赖文件是否声明 pinia/vuex。
- 预期结果：`host/` 只有适配模块；`features/{assets,diagnostics,equipment,nodes,sidebar,storage,tasks}` 承载业务；`shared/` 承载跨 feature 组件；无 pinia/vuex。
- 当前验证：静态执行。本次 `ls frontend/src/{features,host,shared,api}` 与 `frontend/package.json` 核对：无 `pinia`/`vuex`；`features/library` 不存在；`host/` 无页面组件。
- 未覆盖项：`host/` 内是否仍有业务分支的实际审阅（未逐文件读）。

### S2：迁移后回归（关联 R4）
- 前置条件：同上。
- 操作与输入：`pnpm -C frontend typecheck`、`lint`、`exec vitest run`、`build`。
- 预期结果：全部通过；产物仍为单 JS/CSS。
- 当前验证：未执行。本轮锁定只读调查，未运行任何前端命令；组件用例 `BundleBoundary.test.ts` 存在但未运行。
- 未覆盖项：构建产物校验与真实宿主加载。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/refactor/2026-12-05_前端目录归属与宿主边界/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/{api,bundles,features,host,i18n,shared,styles,vendor}｜仅记录现状。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的目录/边界目标与 `DEV.md` 职责决定拆出。判定未验证：结构与依赖事实已静态核对，回归命令未运行。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-05_前端目录归属与宿主边界` → `completed/refactor/2026-12-05_前端目录归属与宿主边界`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`frontend/src` 分层边界仍与 `docs/modules/frontend.md` 一致。
- 已完成与证据：本文件记录未验证状态。
- 未完成与遗留：跨层反向依赖残留未核对
- 未执行验证：边界用例与构建未执行
- 承接：后续承接待定
