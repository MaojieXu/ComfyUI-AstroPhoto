# 未知顶层名称公开接口与界面承接核查报告

## 任务范围
按 [guide_prompt-display.md](guide_prompt-display.md) 完成用户已确认的未知名称展示需求：

- 在公开生命周期错误详情中提供未知顶层名称，沿用排序和最多 100 项的行为，并同步接口契约、消费者类型和测试。
- 保持其他错误详情行为不变。
- 按项目规则核查界面展示的承接工作；不擅自修改用户可见界面。
- 验证正常名称、文件与目录混合、超过 100 项以及拒绝接管和保留现场。

## 实际完成内容
- `astrophoto/storage/lifecycle.py`：`_public_failure` 的详情白名单加入 `entries`。排序和 100 条上限仍由 `check_data_root` 产生，不在公开层重复处理。
- `tests/integration/test_storage_api.py`：
  - 未知文件加目录的 HTTP 用例断言 `details.entries == ["keep", "legacy"]`。
  - 新增 150 个未知项的用例，断言 `GET /storage` 和 `GET /storage/lifecycle` 都返回排序后前 100 个名称、绝对路径，且未接管数据根。
- 文档：`docs/api/http/contracts.md` 记录开库错误的 `details.path` 和 `details.entries`；`docs/modules/storage.md` 记录拒绝接管时公开名称并保留现场。
- 未修改前端代码、`docs/api/inventory.json` 或响应模型。`StorageFailure.details` 本来就是 `additionalProperties` 的字典，`tests/packaging/test_api_inventory.py` 通过。
- 更新 [log.md](log.md)，并把 Feature 从 `archive/completed/feature/` 恢复到活动目录，因为界面展示仍未完成。

## 关键发现与证据
- 公开投影位置：`_public_failure` 逐键复制领域详情（`astrophoto/storage/lifecycle.py:96-97`）。加入 `entries` 后，`/storage` 和 `/storage/lifecycle` 共用同一个 `_failure_envelope`，两处都会返回名称。
- 名称来源：`check_data_root` 返回 `{"path": str(root), "entries": unknown[:100]}`，`unknown` 已按名称排序（`astrophoto/storage/initializer.py:58-62`）。测试确认文件与目录混合时仍按名称排序，150 项时截断为 100 项。
- 其他错误行为：当前只有数据根未知内容错误同时带 `path` 和 `entries`；整库搬迁入口已移除，`_inspect_move` 的 `entries` 不经过公开路由。其余 `TARGET_NOT_EMPTY` 产生点只带路径或无详情，公开结果不变。
- 界面现状：`frontend/src/features/storage/useStorageLifecycle.ts` 在失败通知的详情行中展示错误码、诊断编号、`details.path` 和备份信息，不读取 `entries`；`StorageLifecyclePanel.vue` 只显示搬迁、重建和操作按钮；资产页在未就绪时只显示 `assetsUnavailable` 文案。
- 侧栏详情归属：`2026-12-05_侧栏保留开库错误详情` 仍处于活动/失败状态，等待用户决定详情放侧栏还是只在通知对话框。未知名称展示不应绕开该决定单独改动侧栏。
- 消费方类型：`frontend/src/api/status.ts` 的 `StorageFailure.details` 是 `Record<string, unknown>`，新增键不需要类型修改。

## 界面承接核查
- 后端已提供 `error.details.entries`，前端尚未使用；本轮不标记界面已实现或已验收。
- 可选方案 A（建议，保持最小改动）：在现有失败通知的详情对话框中增加一行未知名称。`showDetails` 已支持多行并允许换行，只需在 `useStorageLifecycle.ts` 的 `lines` 中加入名称，并补充中英文词条；去重签名应包含名称，避免同名路径下内容变化时不刷新提示。
- 可选方案 B：在侧栏失败区新增名称列表。该位置取决于 `2026-12-05_侧栏保留开库错误详情` 的待决定项，暂不实施。
- 方案 A 仍需用户确认文案、名称连接方式（逐行或逗号分隔）和最多 100 个名称的展示密度，再由主 Agent 实现并运行组件测试；真实宿主界面由用户预览验收。

## 验证方式与结果
环境：Windows、Python 3.12.15、uv 0.13.8；HTTP 用例使用 aiohttp `TestServer` 和现有 V3 宿主替身，不是真实 8188 宿主。

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/integration/test_storage_api.py -q -k "unexpected_data_root or unknown_entries"` | 2 passed in 1.18s |
| `uv run pytest tests/integration/test_storage_api.py tests/backend/test_storage_init.py tests/integration/test_storage_init.py tests/backend/test_storage_reset.py -q -rs` | 184 passed, 1 skipped in 38.22s |
| `uv run ruff check astrophoto/storage/lifecycle.py tests/integration/test_storage_api.py` | All checks passed |
| `uv run pytest tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py -q` | 11 passed in 3.84s |

跳过项：`tests/backend/test_storage_reset.py:295` 需要另一卷上的可写备份目录（`ASTROPHOTO_TEST_BACKUP_VOLUME`），当前环境不具备，与本改动无关。

## 未覆盖范围
- 前端未改动，未运行 `pnpm -C frontend typecheck`、`lint` 或组件测试；不属于本轮变更范围。
- 真实 ComfyUI 8188 宿主下的开库失败提示和用户界面预览未执行。
- 符号链接、junction、只读卷和超长路径下的名称列表未覆盖。
- 整库搬迁入口已移除，未验证该路径的 `entries` 行为。

## 风险与后续建议
- 公开错误详情会包含用户本地文件和目录名称。接口仅在本机受信边界使用，响应不写入日志；界面展示时仍应避免把完整路径扩散到普通日志。
- 最多 100 个名称可能较长，界面需要确认换行或截断展示方式；后端的数量边界不变。
- 白名单对 `entries` 是通用的：若将来恢复整库搬迁，目标目录的未知名称也会公开。当前没有可达路径，若恢复搬迁需重新核对契约。
- 界面方案确认后，按 comfy-frontend 流程实现并补组件测试；真实宿主预览由用户完成。

## 结论
用户确认的公开接口部分已完成并通过测试：开库失败时 `/storage` 和 `/storage/lifecycle` 返回数据根绝对路径和排序后最多 100 个未知名称，拒绝接管与现场保留行为不变。界面展示尚未实施，方案待用户确认，Feature 已恢复为活动状态。
