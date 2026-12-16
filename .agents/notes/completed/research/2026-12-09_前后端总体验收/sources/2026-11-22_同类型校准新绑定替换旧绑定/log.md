# 同类型校准新绑定替换旧绑定

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动，未验证。
- 范围：确认提交时的同类型替换与令牌复核（含批量入口）。预检列出旧主帧已拆出为 `2026-11-22_校准绑定预检列出被替换主帧`（2026-12-07）。
- 当前进度：写入层有同类型替换动作（`astrophoto/assets/catalog/writes.py:84-92`），业务层在存在旧主帧时先报冲突；批量部分失败与提交期复核有本轮运行证据；替换成功与令牌失配仍无用例。
- 剩余工作与待决定：补用例覆盖「确认成功后旧绑定移除、新绑定生效」与「旧令牌返回 `REVISION_CONFLICT`」；确认「有旧主帧即报冲突」是否为预期。口径见 `docs/modules/assets.md:37`。

## 当前需求

- R1（已确认，`docs/modules/assets.md:37`，原 `docs/domains/assets.md:37`）：同类型新绑定替换旧绑定；提交时重新核对确认令牌。
- R2（已确认，历史 PRD FR-04 / AC-04 / D-03）：绑定只记录关系，校准处理由用户另行发起；差异不阻止绑定，见 `archive/completed/feature/2026-11-22_校准绑定比较与差异提示/log.md`。
- R3（已确认）：绑定以主帧为粒度分类型保存，一个子帧组在同一类型下只有一个当前主帧。

## 方案与决策

- 替换判定落在绑定时：`finish_bindings` 先查 `unbound_ids`，再取每个候选的比较结果，任一比较带 `previous_master_id` 就报 `REVISION_CONFLICT`（`astrophoto/assets/catalog/service.py:336-349`）。
- 因此现行效果是「必须先解绑再绑定」而非静默覆盖，与 R1 的「复核令牌」同语义，但缺显式解绑路径的用例。
- 绑定写在嵌套事务内，失败只回滚绑定、不撤销已完成的导入（`:341-349`）；差异与非差异共用同一比较函数，替换判定不改变「差异只提示」的口径。

## 验收场景

### S1：确认后替换生效与令牌失配（关联 R1、R3）

- 前置条件：子帧组 Light 组已绑定一个 Dark 主帧，库中另有第二个可用 Dark 主帧，用户已看过预检；另备一份旧预检回执；批量入口同前置。
- 操作与输入：用确认令牌提交绑定并读取校准关系；再用旧令牌提交一次；另在期间修改子帧组类型后提交；并对第二个 Dark 提交批量绑定、重放旧令牌。
- 预期结果：旧绑定移除、新主帧生效、历史快照保留且同类型只有一个当前主帧；旧令牌返回 `REVISION_CONFLICT`；类型变化导致不兼容时解除旧绑定；批量入口的替换判定与单组入口一致，不静默覆盖。
- 当前验证：部分运行证据。2026-12-06 实跑 `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` → **19 passed**，2026-12-07 同批重跑仍 **19 passed**；其中 `test_replacement_batch_partial_failure_and_unbind`、`test_confirmation_detects_intervening_binding_and_batch_partial_failure` 覆盖批量部分失败与提交期复核；类型变更解绑有现成用例 `tests/integration/test_photography_library.py::test_changing_collection_type_detaches_incompatible_calibration`（本轮未运行）。现行实现因 `previous_master_id` 直接报 `REVISION_CONFLICT`，替换成功路径在现实现下不可达，需先确认是否为预期。
- 未覆盖项：替换成功、令牌失配、显式解绑三条路径仍无用例；上述 19 passed 只覆盖批量与提交期复核，不代表这三条路径通过。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-22_同类型校准新绑定替换旧绑定/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。
- 2026-12-06｜追加｜`.agents/features/paused/feature/2026-11-22_同类型校准新绑定替换旧绑定/log.md`｜补 S3 运行证据（SC-L12-32 并入，未新建目录）。
- 2026-12-07｜修改｜`.agents/features/paused/feature/2026-11-22_同类型校准新绑定替换旧绑定/log.md`｜原 S1（预检回执）迁出为 `2026-11-22_校准绑定预检列出被替换主帧`；原 S3 的运行证据并入本场景，需求由 R1–R3 改为确认提交口径的 R1–R3。
- 2026-12-07｜新增｜`.agents/features/paused/feature/2026-11-22_校准绑定预检列出被替换主帧/log.md`｜原 S1 场景建档。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-22（历史）：TC-115 把同类型替换与令牌复核写成 Partial 子断言，未落自动化。
- 2026-12-06（本轮）：拆出单一场景；静态阅读发现替换被实现为「有旧绑定即报冲突」，与本场景预期存在张力，状态定为未验证。
- 2026-12-06：补录批量入口运行证据（SC-L12-32），确认写入层有同类型替换动作、业务层先报冲突，「静默替换」不可达。
- 2026-12-07：按场景粒度把预检回执拆为独立 Feature；批量入口证据属同一「确认提交」操作，与原 S3 自述「同一场景」一致，留在本日志，不另建目录。
