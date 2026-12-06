# 前端架构与宿主边界重构 — TEST

## 基线复现（2026-12-05）

| 检查 | 结果 | 说明 |
| --- | --- | --- |
| `pnpm -C frontend typecheck` | 通过 | `vue-tsc --noEmit`，无输出 |
| `pnpm -C frontend lint` | 通过 | ESLint 无警告 |
| `pnpm -C frontend exec vitest run` | 失败 | 339 通过 / 4 失败；失败集中在 `BundleBoundary`（3）和 `Localization`（1） |
| `node frontend/scripts/check-build.mjs` | 通过 | 现有构建产物 |
| `node frontend/scripts/check-proxy.mjs` | 失败 | 等待 4 个扩展超时；当前 `initializeFrontend` 注册 5 个 |
| 8188 宿主 | 未重启 | 调查时正在监听；未操作 |
| 真实界面 | 未执行 | 由用户预览 |

失败证据：

- `BundleBoundary.test.ts:87` 期望 `['vue-basic','AstroPhoto.ScientificNodes','AstroPhoto.Sidebar']`，实际多出 `AstroPhoto.DeclaredPreviews`；后两个用例缺少 `/storage/lifecycle` 响应，侧栏停在开库失败态。
- `Localization.test.ts` 的 `en`/`zh` 映射只合并 drawing/sidebar/assets，未合并 `mcp.json`，因此 `mcp.*` 被报缺失。
- `check-proxy.mjs:43-44` 等待/断言 4 个扩展，实际为 5 个。

## 验证清单

| 需求/阶段 | 场景及预期 | 状态 | 入口 / 结果 |
| --- | --- | --- | --- |
| R1 | 修正后 BundleBoundary、Localization、check:proxy 通过；不改变扩展注册本身 | 待执行 | `vitest`、`check:proxy` |
| R2 | 开库失败只通知一次；自动重试不重复；ready 后关闭通知；侧栏详情/重试保留 | 待执行 | 新增生命周期测试 + 真实宿主预览 |
| R3 | ready 低频检查；显示页面立即刷新；关闭/恢复/通知变化可见 | 待执行 | 新增请求计数测试 |
| R4 | waiting_user 低频；用户操作/可见恢复立即刷新；其他页面恢复可见 | 待执行 | 新增状态调度测试 |
| R5 | 隐藏页暂停生命周期/MCP；恢复立即同步；任务/画布不暂停 | 待执行 | 新增可见性测试 + 现有 TaskPanel |
| R6 | 通知标题/描述格式；业务去重保持 | 待执行 | TaskPanel、Sidebar、通知适配测试 |
| R7 | 等价图标替换；无替代保留；可访问名称不变 | 待执行 | 组件测试 + 用户预览 |
| R8 | 控件迁移后焦点/禁用/键盘/主题不变 | 待执行 | 组件测试 + 用户预览 |
| R8 | 失败提示附近恢复入口只在适用状态出现 | 待执行 | Sidebar 测试 + 真实宿主 |
| 结构 | 目录迁移后全部 import/typecheck/lint/vitest/check:build 通过 | 待执行 | 全套前端 |
| 拆分 | CatalogProjects、StoragePage、ImportAssets、SirilNodes 行为不变 | 待执行 | 对应组件/宿主测试 |
| 契约 | 畸形响应统一 schema 错误；合法响应不误报 | 待执行 | 契约测试 + 后端核对 |
| 搬迁 | 预检、阻止任务、确认、阶段、成功新路径/旧副本、失败/中断 | 待执行 | Feature 01 隔离数据根 + 真实宿主 |

## 未覆盖

- 真实宿主界面、真实主题、窄侧栏、键盘焦点视觉、数据目录搬迁的真实大目录/跨卷场景。
- 后端架构重构并行期间的完整后端回归；本 Feature 不把其他 Agent 未完成的检查记为通过。
- 未运行 `frontend/tests/host/*.mjs`（需要隔离宿主环境）。


## 本轮实际验证（2026-12-05）

| 检查/场景 | 状态 | 结果与入口 |
| --- | --- | --- |
| 前端 typecheck | 通过 | `pnpm -C frontend typecheck` |
| 前端 lint | 通过 | `pnpm -C frontend lint`，无警告 |
| 前端全量 Vitest | 通过 | 39 文件 / 350 项（Chromium 模拟宿主） |
| 构建与代理 | 通过 | `pnpm -C frontend build`、`check:build`、`check:proxy`；5 个扩展和单 JS/CSS 产物 |
| 生命周期调度与失败通知 | 通过 | `StorageLifecycle.test.ts`：ready 10s、页面恢复立即、waiting_retry 一次通知、waiting_user 10s、ready 关闭通知 |
| 开库失败恢复入口 | 通过 | `SidebarNavigation.test.ts`：waiting_user 直接显示选择原数据库 |
| 数据目录搬迁前端 | 通过 | `DataRootRelocation.test.ts`：预检、阻断任务、确认、开始和 refresh |
| 数据目录搬迁后端 | 通过 | `tests/integration/test_storage_data_root_relocation.py` 3 项：成功重开、活动任务阻断、失败不报告成功 |
| 存储生命周期/API 回归 | 通过 | `test_storage_api.py`、`test_storage_init.py`、`test_storage_lifecycle_recovery.py` 共 171 项 |
| 接口清单与文档导航 | 通过 | `test_api_inventory.py`、`test_document_navigation.py` 共 11 项 |
| MCP 状态接受搬迁阶段 | 通过 | `mcp/tests/test_target_discovery.py` 3 项（含 relocating） |
| 真实宿主界面/搬迁大目录/跨卷 | 未执行 | 需用户隔离宿主预览；未操作真实数据 |
| 其它 Agent 的完整后端回归 | 未通过（非本轮） | 组合运行 199 项中 `test_storage_lifecycle_recovery.py::test_restore_detects_sidecar_added_during_final_directory_scan` 失败；`recovery.py` 由并行后端重构修改，未归因或覆盖 |

R5 宿主通知迁移复测：Chromium 组件测试 275 项通过。覆盖软件状态加载失败、错误去重与恢复、宿主通知重试、部分失败详情与字段级反馈。类型检查、lint 和构建检查通过，8188 返回新前端资源。真实宿主界面待用户预览。

## 审查修复收尾（2026-12-05 晚）

| 项 | 状态 | 验证 |
| --- | --- | --- |
| 开库失败诊断直接选择原数据库 | 已实现 | `waiting_user` 且 `database_recovery_available` 时显示次要入口；调用 `nativePicker('file')` 后提交 `/storage/recovery/database` 并刷新生命周期。`StorageLifecycle.test.ts` 覆盖可用、不可用和失败原因；真实界面待用户预览。 |
| 文件夹选择器不可用 | 已实现 | 操作按钮下方保留 `pickerUnavailable` 提示，`target || picked` 时显示手动目标表单。`DataRootRelocation.test.ts` 覆盖提示、手动输入和预检。 |
| 重建成功通知生命周期 | 已实现 | 成功通知 `duration: 8000`；同一备份路径不重复，重新挂载不重复。`StorageLifecycle.test.ts` 覆盖 8 秒参数、重复同步、二次挂载和新重建时撤销；`StorageLifecyclePanel.test.ts` 覆盖设置页保留备份路径与工作区结果。 |
| 导入预检过期文案 | 已实现 | 新增 `assetLibrary.errors.PREVIEW_EXPIRED` 中英文；`DirectImportRecovery.test.ts` 断言文案且重试不重复提交已受理作业。 |

复测：前端 45 文件 / 376 项通过；typecheck、lint、build、check-build 通过。真实宿主界面未验收。
