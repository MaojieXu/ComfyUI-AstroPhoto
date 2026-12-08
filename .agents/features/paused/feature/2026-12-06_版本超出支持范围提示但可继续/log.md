# 版本超出支持范围提示但可继续

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动 / 需用户界面验收**（feature，2026-12-06 建档）。后端三态与前端提示点已实现，本轮 2 项用例通过；界面未获用户预览。
- 目标与范围：可靠读取 ComfyUI、Frontend 与 Siril 版本，声明支持范围，超出范围只提示并继续使用；无法读取标「未验证」。范围限 `astrophoto/host/compatibility.py`、`/status` 的 `compatibility` 与侧栏/设置提示。
- 剩余与待决定：剩余为用户预览侧栏状态点与设置详情、未支持版本文案；无待用户决定项。

## 当前需求

- R1（已确认）：`supported` / `unverified` / `unsupported` 三态区分，Siril 未安装只显示 `unavailable` 且不阻断其他功能。
- R2（已确认）：支持范围只写实际验证过的版本（ComfyUI `=0.46.0`、Frontend `=1.59.6`、Siril 1.4.5），不把「未验证」说成「不兼容」。
- R3（已确认）：侧栏显示状态点，点击打开设置中的版本详情；范围外仍可继续使用。

## 方案与决策

- 版本来源为宿主 `comfyui_version`、`importlib.metadata.version("comfyui_frontend_package")` 与 Siril 探测；`astrophoto/host/compatibility.py:57-87` 汇总组件状态并给整体 `state`。
- 不可用不计入未验证：`unavailable` 组件被排除在整体判定之外（`:85`），避免 Siril 未安装把整体拉成未验证。
- 支持范围收紧为实际验证过的精确版本，属历史决定 2026-12-06；范围外提示文案只说明可能不工作。

## 验收场景

### S1：三态与整体判定（关联 R1、R2）
- 前置条件：分别模拟宿主版本等于、无法读取与高于支持范围三种情况。
- 操作与输入：调用 `/status` 读取 `compatibility`。
- 预期结果：三种情况分别为 `supported`、`unverified`、`unsupported`，组件项各自带 `detected` 与 `supported`；Siril 缺失时整体不为未验证。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/backend/test_compatibility.py` → **2 passed**；未覆盖真实宿主读取失败路径。

### S2：侧栏提示点与设置详情（关联 R3）
- 前置条件：真实宿主运行在支持范围内与范围外各一次。
- 操作与输入：观察侧栏状态点并点击打开设置详情。
- 预期结果：`supported` 不显示额外提示；`unverified` 显示 `?` 与「无法读取版本」文案；`unsupported` 显示 `!` 且说明可继续使用；详情列出三个组件与支持区间。
- 当前验证：**未执行**；前端提示点与详情仅在历史 Chromium 模拟中验证，未获用户预览。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-12-06_版本超出支持范围提示但可继续/log.md`｜建立单场景记录。
- 2026-12-06｜核对未改｜`astrophoto/host/compatibility.py:57-87`、`tests/backend/test_compatibility.py`｜核对三态聚合、Siril 不可用排除与本次运行结果。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 PRD.md R6、UI.md 第 4 节、DEV.md R6 记录拆出本场景。判为活动：后端三态已由本轮 2 项用例证明，界面待用户预览。
- 2026-12-05：用户确认三态文案、侧栏提示点加设置详情，且支持范围只写实际验证过的版本。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
