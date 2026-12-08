# 设置文件预览与软件缺省语义

## 当前状态
- 状态：活动，未实现（2026-12-06 建档）。偏差仍在：`settings.json` 的 `preview` 与 `software` 缺省是初始化契约的一部分，`docs` 未声明。
- 目标：让读者知道首建 settings 不写这两个键是设计，而不是遗漏；缺省值语义与实现一致。
- 当前进度：实现与文档两侧已核对；来源为归档 `2026-11-27-01-contract-governance` 的治理编号 P-22 及第四阶段 `report-04-closeout-contract.md` §3.2。
- 剩余工作：在 storage 或 architecture 页补一句缺省语义（需 docs 写入授权）；实现不改。
- 待决定事项：无。处理层已定为文档。

## 当前需求
- R1（已确认）：P-22 主张「settings 的缺省字段是当前初始化契约，须在文档声明」，缺省不得被描述为旧版兼容。
- R2（已确认）：不改实现，首建文件继续只写 `schema_version`、`revision`、`workspace`、`cache`。
- R3（已确认）：不新增配置键，也不为缺省写迁移路径。

## 方案与决策
- 实现证据【码】：`astrophoto/storage/initializer.py:170-183` 首建 settings 只写四个键；`astrophoto/storage/config.py:71-88` 由 pydantic 默认提供 `preview.canvas`（取 `DEFAULT_CANVAS_PREVIEW`）与空 `software`；`astrophoto/core/config.py:16,89-90` 提供默认画布尺寸与读取；`extension/siril/software.py:24-27,40,63` 以 `software.get(..., True)` 读取 Siril 开关。
- 文档证据【码】：`docs/domains/storage.md:122` 的 settings.json 键表只列四个键；`grep "software" docs/domains/storage.md` 与 `docs/architecture/ownership.md` 均未说明缺省语义。
- 决策：只补一句「缺省键由实现默认提供，属于初始化契约，不是历史兼容」，不改实现与 Schema。

## 验收场景
### S1：文档声明缺省语义（关联 R1、R2）
- 前置条件：settings 的键表与实现默认值均存在。
- 操作与输入：在 `docs/domains/storage.md` 的 settings 键表或「就绪检查与位置记录」段补缺省语义说明。
- 预期结果：读者能判断首建文件不含 `preview`/`software` 属预期；文档与 `_StorageSettings` 默认一致；导航测试仍通过。
- 当前验证：未实现（本轮禁止改 docs）。静态依据为上述代码与文档；本轮运行 `uv run pytest -q tests/backend/test_storage_init.py -k settings` → 1 passed，只覆盖初始化与设置读取，未断言缺省键的文档表述。
- 未覆盖项：缺省键目前没有专门用例；首次配置、缺字段与损坏文件的组合未逐项验证。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/2026-11-27_设置文件预览与软件缺省语义/log.md`｜本场景建档；无附件迁移。
- 未改动：`docs/**`、`astrophoto/**`、`extension/**`、`tests/**`。

## 关键变化
- 2026-11-27（历史）：P-22 记「缺省是当前初始化结构的一部分，不能称旧版兼容」。
- 2026-12-06（第四阶段）：复核判为仍偏差，偏差点在文档而非实现。
- 2026-12-06（本轮）：拆为单一场景活动 Feature；未改文档与代码。
