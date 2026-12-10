# 等待用户处理低频检查：交付报告 01

- 日期：2026-12-07
- 执行依据：[guide_prompt.md](guide_prompt.md)；已读 [log.md](log.md)、项目 AGENTS.md、`feature-lifespan` skill、`docs/architecture.md`、`docs/modules/storage.md`、`docs/modules/frontend.md` 及[存储界面状态与通知的用户预览验收](../../research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md)。

## 范围与结论

按指南核对 `waiting_user` 低频检查、可见性/显式刷新立即检查、外部恢复后状态同步与失败通知去重，补齐组件测试。

结论：当前实现满足已确认的 R1–R3，未发现需要修复的实现缺陷；本轮只新增测试，未改业务源码、词条、文档与构建产物。真实宿主与用户预览未执行。

## 实现核对（静态）

- `frontend/src/features/storage/useStorageLifecycle.ts`：`WAITING_USER_MS = 10000`，`intervalFor` 将 `waiting_user` 映射到该常量，与 `ready` 的 10 秒节奏同值但独立。
- `document.visibilitychange` 隐藏时 `pause()` 清定时器并中止进行中的请求；重新可见时立即 `poll()`；`pagehide`/`pageshow` 走同一 `pause`/`resume` 入口。显式操作路径为 `refresh: poll`，侧栏刷新按钮调用 `refresh(true)`，在 `waiting_retry`/`waiting_user` 时同时重试开库。
- 失败通知以 `notifiedFailure` 签名去重，签名不含 `message` 与 `diagnostic_id`；进入 `ready` 时 `clearFailure()` 撤销常驻通知并清空签名。
- 侧栏与设置页共用同一 `useStorageLifecycle` 实例；设置页在 `phase === 'ready'` 时刷新存储快照并渲染数据目录页面（`frontend/src/features/sidebar/SettingsPage.tsx:33`），素材页仅在就绪后挂载业务请求。

## 既有覆盖与缺口

既有用例已覆盖：等待态 10 秒前无周期请求与到点检查、`ready` 10 秒节奏、`pagehide`/`pageshow` 立即检查、`waiting_retry` 通知去重与恢复撤销、原因变化替换通知、通知确认、设置页与侧栏共享单次轮询、等待态手动刷新后素材可用。

缺口（本轮补齐）：

1. `visibilitychange` 隐藏/可见路径没有用例，仅覆盖 `pagehide`/`pageshow`。
2. 显式刷新没有组件级用例直接断言“不走手动点击、立即查询并重置周期”。
3. `waiting_user` 周期检查的通知去重与恢复后撤销只由 `waiting_retry` 和手动刷新路径间接覆盖。
4. 等待态经自动周期检查恢复为 `ready` 后，设置页渲染与素材业务恢复没有用例（既有用例为手动刷新路径，设置页共享用例为 `ready` → `waiting_user` 方向）。

## 新增用例

`frontend/tests/components/StorageLifecycle.test.ts`（3 个）：

- `waiting_user stops checking while hidden and checks at once when visible`：隐藏期间 40 秒无请求；恢复可见立即查询一次，并按 10 秒重新排期。
- `an explicit refresh mid-cycle checks at once and restarts the waiting period`：等待态原周期推进到 4000ms（无请求）时调用控制器 `refresh()`，立即查询一次；再推进到刷新后 9000ms 仍无请求，说明旧 10 秒周期已被取消；再推进 1010ms 新增一次请求，说明新周期从刷新时重新计时。
- `waiting_user keeps one failure notification and withdraws it after recovery`：等待态周期检查在诊断编号与消息变化时仍只有 1 条失败通知；转入 `ready` 后旧通知被撤销且不新增。

`frontend/tests/components/SidebarNavigation.test.ts`（1 个）：

- `a periodic check after waiting for the user updates settings and reopens assets`：等待态设置页只显示重建入口；不点击刷新，仅靠 10 秒周期检查转入 `ready` 后，设置页读取并渲染存储快照、素材页解除等待并恢复业务请求，生命周期请求数从 2 增至 3。

用例通过真实浏览器中的 `Object.defineProperty(document, 'visibilityState')` 加 `visibilitychange` 事件模拟标签页可见性，未使用手动刷新代替自动周期检查。

## 验证

在当前工作树、`frontend` 目录下，使用项目现有 vitest 浏览器模式（Chromium，headless）：

| 命令 | 结果 |
| --- | --- |
| `pnpm exec vitest run tests/components/StorageLifecycle.test.ts` | 18 passed |
| `pnpm exec vitest run tests/components/SidebarNavigation.test.ts` | 19 passed |
| `pnpm exec vitest run tests/components/SidebarNavigation.test.ts tests/components/StorageLifecycle.test.ts` | 37 passed |
| `pnpm exec vitest run tests/components/StorageLifecyclePanel.test.ts tests/components/StorageSettings.test.ts` | 33 passed |
| `pnpm exec vitest run`（全量组件/宿主模拟） | 47 files / 404 passed |
| `pnpm -C frontend typecheck` | exit 0 |
| `pnpm -C frontend lint` | exit 0（脚本范围为 `frontend/src`、`extension`，不含 `frontend/tests`） |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed |

新增用例在补齐前曾因等待态周期检查逻辑而失败（初次运行时 2 项时序断言失败），按实现实际排期修正测试的计时余量后通过；显式刷新用例已按复核要求改为“原周期中途刷新”场景，未在源码上做变异验证。

## 复核更新

按复核要求重写了显式刷新用例，不再在周期起点刷新：等待态初始检查后推进 4000ms（无请求）再调用 `refresh()`，断言立即查询一次；随后推进到刷新后 9000ms 仍无请求（旧周期原时点已过，说明旧定时器被取消）；再推进 1010ms 新增一次请求（新周期从刷新时重新计时）。复核后重跑 `pnpm exec vitest run tests/components/StorageLifecycle.test.ts` → 18 passed，两个相关文件合计 37 passed，`pnpm -C frontend typecheck` exit 0；本轮未改业务源码，未重跑其余命令。

## 未覆盖与风险

- 未执行真实宿主（8188）预览：可见性切换、页面恢复、外部工具或另一标签页完成恢复的真实时间线均未由用户确认；组件测试不等于用户预览。
- 未执行跨进程并发写入场景，该一致性属存储服务层。
- 未运行后端测试套件，不在本指南范围；并行存储重构期间后端状态以其负责人的记录为准。
- 同一工作区存在并行前端工作：`StorageLifecycle.test.ts`、`SidebarNavigation.test.ts` 同期含其他 Agent 的改动（例如设置页重建入口用例），本轮只在文件中追加本 Feature 的用例，未覆盖或回退其内容。

## 后续建议

1. 真实宿主预览与[存储界面状态与通知的用户预览验收](../../research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md)合并执行，重点观察等待态 10 秒节奏、切回页面立即查询、外部恢复后侧栏/设置页/素材页同步与旧通知撤销。
2. 预览若暴露节奏问题，先核对 `visibilityState`、`pagehide`/`pageshow` 与后台 30 秒重试的相对时序，再决定是否调整 `WAITING_USER_MS`。
3. 本 Feature 保持活动，待用户确认预览后再按 feature-lifespan 归档。
