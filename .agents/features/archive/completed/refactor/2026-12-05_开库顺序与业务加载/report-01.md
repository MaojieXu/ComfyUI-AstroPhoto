# 开库顺序与业务加载：补验交付报告

## 1. 任务范围

按 [guide_prompt.md](guide_prompt.md) 核对侧栏「先查生命周期、需要时开库、`ready` 后才加载素材业务」的现行行为，复用已有组件用例并补齐缺口，运行受影响前端检查，然后把结果写入日志并在验收通过后归档。本报告不涉及存储生命周期状态所有权（属 `2026-12-05_存储生命周期单一所有者`），也不改产品行为。

## 2. 已执行内容

阅读：本目录 [log.md](log.md)、`AGENTS.md`、`feature-lifespan` skill、`docs/modules/storage.md`、`frontend/src/features/sidebar/Sidebar.tsx`、`frontend/src/features/storage/useStorageLifecycle.ts`、`frontend/tests/components/SidebarNavigation.test.ts`、`frontend/tests/host.ts`、`frontend/tests/host/fixtures.ts`、`frontend/src/features/assets/AssetsPanel.vue` 的请求入口。

行为核对：

- `Sidebar.tsx` 以 `storageLifecycle.phase === 'ready'` 渲染 `AssetsPanel`，否则在资产面板位置只显示 `storageLifecycle.assetsUnavailable` 文案，因此未就绪时根本不挂载素材业务组件。
- `useStorageLifecycle.ts` 挂载即 `poll(true)`：先 `GET /storage/lifecycle`，`not_open`（或启动态下 `waiting_retry`/`waiting_user`）才 `POST /storage/open`，然后重新查询生命周期并按相位排程（`opening`/`not_open` 1s、`waiting_retry` 5s、`waiting_user` 10s、`ready` 10s）。
- `Sidebar.tsx` 的刷新按钮在非 `ready` 相位调用 `refresh(true)`，只重跑生命周期与开库，不触达素材业务。

素材业务请求按 `AssetsPanel` 实际入口界定为 `/astrophoto/v1/library/*` 与 `/astrophoto/v1/catalog/*`；`/astrophoto/v1/status`、`/astrophoto/v1/storage/lifecycle`、`/storage/open`、`/storage/operations`、`/astrophoto/v1/mcp` 属状态或开库类请求，不在禁止范围。

## 3. 测试变更

复用的既有用例（未改断言）：

- `first visit waits for the library to open before loading assets`：首次进入的请求序列为 `[lifecycle, open]`（排除 mcp/status），未就绪期间资产面板只显示文案，`ready` 后才出现 `/astrophoto/v1/library/*`。
- `retries opening after the first status|open request fails`：首轮生命周期或开库失败后仍会重试并最终加载素材。
- `one Vue sidebar starts on Assets, loads its library, follows host locale and cleans up`：生命周期已为 `ready` 时不发起 `POST /storage/open`。

本轮修改（`frontend/tests/components/SidebarNavigation.test.ts`）：

- 新增文件级辅助 `businessPaths()`，只收集 `/astrophoto/v1/library/*` 与 `/astrophoto/v1/catalog/*`，避免把状态类请求误判为素材业务。
- `first visit waits for the library to open before loading assets` 与扩展后的失败用例均补上 `tabs[0].destroy()`/`container.remove()` 清理；两个用例都在断言「素材业务请求为空」，沿用先前不留活面板的写法会因为上一个用例的面板轮询把请求写进下一个用例的 mock。
- 扩展 `a failed open remains visible until the background check succeeds`（`waiting_retry`，自动重试）：失败通知可见期间断言素材业务请求为 `[]`；恢复到 `ready` 后断言素材业务请求出现。
- 新增 `waiting for the user keeps asset requests back until the library opens`（`waiting_user`，等待用户处理）：用假定时器推进首次查询、开库和一次 10s 重试后，断言资产面板仍为未就绪文案且素材业务请求为 `[]`；切到 `ready` 并点击刷新后断言素材业务请求出现。

没有新增同义用例，也没有改动实现代码。

## 4. 验证方式与结果

环境：Windows，Vitest 5.1.1 浏览器模式（Playwright + Chromium，headless），仅 mock 宿主边界 `frontend/tests/host.ts`；工作树 HEAD `d9807ba` 之上的并行改动未触碰。

| 命令 | 结果 |
| --- | --- |
| `pnpm vitest run tests/components/SidebarNavigation.test.ts`（补测前基线） | 1 file / 15 tests passed，6.73s |
| `pnpm vitest run tests/components/SidebarNavigation.test.ts`（补测后） | 1 file / 16 tests passed |
| `pnpm vitest run`（`frontend/`） | 47 files / 391 tests passed |
| `pnpm -C frontend typecheck` | 通过，无输出 |
| `pnpm -C frontend lint` | 通过，无告警 |

并行工作说明：本轮期间 `frontend/src/api/status.ts`、`useStorageLifecycle.ts`、`StoragePage.vue`、`sidebar.json`、`StorageLifecycle.test.ts`、`StorageSettings.test.ts` 等仍在被其他工作修改。全量套件第一次运行时（用例总数 390）出现 `StorageLifecycle.test.ts` 一条失败，重跑后（用例总数 391）全绿，失败来自当时正在进行的他属修改，与本 Feature 无关；本报告不评估那部分改动。测试只归属本次修改的用例，未改写他属改动。

未运行 `pnpm -C frontend build`：本轮只改测试文件，未改 `frontend/src` 或 `extension/`，测试通过 `vitest.config.mts` 的宿主别名运行，不需要构建产物；补测后 `js/main.js` 保持工作树原有状态。

## 5. 未覆盖范围

- 真实宿主（真实 ComfyUI 前端 + 真实后端 + 真实数据根）未执行；真实开库耗时、真实 `RECOVERY_REQUIRED`/`TARGET_NOT_EMPTY` 失败期间是否仍有业务请求只由模拟接口覆盖。
- 真实网络时序下的竞态（例如 `open` 返回 202 与生命周期轮询重合）只由模拟响应覆盖。
- `TaskPanel` 在 `relocating`/`resetting` 期间的行为、设置页自持 status/storage 资源的刷新时机不在本场景断言内。
- 未做用户可见界面预览；按指南，仅测试变更不要求真实宿主或用户确认。

## 6. 风险与后续建议

- 现有断言依赖 `phase === 'ready'` 才挂载 `AssetsPanel` 这一实现分支；若以后改为常驻挂载再按相位禁用，测试会失败并提示需要重新界定「业务请求」范围，这属于预期保护。
- 素材业务路径按前缀收集，新增其他素材域接口（例如未来的 `/astrophoto/v1/projects/*`）时需要同步 `businessPaths()`，否则会在失败期间漏检。
- 未发现与已确认需求偏离的行为，无需新增产品决定。

## 7. 归档与引用修复

- 目录移动：`.agents/features/2026-12-05_开库顺序与业务加载/` → `.agents/features/archive/completed/refactor/2026-12-05_开库顺序与业务加载/`（log.md、guide_prompt.md、report-01.md，无附件）。工作性质按维护类验收归入 `refactor`，与同源 `2026-12-05_存储生命周期单一所有者` 一致。
- 入链修复：`.agents/features/archive/completed/refactor/2026-12-05_存储生命周期单一所有者/guide_prompt.md` 内指向本 Feature 的相对链接由 `../../../../2026-12-05_开库顺序与业务加载/log.md` 改为 `../2026-12-05_开库顺序与业务加载/log.md`（两目录现为同级）。
- 保留的历史路径（未改动，均描述 2026-12-07 拆分当时的路径，不用于现行导航）：本目录 `log.md` 影响文件中的建档与新增行、`2026-12-05_存储生命周期单一所有者/log.md` 的拆分行、`.agents/features/2026-12-06_历史归档与项目文档重建调研/report-07-splits-b.md` 第 97、130 行的活动目录清单与状态列。其中 `report-07-splits-b.md` 的「活动、未验证」为当时状态，本 Feature 现为已完成归档。
- 检查：`uv run pytest tests/packaging/test_document_navigation.py` 4 passed；另以临时脚本对归档目录、同源 Feature 目录及 `2026-12-06_历史归档与项目文档重建调研` 的全部 Markdown 相对链接与标题锚点做同名规则校验，结果 `links ok`，脚本已删除。复搜 `2026-12-05_开库顺序与业务加载` 后剩余命中仅为上述历史路径、本目录状态行和已修正的入链。

## 8. 结论

R1 的四项补充验收（首次开库、已就绪不重复开库、失败期间不请求素材业务、恢复后加载素材）在组件级全部有断言覆盖并通过，无阻断项；Feature 归档至 `archive/completed/refactor/2026-12-05_开库顺序与业务加载/`。
