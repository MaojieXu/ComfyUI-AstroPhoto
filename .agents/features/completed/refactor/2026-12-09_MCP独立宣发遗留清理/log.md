# MCP 独立宣发遗留清理

## 当前状态
- 状态：实施完成，闭环验证完成。
- 范围：清理 MCP 曾作为独立子项目留下的环境文件、测试根与发布配置；MCP 源码和测试保留，随 Extension 交付。
- 剩余工作：无。

## 当前需求
- R1：MCP 不再独立宣发，运行时和开发环境都依赖 Extension；Extension 依赖宿主 ComfyUI。
- R2：删除 `mcp/` 下的独立虚拟环境、独立锁文件和遗留打包副本。
- R3：MCP 测试与其他扩展测试共用根 pytest 配置和同一个开发环境。
- R4：同步文档、CI 和 Feature 记录，历史归档保持原样。

## 方案与决策
- 判定依据：`docs/modules/mcp.md`、`docs/architecture.md` 已把 MCP 描述为 Extension 内置组件；`scripts/release.py` 与 `.comfyignore` 已把 `mcp/src/astrophoto_mcp/` 纳入单包发行。遗留集中在 `mcp/` 的独立项目骨架。
- 删除 `mcp/.venv/`：Python 3.13 骨架，与项目 3.12 不符。
- 删除 `mcp/uv.lock`：`requires-python = ">=3.13"` 的空独立锁。
- 删除 `mcp/pyproject.toml`：只有 pytest 配置，且 `pythonpath = [".."]` 缺少 `mcp/src`，会使 `uv run pytest mcp/tests` 把 `mcp/` 当成 rootdir 并导入失败。
- 删除 `mcp/LICENSE`：与根 `LICENSE` 完全相同，发行包不包含该副本。
- 保留 `mcp/src/astrophoto_mcp/`、`mcp/tests/`、`mcp/README.md`：源码是 Extension 运行文件，测试共用根环境。
- 根 `pyproject.toml` 的 `addopts` 增加 `-p mcp`。删除 `mcp/pyproject.toml` 后，rootdir 回到仓库根，`pythonpath` 中的 `mcp/src` 生效；`-p mcp` 使 `uv run pytest mcp/tests` 不依赖独立配置即可收集。已验证 MCP 385 passed，`tests/nodes` 与 `tests/backend` 856 passed / 57 skipped。
- 不新建独立 MCP 包、CLI、版本号或发布流程；不改变 MCP 与 Extension 的公开 HTTP 边界。
- 历史归档（paused/completed/abandoned）不重写；创建前已检索暂缓区，没有需要恢复承接的同类 Feature。

## 验收场景
### S1：环境文件与遗留配置消失（R1、R2）
- 前置：干净工作树。
- 操作：检查 `mcp/` 目录与 `rg "mcp/pyproject|PYTHONPATH: mcp/src"`。
- 预期：不存在 `.venv`、`.pytest_cache`、`uv.lock`、`pyproject.toml`、`LICENSE`；文档与 CI 无独立配置引用。
- 当前验证：已完成。`mcp/` 仅保留 `README.md`、`src/`、`tests/`；`rg "mcp/pyproject|PYTHONPATH: mcp/src|mcp/uv.lock|mcp/.venv"` 无结果。

### S2：MCP 测试共用根配置（R3）
- 前置：根 `.venv` 已同步。
- 操作：`uv run pytest mcp/tests`。
- 预期：rootdir 为仓库根，385 项通过。
- 当前验证：2026-12-09，`uv run pytest mcp/tests` → 385 passed（rootdir 为仓库根，共用根 `.venv`）。

### S3：其他测试不受共享配置影响（R3）
- 操作：`uv run pytest tests/nodes tests/backend`、`uv run pytest`。
- 预期：既有结果不变，无新增失败。
- 当前验证：2026-12-09，`uv run pytest tests/nodes tests/backend` → 856 passed / 57 skipped；`uv run pytest` → 1228 passed / 59 skipped。

### S4：发行边界不变（R4）
- 操作：`uv run python scripts/release.py check`、`uv run pytest tests/packaging`。
- 预期：Registry 构件仍包含 `mcp/src/astrophoto_mcp/`，不包含 `mcp/tests/`。
- 当前验证：2026-12-09，`uv run pytest tests/packaging` → 33 passed；原失败测试 `test_public_sources_stay_independent_of_the_processing_bundle` 已按“移除公共源码与 Siril 处理 bundle 解耦硬标准”的决定删除。`uv run python scripts/release.py check` 通过（0.0.1）；`uv lock --check` 通过；Ruff `All checks passed`。

## 影响文件
- 2026-12-09｜删除｜`mcp/.venv/`、`mcp/.pytest_cache/`、`mcp/**/__pycache__/`｜独立 Python 3.13 环境与本地缓存。
- 2026-12-09｜删除｜`mcp/pyproject.toml`、`mcp/uv.lock`、`mcp/LICENSE`｜独立测试根、独立锁与重复许可证副本。
- 2026-12-09｜修改｜`pyproject.toml`｜`addopts` 增加 `-p mcp`。
- 2026-12-09｜修改｜`AGENTS.md`、`docs/development.md`、`.github/workflows/ci.yml`、`mcp/README.md`｜统一为 `uv run pytest mcp/tests`，删除独立配置与 `PYTHONPATH` 说明。

## 关键变化
- 2026-12-09：完成验证。MCP 测试 385 passed；全量 1228 passed / 59 skipped。
- 2026-12-09：按新决定删除 `tests/packaging/test_contents.py` 中公共前端/后端与 Siril 处理 bundle 解耦的硬标准测试；该约束源于早期 Siril 耦合过重的阶段，现已不需要。删除后全量测试无失败。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/refactor/2026-12-09_MCP独立宣发遗留清理` → `completed/refactor/2026-12-09_MCP独立宣发遗留清理`。归档前状态：实施完成，闭环验证完成，无剩余工作。。
- 目标与当前方向：清理 MCP 曾作为独立子项目留下的环境文件、测试根与发布配置，使 MCP 源码和测试随 Extension 交付；与当前单一发行边界一致。
- 已完成与证据：实施与闭环验证已在本日志「关键变化」中登记；MCP 源码与测试保留在 `mcp/`，随 Extension 交付。
- 未完成与已知问题：无。
- 未执行验证：无未执行项；真实宿主与发行验证按本日志记录执行完毕。
- 承接：无需承接。
