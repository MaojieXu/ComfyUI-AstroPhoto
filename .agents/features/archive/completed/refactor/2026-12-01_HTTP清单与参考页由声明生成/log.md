# HTTP 清单与参考页由声明生成

## 当前状态

- 状态：已完成（`completed` / `refactor`，2026-12-06 单场景建档归档）。
- 目标：机器可读清单与参考页由实际注册声明生成，不允许手写漂移。
- 当前进度：提取脚本、渲染脚本、快照与比对用例齐备，本轮通过。
- 剩余工作与待决定：无。范围外：声明归属见 `2026-12-01_业务包自持HTTP路由声明`；成功路径覆盖见 `2026-12-01_HTTP成功路径覆盖门禁`。

## 当前需求

- R1（已确认，历史 PRD R1）：各业务模块的有序声明用于实际注册并生成参考文档，两项产物必须与注册一致。
- R2（已确认，历史 DEV 决策 7）：核对有无 Siril 两种组合，未注册的路由组不得出现在清单中。

## 方案与决策

- 提取输出去向唯一：`scripts/api_inventory.py:117` 的 `main()` 写 `docs/api/inventory.json`；渲染 `scripts/render_api_reference.py` 的 `render_http` 与 MCP 分类页渲染输出到 `--output` 指定的目录（默认 `build/api-reference/`），生成页不检入 `docs/`。
- 校验放在打包用例里而不是脚本里：`tests/packaging/test_api_inventory.py:15` 比对注册与清单，`:20` 断言 Siril 路由组只在注册时出现，`:114` 断言渲染页覆盖全部条目，`:138` 断言重复生成字节稳定且生成页不检入 `docs/`。
- 参考页只做导航与清单展示，操作语义另由契约页承载，避免两处描述同一行为。

## 验收场景

### S1：生成产物与实际注册一致（关联 R1、R2）

- 前置条件：仓库根与独立 uv 环境；已安装宿主依赖，未启动宿主。
- 操作与输入：运行清单一致性与渲染新鲜度用例，并比对有无 Siril 处理包的两种组合。
- 预期结果：清单条目与实际注册逐条一致，参考页包含全部清单条目，任一手写改动都会让用例失败。
- 当前验证：本轮运行 `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` → **11 passed**，其中 `test_registered_http_definitions_match_inventory`、`test_siril_bundle_routes_are_listed_only_when_registered`、`test_rendered_reference_contains_every_inventory_entry`、`test_rendered_reference_is_stable_and_stays_out_of_docs` 覆盖本场景。
- 2026-12-07 复核：`uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py -p no:cacheprovider` → 11 passed，exit 0。渲染新鲜度用例已在第六阶段文档精简中改名：原 `test_rendered_reference_is_up_to_date` 现为 `test_rendered_reference_is_stable_and_stays_out_of_docs`（`:138`），因为生成页改为按需输出、不再检入 `docs/`。清单仍为 `docs/api/inventory.json`且与注册同步。
- 未覆盖项：真实宿主加载处理包后重新提取的组合未运行（宿主验收属另一场景）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-01_HTTP清单与参考页由声明生成/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜脚本、快照与用例均在仓库内，无单属附件。

## 关键变化

- 2026-12-01（历史）：清单与参考页改为生成产物，最初归档计数为素材库 47 + 设备库 14。
- 2026-12-05（历史）：路由扩至 86 条，五组成员重新分组，清单随之扩大。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的决策 7 与 S1 拆出单一场景，复跑打包用例 11 条通过，按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，重跑 11 passed；更正渲染目标（按需输出到 `--output`，不检入 `docs/`）与渲染新鲜度用例的现行名称。
