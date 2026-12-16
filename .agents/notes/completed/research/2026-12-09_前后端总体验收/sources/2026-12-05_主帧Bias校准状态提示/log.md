# 主帧 Bias 校准状态提示

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动、待验收（2026-12-07 自 `archive/completed/feature/` 移回；实现存在，三值提示的多数分支缺用例断言）。
- 目标：绑定集合里出现 Bias 主帧时，按主帧的三值 Bias 校准状态给出可执行提示，不把它当作已判定结论。
- 当前进度：提示由候选查询统一生成，三值状态与两种提示文案齐备。
- 剩余工作与待决定：补 `check_bias_exposure`（Bias 主帧自身提示）、`bias_calibration_unknown`（未知）与“未校准不提示”三条分支的断言；前端提示文案未预览。范围外：差异比较本身见 `2026-11-22_校准绑定比较与差异提示`。

## 当前需求

- R1（已确认，`docs/domains/assets.md:51-53`）：「绑定 Bias 主帧时预检提示核对 Bias 曝光；绑定集合同时含 Bias 主帧与其他主帧时，其他主帧声明已校准 Bias 会提示可能重复扣除，声明未知会提示无法判断，未校准则不提示。」
- R2（已确认，同段）：主帧的 Bias 校准状态取已校准、未校准、未知三值，默认为未知。
- R3（已确认）：提示只影响用户判断，不阻止绑定。

## 方案与决策

- 提示集中在 `astrophoto/assets/catalog/queries.py:141-155` 的 `calibration_warnings`：Bias 主帧自带 `check_bias_exposure`；其他主帧只在集合含 Bias 时才产生提示。
- 三值映射：`calibrated` → `possible_duplicate_bias`，`unknown` → `bias_calibration_unknown`，`uncalibrated` 不产生提示；结果去重并排序，避免同一回执出现重复条目。
- 候选回执同时给出 `bias_exposure_seconds`（`:135`），让「核对曝光」有可读数值。
- 提示与比较结果并列返回，比较状态仍由 `comparison` 决定，二者互不改写。

## 验收场景

### S1：Bias 状态三值与重复扣除提示（关联 R1、R2、R3）

- 前置条件：一个 Light 子帧组、一个 Bias 主帧、一个声明已校准 Bias 的 Dark 主帧，另有声明未知的同类主帧。
- 操作与输入：查询 Light 组的校准候选并选中 Bias 主帧；再查看 Dark 主帧的候选回执。
- 预期结果：Bias 候选带 `check_bias_exposure`；Dark 候选带 `possible_duplicate_bias`；声明未知的候选带 `bias_calibration_unknown`；未声明的不带提示；绑定本身不被阻止。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` → **19 passed**，其中 `tests/backend/test_calibration_candidates.py:44` 断言 `possible_duplicate_bias`，`tests/backend/test_calibration_rules.py:74` 在同一路径上核对候选回执。
- 未覆盖项：`bias_calibration_unknown` 与「未校准不提示」两个分支没有单条专项断言；前端提示文案未预览。

- 2026-12-07 复核（第七阶段 C3）：`tests/backend/test_calibration_rules.py`（4 passed，`:74` 断言 `possible_duplicate_bias`）与 `tests/backend/test_calibration_candidates.py`（19 passed 批次内，`:44` 断言 `possible_duplicate_bias`）通过，退出码 0。只读探针调用 `calibration_warnings` 复核实现：Bias 主帧 → `check_bias_exposure`，集合含 Bias 时的已校准主帧 → `possible_duplicate_bias`，未知 → `bias_calibration_unknown`，未校准 → 无提示，行为与 R1 一致。缺断言的分支见当前状态。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-05_主帧Bias校准状态提示/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜提示规则与用例都在源码内，无单属附件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-12-05_主帧Bias校准状态提示/log.md` → `.agents/features/2026-12-05_主帧Bias校准状态提示/log.md`｜completed 复核不通过，移回活动待补断言。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-05（历史）：Bias 校准状态改为三值，并把重复扣除风险显式化为回执提示。
- 2026-12-06（本轮）：拆出单一场景，复跑候选与规则用例通过后按已完成归档。
- 2026-12-07：第七阶段复核判定不能保留 completed：`possible_duplicate_bias` 有断言，`check_bias_exposure`、`bias_calibration_unknown` 与“未校准不提示”无断言；只读探针确认当前实现行为正确，缺的是用例覆盖与前端文案验收。移回活动（待验收）。
