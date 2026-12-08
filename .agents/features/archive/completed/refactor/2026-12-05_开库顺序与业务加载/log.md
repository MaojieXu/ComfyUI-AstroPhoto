# 开库顺序与业务加载

## 当前状态

- 状态：已完成并归档至 `.agents/features/archive/completed/refactor/2026-12-05_开库顺序与业务加载/`（2026-12-07）。
- 当前进度：组件级验收已补齐并通过；交付报告见 [report-01.md](report-01.md)。
- 剩余工作：无。真实宿主时序与失败短路仍只有模拟接口证据，已记入报告的未覆盖范围。
- 待决定事项：无。

## 当前需求

- R1（已确认，2026-12-05 结构重构职责决定；同 `2026-12-05_存储生命周期单一所有者` 的 R3）：侧栏请求顺序与既有行为（先查生命周期、需要时开库、`ready` 后加载业务）不变。

## 方案与决策

- 就绪后才加载业务由侧栏按 `phase` 分支实现：`Sidebar.tsx` 把 phase 传给子组件，资产标签在未就绪时只显示文案（历史决策）。
- 设置页自持 status/storage 资源并以 refreshToken 与侧栏同步，不改变开库顺序（历史决策）。
- 状态与调度的所有权、去重与通知见 `2026-12-05_存储生命周期单一所有者`，本场景只断顺序。
- 用户确认验收范围聚焦依赖数据根的素材业务；生命周期、通用状态和 MCP 状态等请求不属于禁止范围。设置页的 status/storage 资源与共享生命周期控制器职责不同，不视为冲突。

## 验收场景

### S1：开库顺序与业务加载（关联 R1）

- 前置条件：数据根未开或已关闭。
- 操作与输入：打开侧栏；等待状态变为 `ready` 后切到资产标签。
- 预期结果：先查生命周期、需要时开库、`ready` 后才加载业务内容；失败时不请求业务接口。
- 当前验证：通过（组件级，2026-12-07）。`frontend/tests/components/SidebarNavigation.test.ts` 的 `first visit waits for the library to open before loading assets` 断言首次进入的请求序列为 `[lifecycle, open]` 且未就绪期间无素材业务请求，`ready` 后才出现 `/astrophoto/v1/library/*`；`a failed open remains visible until the background check succeeds` 断言 `waiting_retry` 失败期间素材业务请求为 `[]`、恢复后出现；新增 `waiting for the user keeps asset requests back until the library opens` 覆盖 `waiting_user` 期间（含一次 10s 重试）不请求素材业务、恢复后加载；`one Vue sidebar starts on Assets, loads its library, follows host locale and cleans up` 断言已就绪时不发起 `POST /storage/open`。素材业务按 `AssetsPanel` 实际入口认定为 `/astrophoto/v1/library/*` 与 `/astrophoto/v1/catalog/*`，状态、生命周期、开库、任务、MCP 请求不计入。
- 验证环境与命令：Windows、Vitest 5.1.1 浏览器模式（Playwright/Chromium headless）、仅 mock 宿主边界 `frontend/tests/host.ts`；`pnpm vitest run tests/components/SidebarNavigation.test.ts` 16 passed，`pnpm vitest run` 47 files / 391 passed，`pnpm -C frontend typecheck` 与 `pnpm -C frontend lint` 通过。全量套件期间他属前端文件仍在修改，首次运行出现过一条他属用例失败，详见 [report-01.md](report-01.md)。
- 未覆盖项：真实宿主（真实 ComfyUI 前端与后端、真实数据根、真实开库失败）未执行；`TaskPanel` 在搬迁/重置期间的行为、设置页自持 status/storage 资源的刷新时机不在本场景断言内；未做用户可见预览。

## 影响文件

- 2026-12-07｜新增｜`.agents/features/2026-12-05_开库顺序与业务加载/log.md`｜由 `2026-12-05_存储生命周期单一所有者` 的 S2 迁出建档；无附件搬迁。
- 2026-12-07｜无代码变更｜`frontend/src/features/sidebar/Sidebar.tsx`｜仅记录现状，未修改。
- 2026-12-07｜修改｜`frontend/tests/components/SidebarNavigation.test.ts`｜新增 `businessPaths()` 辅助（素材业务仅取 `/astrophoto/v1/library/*` 与 `/astrophoto/v1/catalog/*`）；首个开库用例与失败用例补 `tabs[0].destroy()`/`container.remove()` 清理，避免遗留面板轮询污染「素材业务请求为空」的断言；扩展 `a failed open remains visible until the background check succeeds`，断言失败期间无素材业务请求、恢复后加载；新增 `waiting for the user keeps asset requests back until the library opens` 覆盖 `waiting_user` 期间的阻断与恢复。未改实现代码。
- 2026-12-07｜新增｜`.agents/features/2026-12-05_开库顺序与业务加载/report-01.md`｜补验交付报告（范围、证据、验证命令与未覆盖项）。
- 2026-12-07｜修改｜`.agents/features/2026-12-05_开库顺序与业务加载/log.md`｜记录验收范围及交接入口。
- 2026-12-07｜新增｜`.agents/features/2026-12-05_开库顺序与业务加载/guide_prompt.md`｜交接补验与归档任务。
- 2026-12-07｜移动｜`.agents/features/2026-12-05_开库顺序与业务加载/` → `.agents/features/archive/completed/refactor/2026-12-05_开库顺序与业务加载/`｜验收通过后归档（log、guide_prompt、report-01 均无附件）。

## 关键变化

- 2026-12-06（历史）：该分支在原日志中作为 S2 与「状态单一所有者」场景并存，标未执行。
- 2026-12-07：从原日志迁出为独立场景。理由：本场景操作是打开侧栏看请求顺序与加载时机，可观察结果是请求序列；原场景操作是同时挂载侧栏与设置页，可观察结果是不出现两套状态或重复轮询，两者不能由同一操作验收。验证状态保持未执行。
- 2026-12-07：用户同意按素材业务范围补验；复核确认设置页自有的 status/storage 资源与侧栏共享的生命周期控制器并不矛盾，纠正先前的误判。
- 2026-12-07：按 [guide_prompt.md](guide_prompt.md) 完成补验。复用四个既有用例，扩展失败场景为「失败期间无素材业务请求、恢复后加载」并补清理，新增 `waiting_user` 场景；组件级全部通过，真实宿主未执行。验收通过后归档至 `archive/completed/refactor/`。
