# 素材筛选支持未知值

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：按拍摄参数筛选时未知值不参与相等匹配，但可以被单独筛出。
- 当前进度：筛选函数区分「字段相等」与「字段未知」两条路径，查询参数先校验再匹配。
- 剩余工作与待决定：无。范围外：未知值对预设去重的影响见 `2026-12-05_相机预设匹配去重`。

## 当前需求

- R1（已确认，`docs/domains/assets.md:11`）：登记后未填写的拍摄参数保持未知，未知不等于任何具体值。
- R2（已确认，历史 PRD R1）：素材支持按拍摄参数筛选，筛选结果须与库内记录一致。
- R3（已确认，历史 PRD R1／`docs/domains/assets.md:55`）：筛选只读，不修改记录。

## 方案与决策

- 筛选集中在 `astrophoto/assets/catalog/queries.py:281-302` 的 `filter_listing`：`frame_type`、`master_type`、`calibration_state` 与全部拍摄参数走相等匹配，空串视为未筛选。
- 未知走独立参数 `unknown`（同文件 `:295-300`）：逗号分隔字段名，`filter` 用 `filter_state == "unknown"`，其余字段用「值为空或 `unknown`」判断。
- 相机按历史快照身份匹配（`:277-279`），因此设备改名不会让旧素材从筛选结果消失。
- 名称型筛选（设备、滤镜）经 `name_key` 归一后比较（`:291-294`），与名称唯一规则共用同一归一化。

## 验收场景

### S1：未知值不匹配但可单独筛选（关联 R1、R2）

- 前置条件：库内有一个已填全拍摄参数的素材与一个参数未知的素材。
- 操作与输入：先按具体增益筛选；再用 `unknown=gain` 与 `unknown=filter` 筛选；最后提交非法数值参数。
- 预期结果：具体增益只命中已填值素材；`unknown` 筛选只命中未知素材；非法数值在匹配前被拒绝，不产生部分结果。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_library_numeric_filters_validate_before_matching_and_support_unknown` → **passed**（定向 7 条用例同批全绿），断言校验先于匹配且未知可单独筛出。
- 未覆盖项：前端筛选弹层的未知选项与结果计数未预览；多字段组合的 `unknown` 逗号形式只在域内用例覆盖。

- 2026-12-07 复核（第七阶段 C3）：`test_library_numeric_filters_validate_before_matching_and_support_unknown` 通过（12 passed 批次），退出码 0。该用例用 `exposure=1.5`、`exposure=unknown` 与非法数值断言校验先于匹配；日志正文写的 `unknown=gain`／`unknown=filter` 参数由 `test_batch_library_routes_return_per_item_results` 覆盖，本轮未另加断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_素材筛选支持未知值/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：素材列表从只读列表扩展为可按拍摄参数筛选，未知值单独成项。
- 2026-12-06（本轮）：拆出单一场景，复跑筛选集成用例通过后按已完成归档。
