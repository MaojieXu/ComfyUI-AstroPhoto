# 业务包自持 HTTP 路由声明

## 当前状态

- 状态：已完成（`completed` / `refactor`，2026-12-06 单场景建档归档）。
- 目标：素材库与设备库的每个业务包自持路由声明，由一个聚合点按顺序注册，不再保留集中式处理器入口。
- 当前进度：声明类型、聚合点与各包 `routes()` 齐备，打包门禁本轮通过。
- 剩余工作与待决定：无。范围外：重叠路径顺序见 `2026-12-01_项目与分类重叠路由顺序`，清单与参考页见 `2026-12-01_HTTP清单与参考页由声明生成`。

## 当前需求

- R1（已确认，历史 PRD R1）：各业务模块的有序声明同时用于实际注册与参考文档生成；边界解析路径、查询、JSON 与响应，保留授权、大小上限、原始字节流与错误回执。
- R2（已确认，历史 DEV 决策 2）：公共的注册、授权、解析、错误与清单适配集中，业务能力随业务包走。

## 方案与决策

- 声明是具名类型 `RouteSpec`（`astrophoto/api/contract.py:89-106`），`typed` 与 `group` 由声明给出；聚合时遇到非 `RouteSpec` 且非原生元组的对象直接抛 `TypeError`。
- 唯一聚合点 `route_specs`（`astrophoto/api/routes.py:35-62`）按固定顺序拼接：状态、内置 MCP、存储、导入、FITS、预览、Siril 处理包、设备、组合、直传、素材库、项目、分类、画布。
- 各业务包导出 `routes()`：`astrophoto/assets/{imports,direct_imports,library,catalog,projects}/routes.py` 与 `astrophoto/equipment/{devices,trains}/routes.py`；存储自持 `astrophoto/storage/routes.py`。
- Siril 声明只在处理包存在时并入，宿主未加载该包时不产生该组路由（`astrophoto/api/routes.py:53-55`）。

## 验收场景

### S1：注册集合来自各业务包声明（关联 R1、R2）

- 前置条件：仓库根与独立 uv 环境，未启动 ComfyUI 宿主。
- 操作与输入：读取聚合点与各包 `routes()`，运行注册一致性、清单快照与分层门禁。
- 预期结果：每个业务包导出 `RouteSpec` 集合，聚合点内无集中式处理器定义，机器清单与实际注册逐条一致。
- 当前验证：本轮运行 `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` → **11 passed**（含 `test_registered_http_definitions_match_inventory`、`test_registered_library_handlers_have_no_database_dependency`、`test_business_modules_are_independent_of_aiohttp`）。
- 2026-12-07 复核：同一命令重跑 → 11 passed，exit 0；`RouteSpec` 仍在 `astrophoto/api/contract.py:89`，聚合点 `route_specs` 在 `astrophoto/api/routes.py:35`，Siril 声明并入在 `:54`，项目先于分类在 `:60-61`。
- 未覆盖项：Siril 组路由只在清单声明的有无组合上断言，未启动真实宿主加载处理包。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-01_业务包自持HTTP路由声明/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜声明与门禁都在源码内，无单属附件。

## 关键变化

- 2026-12-01（历史）：横向分层重构落地，集中式 `astrophoto/api/{assets,catalog,direct_import,equipment,library}.py` 处理器退役。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的 S1 拆出单一场景，复跑打包门禁 11 条通过，按已完成归档；聚合日志留待主 Agent 决定去留。
- 2026-12-07：第七阶段复核保留 completed，重跑 11 passed，声明、聚合点与顺序行号未变。
