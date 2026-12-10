# 书签写入回读与跨标签页不覆盖

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动、待验收（2026-12-07 第七阶段复核后从 completed 移回）。
- 目标：节点树书签在多标签页与读写失败时保持服务器权威值。
- 剩余工作：在真实宿主（Frontend 1.59.6）上验收 `extensionManager.setting.set` 写入、`app.api.getSetting` 回读与写入被拒时的界面状态；宿主以 HTTP 403 拒绝写入的检测另见活动场景 2026-11-25_宿主设置写入被拒时报告且不覆盖。
- 待决定事项：无。

## 当前需求

- R1（已确认，D2，来源 2026-11-25-06-v1-legacy-remediation 的 F-chat1-016）：读写改用宿主公开 setting 接口，删除 `settingsValues` 手写持久化与轮询、删除整表补偿写入。
- R2（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-001 AC-03）：宿主能力使用方式与现行文档一致。

## 方案与决策

- 写入用 `extensionManager.setting.set`，回读用公开 `app.api.getSetting`；回读不一致时以服务器值恢复界面并报告失败。
- 删除「用操作前快照再写一次」的补偿逻辑：它会把其他标签页已保存的条目覆盖掉。
- 读刷新改为网络恢复、焦点与激活触发的只读同步，加宿主设置的本地变更事件，不再 500ms 轮询。

## 验收场景

### S1：写入后回读，跨标签页互不覆盖

- 前置条件：前端测试环境（Chromium）与分离的内存／服务器设置替身。
- 操作与输入：运行 `frontend/tests/components/NodeCatalog.test.ts`。
- 预期结果：写入只发生一次；另一标签页保存的条目保留；回读恢复后侧栏与服务器一致；同步拒绝时目录不显示为已收藏。
- 当前验证（2026-12-06 记录，原文保留）：本轮实际运行 `./node_modules/.bin/vitest run tests/components/NodeCatalog.test.ts`，18 passed。
- 2026-12-07 复核：在 `frontend/` 下运行 `./node_modules/.bin/vitest run tests/components/NodeCatalog.test.ts` 退出码 0，18 passed（vitest 5.1.1，Chromium）。覆盖行为：存储偏好与树重排、写入宿主设置且被拒时保留存储值（`:186`）、合并另一标签页已保存条目（`:213`）、未经验证的写入不覆盖另一标签页并由回读恢复（`:222`）、同步拒绝时目录不显示为已收藏（`:255`）。实现 `frontend/src/host/nodeBookmarks.ts` 仍用 `setting.get` 读取、`setting.set` 写入、`app.api.getSetting` 回读，未恢复 500ms 轮询。
- 未覆盖项：以上用例均使用 `frontend/tests/host.ts` 提供的设置替身；真实宿主读写与写入被拒未验收（未启动 8188，未运行 `pnpm -C frontend test:host`，D5 要求的真实宿主验证未执行）。

## 影响文件

- 2026-11-25｜修改｜`frontend/src/host/nodeBookmarks.ts`、`frontend/src/features/nodes/NodesPage.tsx`、`frontend/tests/host.ts`、`frontend/tests/components/NodeCatalog.test.ts`、`frontend/tests/host/host-runtime.mjs`、`docs/architecture/overview.md`｜书签读写与同步。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-25_书签写入回读与跨标签页不覆盖/log.md`｜承接 F-chat1-016 与 chat4-F03、chat6-F03。
- 2026-12-07｜移动｜`.agents/features/archive/completed/refactor/2026-11-25_书签写入回读与跨标签页不覆盖/` → `.agents/features/paused/bugfix/2026-11-25_书签写入回读与跨标签页不覆盖/`｜状态由 completed 改为活动、待验收，目录随之移出归档。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-25：手写持久化与轮询改为宿主公开接口；随后评审两轮发现跨标签页覆盖与回读失败补偿写入，均改为服务器权威值。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮 Chromium 用例通过。
- 2026-12-07：第七阶段复核把本场景移回活动。原因：18 passed 只能证明替身层面的读写与跨标签页合并行为，真实宿主的设置写入、回读与被拒表现未验收，而 D2 改动直接改接宿主公开 setting 接口，适用宿主确认；原日志自述的真实宿主写入被拒也只指向另一活动场景，不构成本场景证据。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-25_书签写入回读与跨标签页不覆盖` → `completed/bugfix/2026-11-25_书签写入回读与跨标签页不覆盖`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点树书签仍以宿主服务器值为权威，需求方向未变。
- 已完成与证据：本文件记录写入与 app.api.getSetting 只读回读的核对，2026-12-07 第七阶段复核把它从 completed 移回。
- 未完成与遗留：写入被拒时的界面状态、跨标签页覆盖与服务器值一致性仍待真实宿主核对
- 未执行验证：真实宿主（Frontend 1.59.6）界面验收未执行；本次归档未运行前端测试
- 承接：后续承接待定
