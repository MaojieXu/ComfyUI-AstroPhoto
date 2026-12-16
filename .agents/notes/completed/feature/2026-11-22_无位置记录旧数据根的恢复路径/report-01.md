# 交付报告 01：无位置记录旧数据根的恢复路径核对

- 日期：2026-12-07
- 范围：仅本 Feature（位置记录缺失时的开库与布局复核行为、测试补齐、日志与归档）。未修改业务实现，未修改其他 Feature 的需求。
- 依据：[log.md](log.md)、[guide_prompt.md](guide_prompt.md)、`docs/modules/storage.md`「就绪检查与位置记录」、`docs/api/http/contracts.md`、当前 `astrophoto/storage/{locations,runtime,initializer,lifecycle}.py`、`tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py`。

## 1. 任务与做法

按指南执行：先确认契约与实现，再在隔离数据根观察实际行为，最后补齐自动化覆盖并更新记录。

1. 读取契约与实现，确认「位置记录缺失」只影响身份比对，不单独构成失败条件；身份核对仍使用数据库登记、目录标记和本会话已读证据。
2. 在 `TemporaryDirectory` 隔离数据根上用 `AstroPhotoRuntime.initialize` 分别以宿主等价参数（`validate_default=True`）与运行时默认参数观察开库快照和 `ensure_layout()`（即 `POST /storage/init`）的实际状态与副作用；核对目录、标记、位置记录和未登记文件是否被改动。
3. 复用 `tests/backend/test_storage_init.py` 的隔离设施补两条用例，未新增依赖、未改动业务代码。
4. 复跑受影响层测试与 Ruff，记录结果。

## 2. 工作树状态与并行工作披露

本轮开始时 `.agents/features/` 存在大量未跟踪记录，且 `astrophoto/storage/locations.py`、`lifecycle.py`、`tests/integration/test_storage_init.py` 在 17:12–17:13 被并行工作修改（本 Feature 未修改这些文件）。并行工作带来的相关变化：

- `WorkspaceRegistry.require_default_workspace` 在状态可用后追加 `verify_location()`；身份不符时返回带 `workspace_id`/`path` 的 `WORKSPACE_IDENTITY_MISMATCH`。
- `StorageLifecycle.USER_ERRORS` 增加 `WORKSPACE_IDENTITY_MISMATCH`，宿主开库因此进入 `waiting_user`。
- 关联 Feature `2026-11-22_证据冲突时保留现场并报错` 于 17:21 归档到 `archive/completed/feature/`，其指南写明「缺记录的恢复规则」由本 Feature 承接。

因此本报告的结论描述 17:2x 之后的实际行为；`locations.py`/`lifecycle.py` 的这些改动不属于本 Feature 的交付内容。上述改动落盘期间（17:13）的整轮集成测试出现 1 次 `tests/integration/test_storage_init.py::test_open_reports_conflicting_default_location_record` 失败，编辑窗口结束后同一文件单跑与整轮复跑均通过，判定为并行写入造成的中途状态，而不是本 Feature 引入的回归。

## 3. 关键发现（隔离数据根实测）

数据根均先用 `AstroPhotoRuntime.initialize` 建立（含默认工作区 `storage/`、标记与位置记录），关闭后删除 `runtime/workspace-<id>.json`，再重新开库观察。

| # | 证据状态 | 宿主开库（`validate_default=True`） | `/storage` 快照 | `ensure_layout()` | 现场 |
| --- | --- | --- | --- | --- | --- |
| F1 | 登记 + 标记有效，无受管素材 | 成功 | `ready`，默认工作区 `online` | `ready`，`created=[]` | 位置记录保持缺失；`config/manifest.json`、`config/settings.json` 未改动；未生成新文件 |
| F2 | 登记有效、目录标记缺失 | 失败 `WORKSPACE_IDENTITY_MISMATCH`（含 `workspace_id`、`path`） | 运行时层：`degraded`，工作区 `identity_mismatch` | `WORKSPACE_IDENTITY_MISMATCH`（同上详情） | 标记未补建、`.staging/` 未补建、未登记文件字节不变、未生成位置记录 |
| F3 | 登记有效、默认工作区目录离线（整体移走） | 失败 `WORKSPACE_OFFLINE`（含 `workspace_id`、`path`） | 运行时层：`degraded`，工作区 `offline` | `RECOVERY_REQUIRED`「The managed storage directory is missing」，详情 `path` | `storage/` 未被重建；移走目录内文件字节不变；未生成位置记录 |
| F4 | 非默认工作区缺记录且标记缺失 | 成功（默认工作区可用） | `ready`，默认 `online`，该工作区 `identity_mismatch` | `WORKSPACE_IDENTITY_MISMATCH`（指向该工作区） | 标记未补建；未登记文件字节不变；未生成位置记录 |

结论：

- **历史不一致在目标组合下不再复现。** 原记录写的「缺少位置记录且无受管素材时 `GET /storage` 报就绪、`POST /storage/init` 报 `RECOVERY_REQUIRED`」在当前树不成立：F1 两处都报可用；F2/F3 两处都拒绝并给明确错误码。原因之一是 `require_default_workspace` 现在会核对位置记录，宿主开库在证据不足时不再发布服务。
- **R1 成立。** 缺少单独的位置记录本身不阻止开库或布局复核；F1 中开库与 `init` 都凭数据库登记和目录标记完成核对，且没有顺手写回位置记录（不自动「确认」目录）。
- **R2 成立。** 归属无法确认（标记缺失或目录离线）时保留现场：不补建标记、不补建子目录、不重建工作区目录、不改写未登记文件，并通过 `WORKSPACE_IDENTITY_MISMATCH`（用户可见、宿主 `waiting_user`）或 `RECOVERY_REQUIRED` 报告。
- **F4 属于既有设计，不是缺陷。** `docs/modules/storage.md` 规定 `/storage` 整体 `status` 由 Cache 与默认工作区健康决定，其他工作区只报告自身状态（`其他工作区离线时保留登记并报告状态`）。要让非默认工作区的不可用拉低整体状态，属于新的产品选择，本轮未改动，也未把它写成决定。

## 4. 实现与测试变更

- `tests/backend/test_storage_init.py`：新增 `test_missing_record_opens_ready_and_reconciles_asset_free_root`（F1：宿主等价开库 + `init` + 记录保持缺失 + 配置字节不变）与 `test_missing_record_and_marker_keeps_site_and_reports_identity_mismatch`（F2：快照 `degraded`、`init` 错误码与详情、现场保留）。
- 未改业务代码：核对结果与已确认契约一致，没有需要修复的行为偏差。
- 未改 `docs/`：契约段落（`docs/modules/storage.md`「就绪检查与位置记录」）已描述该行为，本轮只补充验证证据。

## 5. 验证方式与结果

均在项目独立 env `.venv` 中执行，工作目录为仓库根。

| 命令 | 结果 |
| --- | --- |
| `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_storage_init.py -k "missing_record or reentry"` | 3 passed, 75 deselected |
| `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend` | 811 passed, 57 skipped, 1 warning（114.67s） |
| `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration -m "not host"` | 314 passed, 1 skipped, 1 deselected（189.71s） |
| `.venv/Scripts/python.exe -m ruff check tests/backend/test_storage_init.py` | All checks passed |

隔离数据根探针（临时脚本，运行后删除）覆盖 F1–F4 的宿主等价开库、`/storage` 快照、`ensure_layout()` 与现场核对。

HTTP 层：`POST /storage/init` 的正常路径由既有 `tests/integration/test_storage_init.py::test_http_init_repairs_and_rechecks_the_host_root` 覆盖；`WORKSPACE_IDENTITY_MISMATCH` → `waiting_user` 的映射由同文件 `test_open_reports_conflicting_default_location_record` 覆盖（前置为记录冲突，与 F2 的缺失记录不同）。缺记录变体的 HTTP 断言未单独新增，结论由运行时层用例加生命周期映射用例间接支撑。

## 6. 未覆盖与风险

- 未使用真实旧数据根样本（未读取或改动用户 `~/.astrophoto`），全部为隔离目录；跨平台（非 Windows）未验证。
- 浏览器界面未由本 Agent 预览：`degraded`/`identity_mismatch`/`waiting_user` 的呈现与恢复入口文案未验收，按规则需用户预览确认。
- 报告第 2 节所述并行改动仍在进行中；若其后续调整 `require_default_workspace` 或 `USER_ERRORS`，F2/F3 的宿主层结论需要重跑（新增的两条后端用例不依赖该改动）。
- 非默认工作区整体状态（F4）如要改变，需要产品决定；本 Feature 未列入需求。

## 7. 建议

- 保留现有行为：开库只核对默认工作区身份与整体可用性，`init` 复核全部启用工作区；两者对同一位置给出同一个错误码。
- 后续若处理 F4，可评估 `/storage` 快照是否按「任一启用工作区身份不符即 `degraded`」调整，并在 `docs/modules/storage.md` 同步，再补用例。
