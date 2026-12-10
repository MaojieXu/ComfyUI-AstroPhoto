# Siril 发布剥离

## 当前状态
- 状态：已放弃（2026-12-09）。按用户决定不再剥离 Siril，直接整理并发布完整扩展。
- 范围：原计划从发布分支剥离 `extension/siril/`；装配、发行清单和打包测试的剥离改动已回滚。
- 剩余工作：无；发布按现有 `scripts/release.py` 和 `release.yml` 执行。

## 当前需求
- R1：素材库首发 Registry 包不包含 `extension/siril/` 代码与节点，宿主不装配 `SirilBundle`。
- R2：保留素材库、设备、项目、画布、任务、MCP 等非 Siril 能力；MCP 画布管理和节点调参不改动。
- R3：`main` 分支的 Siril 实现不被破坏；剥离只作用于 `release/library`。
- R4：发行清单与打包测试同步；Siril 文档和 `astrophoto/` 中的 Siril 字段本次不改。

## 方案与决策
- 采用**发行剥离 + 运行时不装配**：分支保留 `extension/siril/` 源码，Registry ZIP 不包含它，宿主也不装配 `SirilBundle`。扫描看包内容，包内无 Siril 即可避免子进程命中。
- 剥离点：
  1. `__init__.py`：不导入、不装配 `SirilBundle`，`comfy_entrypoint()` 返回 `AstroPhotoExtension(extensions=())`。
  2. `.comfyignore`：移除 `extension/siril/` 的保留规则，使整个目录被 `extension/*` 排除。
  3. `scripts/release.py`：`required` 删除全部 `extension/siril/*`；Registry 校验只允许 `extension/core/`。
  4. `tests/packaging/test_contents.py`：移除 Siril 期望与导入，改为断言包内不出现 `extension/siril/`，并把 Siril 文件作为泄漏用例。
- 明确不改：`docs/` 中的 Siril 文档、MCP 的 `canvas_*`/节点调参工具、`astrophoto/system/` 的 `siril_*` 字段、`astrophoto/storage/locations.py` 的输出映射。`astrophoto/host/compatibility.py` 在 bundle 为空时会自然报告 Siril 不可用。
- 已放弃：按用户 2026-12-09 决定，不执行上述剥离，直接发布完整扩展。
- 已检索 `.agents/features/paused` 与 `completed`：相关记录是 Siril 功能验证、节点缓存、节点接口迁移，没有同类发布剥离 Feature。

## 验收场景
### S1：首发包不含 Siril（R1）
- 操作：`uv run python scripts/release.py registry`，检查 ZIP；`uv run pytest tests/packaging`。
- 预期：ZIP 中没有 `extension/siril/`；`extension/siril/*` 作为泄漏内容会被 `check_registry` 拒绝。
- 当前验证：实施后执行。

### S2：宿主只注册核心节点（R2）
- 操作：启动本地宿主，打开 AstroPhoto 面板，检查节点列表与侧栏。
- 预期：素材库、设备、项目、画布、任务正常；节点列表无 Siril 节点；MCP 状态正常。
- 当前验证：未执行。

### S3：素材库测试通过（R2）
- 操作：`uv run pytest tests/nodes tests/backend tests/integration -m "not host"`、`uv run pytest mcp/tests`。
- 预期：非 Siril 用例通过；Siril 测试仍在仓库可运行，但不进入发行包。
- 当前验证：未执行。

### S4：发行与文档检查通过（R4）
- 操作：`uv run python scripts/release.py check`、`uv run pytest tests/packaging`、文档导航测试。
- 预期：清单、依赖、文档入口一致。
- 当前验证：未执行。

### S5：`main` 不受影响（R3）
- 操作：对比 `main` 与发布分支的差异。
- 预期：剥离改动只在 `release/library`；`main` 的 Siril 实现完整。
- 当前验证：未执行。

## 影响文件
- 装配：`__init__.py`。
- 发行：`.comfyignore`、`scripts/release.py`、`tests/packaging/test_contents.py`。
- 不改动：`extension/siril/` 源码、`docs/`、`mcp/`、`astrophoto/` 中的 Siril 字段。

## 关键变化
- 2026-12-09：创建 Feature。确认在 `release/library` 分支剥离 Siril 以发布素材库首发；`main` 保留完整实现。
- 2026-12-09：范围曾扩到 MCP 画布管理与节点调参，按用户决定回归到仅 Siril。
- 2026-12-09：确认只剥离 `extension/siril/` 核心代码；文档、MCP、核心字段不动。
- 2026-12-09：用户决定放弃剥离，直接整理并发布完整扩展。已恢复 `extension/siril/` 装配与发行规则；保留 `scripts/release.py` 直接运行的 `sys.path` 修复和打包测试的共享构件优化。
