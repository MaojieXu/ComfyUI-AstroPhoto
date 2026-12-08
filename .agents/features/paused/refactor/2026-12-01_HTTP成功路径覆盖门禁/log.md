# HTTP 成功路径覆盖门禁

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动，失败（`active` / `bugfix`，2026-12-06 建档）。门禁在当前版本自身为红。
- 目标：按实际注册声明核对五组业务路由，任一目标路由没有被通过用例观测到就令 pytest 非零退出。
- 当前进度：机制按设计工作（缺失即失败），但 86 条中有 8 条没有任何 HTTP 层成功观测，CI 同款命令 `exit=1`。
- 剩余工作与待决定：补这 8 条的 HTTP 层用例，或收窄 `LIBRARY_GROUPS` 口径。两种做法影响不同（前者补覆盖，后者降低门禁承诺），需用户或主 Agent 决定。

## 当前需求

- R1（已确认，历史 DEV 决策 8）：成功路径覆盖由观察器按实际注册声明核对，同一路径的测试替身不计入。
- R2（已确认，`docs/development/testing.md` 与 CI）：非宿主集成步骤加载观察器，缺覆盖即失败，逐版本上传 JSON。
- R3（候选，待决定）：若保留门禁口径，则 8 条缺失必须补齐用例；若收窄分组，则门禁承诺相应下降。

## 方案与决策

- 观察器是可选插件（`tests/library_http_report.py:15-27`）：只在响应匹配「注册声明 + 声明方法 + 声明状态 + 规范路径」时计入，替身与重定向不计。
- 分组固定为 assets、direct-import、library、catalog、equipment（`:17`）；`pytest_sessionfinish`（`:62-81`）以 `docs/api/inventory.json` 为清单逐条求差，缺失且当前退出码为 0 时改为 `TESTS_FAILED`。
- 插件只在传入 `--library-http-report` 时注册（`pytest_configure`），因此不带该参数跑同一批用例不会失败；这正是该失败容易被漏掉的原因。
- 本阶段调查另用单文件 `tests/integration/test_status_api.py` 跑同一插件得到 0/86 且 `exit=1`，证明「缺覆盖即失败」的机制本身有效（该次为调查期实跑，本次未复跑）。

## 验收场景

### S1：CI 同款命令下 86 条全部被观测（关联 R1、R2）

- 前置条件：仓库根、独立 uv 环境、无运行中的 ComfyUI 宿主。
- 操作与输入：`uv run pytest -q tests/integration -m "not host" -p tests.library_http_report --library-http-report <临时目录>/report.json`。
- 预期结果：用例全通过且覆盖率 86/86，进程 `exit=0`。
- 当前验证：本轮实跑 → **314 passed / 1 skipped / 1 deselected，覆盖率 78/86，`EXIT=1`**（3 分 06 秒）。缺失 8 条：`POST /library/batch-apply-preset`、`POST /catalog/calibration-candidates`、`POST /equipment/by-name/archive`、`GET|POST /equipment/{id}/presets`、`DELETE /equipment/{id}/presets/{preset_id}`、`GET /equipment/{id}/presets/{preset_id}/deletion-impact`、`POST /optical-trains/by-name/archive`。**场景未通过**。
- 未覆盖项：真实宿主下的同一核对；修复后需重跑本条命令。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-01_HTTP成功路径覆盖门禁/log.md`｜本场景建档。
- 2026-12-06｜未搬｜`docs/api/inventory.json`｜清单是门禁输入，不改动；观察器 JSON 写到仓库外临时目录，未在仓库内新增文件。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-01（历史）：观察器与 CI 步骤建立，归档时按 61 条计覆盖。
- 2026-12-05（历史）：路由扩至 86 条，分组扩大，但新增路由未同步补 HTTP 层用例。
- 2026-12-06（本轮）：复跑确认当前版本 78/86、`exit=1`，与「已固化并扩大范围」的旧记录相反；改为活动 bugfix，并把聚合归档日志 `2026-12-01_素材设备HTTP分层` 的决策 8 记作需更正项。
