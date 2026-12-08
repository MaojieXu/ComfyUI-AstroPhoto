# 发行物可加载验收

## 当前状态

- 状态：活动，未验证（`active` / `refactor`，2026-12-06 建档）。
- 目标：按冻结依赖构建的 Registry ZIP、MCP wheel 与源码包，清单与隔离安装都能通过，安装后能加载扩展。
- 当前进度：构建链在 `scripts/release.py` 内（版本校验、`registry_files` 清单、`build_registry`），打包用例覆盖内容与版本；本轮未构建、未隔离安装。
- 剩余工作与待决定：在干净环境按当前形态重跑一次构建 + 隔离安装；wheel 形态的验收前提已变（stdio 独立包已被内置 HTTP 单包取代），旧证据不可沿用。

## 当前需求

- R1（已确认，历史 PRD R4）：打包、隔离安装与新版本加载必须可复核，发行构件清单与实际内容一致。
- R2（已确认，现行实现）：发行由 `scripts/release.py` 统一构建 ZIP 与 wheel，版本号以 `pyproject.toml` 与 `metadata()` 为源。
- R3（已确认，2026-12-05 变化）：MCP 改为宿主内置 HTTP 单包，不再有独立 stdio 包，发行验收不得再以 stdio 握手为判据。

## 方案与决策

- 构件清单由 `scripts/release.py:59-73` 的 `registry_files` / `check_registry` 生成与校验，打包用例 `tests/packaging/test_contents.py`、`test_versions.py` 断言内容与版本一致。
- 隔离安装验证放在打包流程末端，用独立虚拟环境安装 wheel 后导入扩展入口，避免宿主环境掩盖缺依赖。
- 形态变化后的判断口径：只验证「安装后能加载并注册路由」，不再验证 stdio 独立服务；旧记录的 200/29/44 文件数是历史规模，不作为当前断言。

## 验收场景

### S1：构件清单与隔离安装通过（关联 R1、R2、R3）

- 前置条件：冻结依赖（`uv sync --frozen` 已同步）、干净临时目录、无宿主进程。
- 操作与输入：运行 `uv run python scripts/release.py` 构建 Registry ZIP 与 wheel，再在独立虚拟环境安装并导入扩展入口。
- 预期结果：构件清单与仓库内容一致，隔离安装无缺依赖，导入扩展后节点与路由注册成功。
- 当前验证：**未运行**。本阶段禁止构建与安装（与发行/存储 lane 相邻），本轮只静态核对 `scripts/release.py` 的入口与打包用例存在。
- 未覆盖项：真实宿主加载发行构件；三平台（Windows/Linux/macOS）差异；宿主 `comfy-cli` 依赖的可用性。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-12-01_发行物可加载验收/log.md`｜本场景建档。
- 2026-12-06｜未搬｜`archive/2026-12-01-01-library-equipment-http/TEST.md`｜其发行段记录的旧文件数与 stdio 握手仅作历史参照，源文件去留由主 Agent 决定。

## 关键变化

- 2026-12-01（历史）：Registry ZIP 200 文件、MCP wheel 29 文件、源码包 44 文件与隔离安装 stdio 握手通过。
- 2026-12-05（历史）：MCP 改为内置 HTTP 单包，stdio 形态前提消失。
- 2026-12-06（本轮）：拆出单一场景建档，因本轮不构建不安装，状态记为未验证；与发行 lane 存在职责重叠，需主 Agent 确认归属。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
