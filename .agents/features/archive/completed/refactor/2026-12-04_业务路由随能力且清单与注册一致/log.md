# 业务路由随能力且清单与注册一致

## 当前状态

- 状态：已完成并归档（2026-12-06 判定）。
- 目标：业务专属 HTTP 路由及其 Pydantic 请求、响应模型跟随各自能力目录；注册、授权、解析与错误映射集中；可从统一清单核对实际注册的接口。
- 判定依据：本轮实跑清单门禁 11 项通过，断言声明、Schema 引用与渲染参考页均与实际注册一致。
- 剩余工作：无（本场景范围内）。
- 未覆盖：真实宿主进程内的 aiohttp 注册表未比对；`docs/api/inventory.json` 是仓库快照，只能由 `test_registered_http_definitions_match_inventory` 证明与当前进程内注册一致。

## 当前需求

- R1（已确认方向，2026-12-04 架构重设计 R1）：业务接口随能力，公共 HTTP 层统一注册、授权、解析与错误封装；维护者可从统一清单核对已注册接口。
- R2（已确认，2026-12-04 DEV）：能力专属字段错误由能力表达，公共契约保持可被其他能力复用。

## 方案与决策

- `astrophoto/api/routes.py:35` 的 `route_specs(runtime)` 汇总各能力声明，`astrophoto/api/routes.py:77` 的 `register_routes()` 统一挂 `/astrophoto/v1` 并检查方法与路径冲突。
- `astrophoto/api/contract.py:89` 的 `RouteSpec` 承载方法、路径、状态码、模型与访问策略；能力目录各自维护 `routes.py`、`schemas.py`。
- 清单由 `scripts/api_inventory.py` 从实际注册提取，产物为 `docs/api/inventory.json`；`tests/packaging/test_api_inventory.py` 校验声明、Schema 引用与渲染页同步。
- 上述决定来自 2026-12-04 历史记录，本轮按现行源码复核。

## 验收场景

### S1：清单条目与实际注册一致（关联 R1）

- 前置条件：仓库根与独立 uv 环境；Siril Bundle 注册完整路由表。
- 操作与输入：运行清单门禁，比较 `route_specs()` 汇总结果与 `docs/api/inventory.json` 的条目、模型引用和渲染参考页。
- 预期结果：每条声明的方法、路径、状态码与模型都能在清单中找到，无多余或缺失条目；渲染参考页与实际清单同步。
- 当前验证：通过。本轮 `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` → **11 passed**；本场景由 `test_registered_http_definitions_match_inventory`、`test_http_schema_coverage_and_references`、`test_rendered_reference_is_up_to_date` 覆盖。
- 2026-12-07 复核：同一命令重跑 → 11 passed，exit 0；同一场景的渲染比对现由 `test_rendered_reference_contains_every_inventory_entry`（`:114`）与 `test_rendered_reference_is_stable_and_stays_out_of_docs`（`:138`）承担（原 `test_rendered_reference_is_up_to_date` 已在第六阶段改名）。清单与当前注册一致，但仍是仓库快照，不是运行中宿主。
- 未覆盖项：真实宿主进程内注册表；运行中新增路由后的清单再生成。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-04_业务路由随能力且清单与注册一致/log.md`｜单场景归档记录。
- 2026-12-04（历史）｜新增｜`astrophoto/api/routes.py`、`astrophoto/api/contract.py` 与各能力 `routes.py`｜路由随能力、注册集中于公共层。

## 关键变化

- 2026-12-04：架构重设计确认业务接口随能力、公共治理集中（历史决定）。
- 2026-12-06：从合并记录 `2026-12-04_架构重设计与后端分层` 拆出本单场景；本轮实跑清单门禁通过，判为已完成。
- 2026-12-07：第七阶段复核保留 completed，重跑 11 passed；把“`inventory.json` 是 2026-12-06 00:10 快照”改写为“仓库快照、由清单门禁证明与进程内注册一致”，并补渲染用例的现行名称。
