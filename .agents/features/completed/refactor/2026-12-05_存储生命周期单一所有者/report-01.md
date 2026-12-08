# 交付报告：存储生命周期单一所有者组件测试（2026-12-07）

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 核对 `Sidebar.tsx`、`SettingsPage.tsx`、`StorageLifecyclePanel.vue`、`useStorageLifecycle.ts` 的生命周期控制器创建、传递、轮询与销毁，补齐「侧栏与设置页共享状态、不重复轮询」的组件测试，更新日志，满足条件后归档。开库请求顺序由 `2026-12-05_开库顺序与业务加载` 承接，本报告不涉及。

## 实际完成

1. 核对控制器所有权：`useStorageLifecycle` 只被 `frontend/src/features/sidebar/Sidebar.tsx:29` 调用；`SettingsPage` 通过 `storageLifecycle` prop 接收（`frontend/src/features/sidebar/SettingsPage.tsx:24,119`）；`StorageLifecyclePanel` 直接消费传入的 controller（`frontend/src/features/storage/StorageLifecyclePanel.vue:9`）。`SettingsPage` 是 `Sidebar` 的子组件，二者同处一个 Vue 根。
2. 在 `frontend/tests/components/SidebarNavigation.test.ts` 新增用例 `settings storage reuses the sidebar lifecycle poll and shares its state`：挂载真实侧栏 + 假定时器，只统计 `/astrophoto/v1/storage/lifecycle` 请求，断言
   - `ready` 挂载后为 1 次；进入设置→存储（Configuration）后面板显示控制器携带的重建回执，请求数仍为 1，即没有第二套生命周期轮询；
   - 推进 9999ms 不变、再 1ms 变为 2 次，符合单套 10s 节奏（两套控制器会翻倍）；
   - 相位切到 `waiting_user` 后由同一控制器驱动设置页面板的重建入口与侧栏资产不可用文案，请求数按单套节奏变为 3；
   - 卸载后推进 30s 请求数仍为 3，定时器与监听已清理。
3. 将测试内 `lifecycle` 辅助函数的相位类型放宽到 `waiting_user`，避免为新增用例另建重复的响应构造。
4. 核对现行契约：恢复、重建、通知仍全部经该 controller 发起（`confirmReset`/`reset`/`selectDatabase`/`acknowledgeNotices`），既有 `StorageLifecycle.test.ts` 覆盖确认对话、数据库恢复、重建进度与通知去重，未发现需要修改行为的分歧。

## 关键发现及证据

1. 原日志的「真实宿主中两处同时挂载的请求计数」缺口不再成立。`SettingsPage` 是 `Sidebar` 的子组件，`StorageLifecyclePanel` 在同一 Vue 根内渲染；`useStorageLifecycle` 只有 `Sidebar.tsx` 一处调用。真实宿主没有第二个挂载点，该缺口降级为结构保证，未单独采集真实宿主计数。
2. 数据根整体搬迁状态在前后端仍然存在，但已没有可达入口，是否清理需要产品决定，本 Feature 未改行为：
   - 后端 `StorageLifecycle.relocate` 仍在（`astrophoto/storage/lifecycle.py:252`，`_finish_relocate` 在 `:284`），数据根搬迁路由已从 `astrophoto/storage/routes.py` 移除；现存 `POST /storage/locations/{id}/relocate`（`routes.py:180`）是工作区重新绑定，不是整库搬迁。全仓 `relocate(` 调用只剩 `tests/backend/test_storage_lifecycle_async.py:225,263`。
   - 契约文档仍描述该状态：`docs/api/http/contracts.md:9` 写明「搬迁中另包含 `relocation`」，`docs/modules/storage.md:32` 列出 `relocating` 阶段。
   - 前端相应保留处理：`frontend/src/api/status.ts:39` 校验 `relocation`，`useStorageLifecycle.ts:40,93-110` 处理 `relocating` 间隔与搬迁通知，`StorageLifecyclePanel.vue:13-19` 渲染进度，`TaskPanel.vue:93-104` 生成搬迁任务，`Sidebar.tsx:199` 在 `relocating` 时启用任务面板。
   - 可选处理：保留（后端能力与文档一致，等入口恢复）或整体移除（后端 `relocate`、schema、文档与前端处理一并删除）。两者都需要单独确认，本报告不写为决定。
3. `useStorageLifecycle.ts:23-35` 的失败通知、重建成功通知、通知确认集合与恢复回调是模块作用域状态，跨实例共享。当前单所有者下行为正确（既有用例也依赖该去重），若将来新增挂载点需改为 controller 内状态。

## 验证方式和结果

| 命令 | 结果 |
| --- | --- |
| `pnpm -C frontend exec vitest run tests/components/SidebarNavigation.test.ts` | 15 个用例通过（含新增用例） |
| `pnpm -C frontend exec vitest run tests/components/StorageLifecycle.test.ts tests/components/StorageLifecyclePanel.test.ts tests/components/TaskPanel.test.ts tests/components/StorageSettings.test.ts` | 4 个文件 55 个用例通过 |
| `pnpm -C frontend exec vitest run tests/components` | 36 个文件 321 个用例全部通过 |
| `pnpm -C frontend typecheck` | 通过，无输出 |
| `pnpm -C frontend lint` | 通过，无输出（配置只覆盖 `frontend/src` 与 `extension`） |

测试环境：Vitest 5.1.1 浏览器模式，Chromium/Playwright，仅 mock 宿主边界（`frontend/tests/host.ts`）。本轮先失败一次（首次轮询后开库重试的微任务链未在第 2 次调用前完成），改为从 `ready` 相位开始计数并去掉显式刷新断言后通过；显式刷新路径已由既有 `a failed open remains visible until the background check succeeds` 用例覆盖。

## 未覆盖范围

- 真实宿主（8188）中的请求计数未单独采集：结构证据表明不存在第二处挂载，未启动宿主观测。
- 用户界面预览未执行：本次只新增测试，无可见界面变更。
- `pnpm -C frontend build` 未执行：`frontend/src`、`extension` 未修改，`js/main.js` 产物不需要更新。
- 后端测试未执行：无后端代码改动；数据根搬迁结论来自静态调用链核对。

## 风险与后续建议

- 数据根搬迁处理的前后端残留会让读者以为该能力仍可达；建议作为独立清理项由用户决定去留，若移除需同时改 `docs/api/http/contracts.md`、`docs/modules/storage.md`、`frontend/src/api/status.ts`、`useStorageLifecycle`、`StorageLifecyclePanel`、`TaskPanel` 和后端 `lifecycle.py`/`schemas.py` 及后端用例。
- 新增用例使用假定时器并推进 30s，覆盖了已调度定时器的清理；若将来把生命周期改为 `setInterval` 或新增其他 10s 内自调度请求，需同步复核该用例的计数预期。
