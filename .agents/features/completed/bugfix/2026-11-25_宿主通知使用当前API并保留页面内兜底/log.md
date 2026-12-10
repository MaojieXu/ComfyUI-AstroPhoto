# 宿主通知使用当前 API 并保留页面内兜底

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动、待验收（2026-12-07 第七阶段复核后从 completed 移回）。
- 目标：不为旧宿主保留 `toast.add` 分支，又不丢失失败可见性。
- 剩余工作：确认「宿主不提供当前 kind 方法时返回 false」是否仍需保留（现行实现没有该分支）；真实宿主上的 toast 呈现需在真实宿主验收。
- 待决定事项：无。

## 当前需求

- R1（已确认，D2，来源 2026-11-25-06-v1-legacy-remediation 的 D2 与 AUDIT F-chat1-015）：宿主 API 只保留目标宿主新接口，删除 `notify.ts` 的 `toast.add` 旧分支；宿主通知不可用时的页面内反馈保留。AUDIT 的整改条目另写「不可用时返回 false」，这个返回值不是用户决定原文。
- R2（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-001 AC-02）：文档不声明已删除的兼容行为。

## 方案与决策

- 目标宿主 1.59.6 的 ToastManager 提供 success／error／info／warning／loading，`add` 已标记废弃。现行 `frontend/src/host/notify.ts` 直接用 `app.extensionManager.toast[kind]`，旧 `toast.add` 分支已删除；AUDIT 要求的「取不到即返回 false」分支在当前实现中不存在。
- 页面内错误条与状态徽章保留，属当前 UX 设计而非版本回退；这条区分写在审计的「看似冲突但已判定」段。
- 旧断言「同时使用当前与旧 API」改写为「当前 API + 不可用兜底」。

## 验收场景

### S1：通知走当前 API，缺失时回退页面内反馈

- 前置条件：前端测试环境（Chromium）可运行。
- 操作与输入：运行 `frontend/tests/components/AssetsLibrary.test.ts`（含 host notification adapter 用例）。
- 预期结果：通知调用当前 kind 方法；宿主不提供该方法时返回 false 且页面内错误仍可见。
- 当前验证（2026-12-06 记录，原文保留）：本轮实际运行 `./node_modules/.bin/vitest run tests/components/AssetsLibrary.test.ts`，89 passed。
- 2026-12-07 复核：在 `frontend/` 下运行 `./node_modules/.bin/vitest run tests/components/AssetsLibrary.test.ts` 退出码 0，89 passed。其中 `host notification adapter uses the current toast API and forwards description options`（`frontend/tests/components/AssetsLibrary.test.ts:1821`）断言 `notifyHost` 调用 `toast.success(title, {...})` 并把返回值交给 `toast.dismiss`。预期结果中的「宿主不提供该方法时返回 false 且页面内错误仍可见」没有实现也没有用例：`notifyHost` 直接调用 `toast[kind]`，宿主缺该方法时会在调用处抛错。
- 未覆盖项：false 兜底返回值未实现、无断言，需确认是否仍需保留；真实宿主界面表现未验收（历史 RUN-chat2-003／005 覆盖 Classic 与 Nodes 2.0，属历史证据，不能代替本轮）。

## 影响文件

- 2026-11-25｜修改｜`frontend/src/host/notify.ts`、`frontend/tests/components/AssetsLibrary.test.ts`、`docs/architecture/overview.md`｜删除旧 toast 分支与声明。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-25_宿主通知使用当前API并保留页面内兜底/log.md`｜承接 F-chat1-015 与 TC-chat1-004。
- 2026-12-07｜移动｜`.agents/features/archive/completed/refactor/2026-11-25_宿主通知使用当前API并保留页面内兜底/` → `.agents/features/paused/bugfix/2026-11-25_宿主通知使用当前API并保留页面内兜底/`｜状态由 completed 改为活动、待验收，目录随之移出归档。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-25：审计把旧 toast 分支定为 P0，删除后保留页面内反馈。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮 Chromium 组件用例通过。
- 2026-12-07：第七阶段复核把本场景移回活动。原因：89 passed 只断言了当前 kind 方法的使用与选项转发，预期结果里的 false 兜底既不在实现中，也无断言；同时真实宿主 toast 呈现未验收。原日志把 AUDIT 整改句（返回 false）写成已实现，本轮在需求与方案两节校正为「非用户决定原文、现行实现不存在」。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-25_宿主通知使用当前API并保留页面内兜底` → `completed/bugfix/2026-11-25_宿主通知使用当前API并保留页面内兜底`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：通知统一出口后仍要求宿主当前 API 与失败可见性，方向未变。
- 已完成与证据：本文件「当前状态」「验收场景」「关键变化」记录的实现核对与既有用例结论。
- 未完成与遗留：真实宿主 toast 呈现、「不提供当前 kind 方法时返回 false」是否保留均未确认
- 未执行验证：真实宿主验收未执行
- 承接：后续承接待定
