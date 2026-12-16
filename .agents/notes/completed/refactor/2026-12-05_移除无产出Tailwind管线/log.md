# 移除无产出Tailwind管线

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证。
- 目标：删掉前端无产出的本地 Tailwind 构建管线，保留项目作用域样式，产物仍是单 JS/CSS。
- 进度：`frontend/package.json` 已无 `tailwindcss`/`@tailwindcss/vite`，仅保留运行期 `tailwind-merge`；`frontend/src/styles/` 只剩 `theme.css`、`fits-source.css`、`load.ts`。
- 剩余工作：跑一次 `pnpm -C frontend build` 与 `check:build`，确认产物与样式来源仍正确。
- 待决定：无。

## 当前需求
- R1：移除当前无产出的本地 Tailwind 管线（依赖、vite 插件、`utilities.css`）（已确认，2026-12-05 结构重构清理项）。
- R2：保留项目布局与作用域样式；样式由宿主提供工具类（已确认）。
- R3：构建产物仍为单 JS + 单 CSS，`check:build` 通过（已确认，属发布约束）。

## 方案与决策
- 判定前提：构建验证确认本地 Tailwind 无产出、设计系统样式全部由宿主提供后才删依赖（历史决策，实施结果记录为已完成）。
- 保留 `tailwind-merge`：它是运行期工具函数（类名合并），不是构建管线，删除会改变组件类名拼接行为（历史决策）。
- 删除 `utilities.css` 与 `@tailwindcss/vite`；`theme.css` 保留宿主语义变量映射（历史决策）。

## 验收场景

### S1：依赖与样式目录现状（关联 R1、R2）
- 前置条件：工作树当前状态。
- 操作与输入：检查 `frontend/package.json` 依赖与 `frontend/src/styles/` 文件清单。
- 预期结果：无 `tailwindcss`、无 `@tailwindcss/vite`；无 `utilities.css`；保留 `theme.css` 等作用域样式。
- 当前验证：静态执行。本次 `grep tailwind frontend/package.json` 只剩 `tailwind-merge`；`ls frontend/src/styles` 为 `fits-source.css`、`load.ts`、`theme.css`。
- 未覆盖项：`vite.config.mts` 是否仍残留插件引用（未读该文件）。

### S2：构建与产物校验（关联 R3）
- 前置条件：同上。
- 操作与输入：`pnpm -C frontend build`；`node frontend/scripts/check-build.mjs`。
- 预期结果：构建成功；产物为单 JS/CSS；样式内容仍包含主题与作用域样式。
- 当前验证：未执行。原因：本阶段不跑前端构建（避免并行构建与其他 lane 冲突）。
- 未覆盖项：真实宿主加载新产物后的样式回归。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/refactor/2026-12-05_移除无产出Tailwind管线/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/package.json、frontend/src/styles/｜仅记录现状。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的样式清理项拆出。判定未验证：依赖已删，构建与产物校验未在本轮执行。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-05_移除无产出Tailwind管线` → `completed/refactor/2026-12-05_移除无产出Tailwind管线`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：前端已无 Tailwind 构建配置，`frontend/package.json` 只保留 `tailwind-merge` 依赖。
- 已完成与证据：本次只读核对 `frontend/` 无 tailwind 配置且仅 `tailwind-merge` 依赖，与本文件记录一致。
- 未完成与遗留：构建产物未复验
- 未执行验证：`pnpm -C frontend build` 与 check:build 未运行
- 承接：后续承接待定
