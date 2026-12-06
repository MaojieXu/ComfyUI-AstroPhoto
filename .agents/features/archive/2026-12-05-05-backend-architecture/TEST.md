# 后端架构重构 — TEST

## 验证场景

| 场景 | 入口 | 状态 | 说明 |
| --- | --- | --- | --- |
| 装配：存储包不依赖业务域 | `python -c "import astrophoto.storage"` 模块表；`tests/packaging/test_library_architecture.py` | 通过 | 导入后无 `astrophoto.assets/equipment` 模块 |
| 装配：业务恢复在 `AstroPhotoRuntime` 完成后执行 | `tests/backend/test_bundle_contract.py`、`test_storage_init.py` | 通过 | Bundle 初始化/关闭、启动失败清理、锁转交 |
| 工作区不可用码表 | `tests/backend` 相关用例 | 通过 | 7 处站点改用共享集与显式扩展 |
| 设置模型 | `tests/backend`、`tests/integration` 设置用例 | 通过 | 读写往返、旧键、未知顶层键拒绝 |
| 素材时间戳 | `tests/backend/test_asset_timestamps.py` 9 项 | 通过 | 创建、分类编辑、属性变更、项目引用、Schema 默认值、格式 |
| Siril 包内导入 | `tests/backend/test_siril*.py`、`tests/packaging` | 通过 | 共享模块集中在 `_dependencies.py` |
| HTTP 设备/素材错误保持 | `tests/integration/test_equipment_api.py`、`test_photography_library.py` | 与基线一致 | 7 项设备用例在 HEAD 同样失败（并发 MCP 重构） |
| MCP 更新错误保持 | `mcp/tests/*` | 未执行 | MCP 正在重构，由负责人确认 |

## 未覆盖

- 真实宿主界面、真实 Windows 卷、Siril 实际执行均未在本次自动化中覆盖。
- 数据目录搬迁与全部节点迁移在各自 Feature 验证。

## 收尾复测（2026-12-05 晚）

- 原 20 项非宿主集成失败已处理：设备 7 项改为提交删除影响令牌；MCP 素材 8 项按按名称/统一确认契约更新测试，并修正 `library_deletion_impact` 暴露原始 `impact_revision` 的实现；素材删除 5 项按后端唯一解析、实例绑定和统一确认错误更新测试。
- `pytest tests/integration -m "not host"`：304 passed, 1 skipped, 1 deselected。
- `pytest tests/backend`：704 passed, 57 skipped。
- `pytest -c mcp/pyproject.toml mcp/tests`：379 passed（`mcp/pyproject.toml` 增加项目根 `pythonpath`，使公开 API 测试可导入 `astrophoto`）。
- 8188 测试宿主已重启：监听 PID 78356（启动器 30304），数据根 `.artifact/.astrophoto`，实例 `2522d6b5-1d07-4d54-a883-e6f3d50c4f79`；`/status`、`/storage/lifecycle` 和 MCP 8765 正常。真实宿主执行了 `library_deletion_impact` + `library_remove`，确认 MCP 结果不再返回 `impact_revision`，外部原件保留。
