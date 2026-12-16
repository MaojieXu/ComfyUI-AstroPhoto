# 删除单选适配未用搜索分支

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未实现。
- 目标：删掉 vendor 单选适配中没有任何调用方的 `searchable` 分支与配套文件，缩小适配面。
- 进度：未动手。`frontend/src/vendor/comfyui/single-select/SearchableSingleSelect.vue`、`frontend/src/vendor/comfyui/select/useSelectSearch.ts` 仍在；`SingleSelect.vue` 仍按 `searchable` 条件渲染搜索版分支并导入该组件；`single-select/types.ts` 仍声明 `searchable` 联合类型。
- 剩余工作：核对全量调用面 → 删除分支与文件 → 跑 `pnpm -C frontend typecheck`、`lint`、组件用例。
- 待决定：无。删除前提「无调用方传 `searchable`」已成立，不需要产品裁决。

## 当前需求
- R1：vendor 适配只保留设计系统缺失的必要能力（per-option `disabled`、`contentClass`、触发器文本修复）；未使用的 `searchable` 分支删除（已确认，2026-12-05 重构约束「不保留历史兼容层、旧适配器或双轨实现」）。
- R2：删除后单选行为不变——设备/素材表单的单选、空值、不可用项显示不受影响（已确认）。
- R3：删除必须附调用面证据，不得只凭印象（已确认，历史记录要求「提出有证据的替代方案」）。

## 方案与决策
- 判定依据：`features/`、`shared/`、`host/` 中没有调用方传 `searchable`；`ComfySingleSelect.tsx` 的 props 只有 `id/label/value/options/disabled/invalid/compact/onChange`（静态阅读，本次复核）。
- 删除范围：`single-select/SearchableSingleSelect.vue`、`select/useSelectSearch.ts`、`SingleSelect.vue` 的 `searchable` 模板分支与 import、`types.ts` 的联合类型分支。
- 保留范围：`select/types.ts`、`select.variants.ts`、`tailwind-utils.ts`、`composables/usePopoverSizing.ts` 等仍被非搜索路径使用的模块需逐个确认后再动。

## 验收场景

### S1：删除后类型与用例仍通过（关联 R1、R2）
- 前置条件：已删除上述文件与分支。
- 操作与输入：`pnpm -C frontend typecheck`、`pnpm -C frontend lint`、`pnpm -C frontend exec vitest run`。
- 预期结果：无类型错误、无 lint 警告、组件用例全绿；单选相关用例（`ComfySingleSelect` 消费者）不新增失败。
- 当前验证：未执行。原因：本轮为只读调查，且删除动作属该 Feature 自身工作；当前状态是「仍存在」，用例未跑。
- 未覆盖项：真实宿主中单选展开/选择的视觉，仍需用户预览。

### S2：调用面无 `searchable` 传参（关联 R3）
- 前置条件：工作树当前状态。
- 操作与输入：在 `frontend/src/features`、`shared`、`host` 搜索 `searchable`。
- 预期结果：0 命中；`vendor` 内部只剩组件自身的条件分支。
- 当前验证：已静态执行。本次 `grep -rn "searchable" frontend/src/{features,shared,host}` 返回 0 命中；`vendor/comfyui/single-select/SingleSelect.vue` 仍有 `v-if="searchable ..."` 与 `searchable = false` 默认值。
- 未覆盖项：`extension/` 与 MCP 侧不涉及该组件，已按目录结构排除。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/refactor/2026-12-05_删除单选适配未用搜索分支/log.md｜拆出的单一场景记录。
- 2026-12-06｜待删除（未执行）｜frontend/src/vendor/comfyui/single-select/SearchableSingleSelect.vue、frontend/src/vendor/comfyui/select/useSelectSearch.ts｜删除动作属本 Feature 后续实施。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的「暂缓/未删除」项拆出。判定未实现：DEV 记录的删除计划未落地，代码现状与计划相反。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-05_删除单选适配未用搜索分支` → `completed/refactor/2026-12-05_删除单选适配未用搜索分支`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：vendor 单选适配仍在 `frontend/src/vendor/comfyui/single-select/`。
- 已完成与证据：本文件记录「未实现」状态。
- 未完成与遗留：未删除无调用方的 `searchable` 分支与配套文件
- 未执行验证：typecheck、lint 与组件用例未运行
- 承接：后续承接待定
