# 旧预览路由不再注册

## 当前状态

- 状态：已完成（completed／refactor）。`POST /previews/autostretch` 不再注册，通用预览路由保留。
- 目标：旧客户端专用适配路由不进入 v1 契约，清单与文档不收录。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（已确认，D2／D4，来源 2026-11-25-06-v1-legacy-remediation 的 F-chat1-006）：删除旧预览路由与默认命令分支，`start_preview` 必须从 command_id 解析命令。
- R2（已确认，FR-chat1-001 AC-01）：仓库中不存在为旧接口保留的适配器或双轨实现。

## 方案与决策

- 通用路由 `/previews/siril/{command_id}` 是现行契约；旧路由没有 command_id，等同默认 AutoStretch 的兼容分支，删除。
- 不得为让断言得到 404 而重新注册旧路径：真实宿主对未知 POST 返回 405，测试环境给 404，差异属宿主路由行为。
- 生成物随源码刷新，`docs/api/inventory.json` 与路由页不再收录该路径。

## 验收场景

### S1：旧预览路由返回不存在

- 前置条件：宿主应用启动，可信本机来源。
- 操作与输入：运行 `tests/integration/test_siril_api.py::test_scientific_api_access_source_and_cache`。
- 预期结果：`POST /previews/autostretch` 返回 404；通用预览路由在 Siril 不可用时返回可识别错误而不是 404 分支重注册。
- 当前验证：本轮实际运行，1 passed。未覆盖项：真实宿主返回码形状（历史 RUN-chat2-002 记 405）。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -v tests/integration/test_siril_api.py -p no:cacheprovider` 退出码 0，3 passed / 1 skipped，本用例 PASSED，断言 `POST /astrophoto/v1/previews/autostretch` 返回 404。清单侧核对：`docs/api/inventory.json` 内 `previews/autostretch` 命中 0，现行预览路由只列 `/previews/jobs/*`、`/previews/nodes/{node_type}`、`/previews/settings`、`/previews/siril/{command_id}`；`tests/packaging/test_api_inventory.py` 7 passed 支撑清单与注册一致。未覆盖项不变：真实宿主对未知 POST 的返回码本轮未启动宿主核对。

## 影响文件

- 2026-11-25｜修改｜`extension/siril/routes.py`、`tests/integration/test_siril_api.py`、`docs/domains/siril.md`、`docs/api/inventory.json`、`docs/api/http/routes.md`｜删除旧路由与默认命令。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_旧预览路由不再注册/log.md`｜承接 F-chat1-006 与 TC-chat1-004。

## 关键变化

- 2026-11-25：旧路由登记为旧客户端适配器，删除后清单与文档同步。
- 2026-11-25：真实宿主复验确认 405 差异，明确不重注册。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮接口用例断言 404 通过。
