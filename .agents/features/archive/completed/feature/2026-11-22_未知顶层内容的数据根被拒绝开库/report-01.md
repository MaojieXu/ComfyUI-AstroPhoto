# 未知顶层内容开库测试交付报告

## 任务范围
按 [guide_prompt.md](guide_prompt.md) 补充并运行自动化测试，验证数据根存在未知顶层内容时在开库入口被拒绝：

- 未知文件和目录被识别，开库拒绝并报告 `TARGET_NOT_EMPTY`。
- 未知文件和目录内容不被删除、改写或迁移，按文件字节核对。
- 错误详情包含数据根绝对路径和未知名称，超过 100 项时最多返回 100 条。

先核对现有 `tests/integration/test_storage_api.py` 的未知内容用例和错误契约，复用隔离设施，区分开库入口行为与底层函数行为。

## 实际完成内容
- 扩展 `tests/integration/test_storage_api.py::test_unexpected_data_root_content_preserves_status_route`：数据根加入未知目录 `legacy/frame.fit`，断言生命周期错误的 `details.path` 是数据根绝对路径，失败前后所有文件字节和目录结构一致，且没有创建配置或协调记录。
- 在 `tests/backend/test_data_root_layout.py` 新增 `test_open_rejects_unknown_top_level_content_without_taking_over`：直接调用 `DataRoots.open`，断言未知文件、目录和空目录都进入 `entries`，运行时工厂未被调用，现场字节和结构不变。
- 新增 `test_open_limits_unknown_entry_details_to_100`：150 个未知项时 `entries` 为排序后前 100 个名称，`path` 为绝对路径。
- 更新 [log.md](log.md) 的需求、验收结果、影响文件和待决定项；未修改产品代码。
- 归档后运行文档链接检查，更新 `.agents/features/2026-11-22_旧布局数据根升级的处置方案/guide_prompt.md` 中指向本 Feature 的链接。

## 关键发现与证据
- 顶层白名单由 `DEFAULT_LAYOUT` 派生，当前允许 `config`、`database`、`storage`、`storage-recovery`、`runtime`，只比较顶层名字（`astrophoto/storage/initializer.py:58-62`）。原日志中“固定四个名称”的描述已过期，本轮记录以代码声明为准。
- 两处拒绝都在创建任何内容之前：`DataRoots._check_initial_contents` 先调 `check_data_root`（`astrophoto/storage/data_root.py:200`），`open` 在取得目录锁和实例锁之前再次执行（`astrophoto/storage/data_root.py:264`）。测试用 `pytest.fail` 工厂证明拒绝发生在运行时接管之前。
- HTTP 公开错误详情与 `StorageError` 不一致：`_public_failure` 只复制 `path`、`workspace_id`、`schema` 等白名单键（`astrophoto/storage/lifecycle.py:96`），`entries` 被丢弃。实际 `GET /storage` 的 `error.details` 只有 `path`、`config_invalid`、`database_recovery_available`。按指南“不擅自改变接口”，本轮只记录证据，未改白名单。
- 现有长期文档 `docs/modules/storage.md` 和 `docs/api/http/contracts.md` 没有承诺开库错误包含未知名称；`entries` 目前是存储层 `StorageError` 的实现细节。

## 验证方式与结果
环境：Windows、Python 3.12.15、uv 0.13.8，项目独立 uv 环境；HTTP 用例使用 aiohttp `TestServer` 和现有 V3 宿主替身，不是真实 8188 宿主。

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend/test_data_root_layout.py tests/integration/test_storage_api.py -q` | 80 passed in 14.09s |
| `uv run pytest tests/backend/test_storage_init.py tests/integration/test_storage_init.py tests/integration/test_storage_reset.py -q` | 96 passed in 21.82s |
| `uv run ruff check tests/backend/test_data_root_layout.py tests/integration/test_storage_api.py` | All checks passed |

新增和修改的用例都实际执行并通过；未出现跳过。

## 未覆盖范围
- 真实 ComfyUI 8188 宿主下的开库失败与用户界面提示未执行；HTTP 用例依赖宿主替身。
- 前端不展示 `entries`，未知名称对用户是否可见未验证。
- 符号链接、junction、只读卷、超长路径下的未知内容未覆盖；本 Feature 只验证普通文件和目录。
- MCP 开库路径未单独执行，MCP 与前端都通过同一生命周期入口。

## 风险与后续建议
- 若产品希望用户在开库失败时看到具体未知名称，需要决定是否在 `_public_failure` 白名单中加入 `entries`，并同步 `docs/api/http/contracts.md` 和前端提示。本轮保持现状，未扩大接口。
- 100 条上限只作用于错误详情，不改变拒绝行为；后续若改用更精确的错误结构，应保留“最多 100 条”的容量边界。
- 本工作区存在其他并行修改（工作树中大量未暂存和未跟踪文件），本报告只覆盖上述测试和 Feature 文档；未提交、未回退其他改动。

## 结论
指南列出的三项验收都在开库入口验证通过，未知内容在接管前被拒绝且现场保持不变。HTTP 公开错误详情不含未知名称属于现行接口边界，已记录为待决定项；不阻塞本 Feature 的验收。
