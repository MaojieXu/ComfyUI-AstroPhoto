# 设置文件预览与软件缺省语义

## 当前状态
- 状态：已完成并归档（2026-12-07）。存储文档已声明首建 `settings.json` 的 `preview` 与 `software` 缺省语义。
- 目标：让读者知道首建 settings 不写这两个键是设计，而不是遗漏；缺省值语义与实现一致。
- 当前进度：已在 [存储文档「数据根内协调」](../../../../../../docs/modules/storage.md#数据根内协调) 补充说明，并对照现有实现核验；来源为归档 `2026-11-27-01-contract-governance` 的治理编号 P-22 及第四阶段 `report-04-closeout-contract.md` §3.2。
- 剩余工作：无。本次文档修订未修改实现或 Schema。
- 待决定事项：无。处理层已定为文档。

## 当前需求
- R1（已确认）：P-22 主张「settings 的缺省字段是当前初始化契约，须在文档声明」，缺省不得被描述为旧版兼容。
- R2（已确认）：不改实现，首建文件继续只写 `schema_version`、`revision`、`workspace`、`cache`。
- R3（已确认）：不新增配置键，也不为缺省写迁移路径。

## 方案与决策
- 实现证据【码】：`astrophoto/storage/initializer.py:155-167` 首建 settings 只写四个键；`astrophoto/storage/config.py:73-106` 校验缺省键并保留原字典；`astrophoto/core/config.py:15,88-89` 提供画布预览默认宽 480、最大高 320；`extension/siril/software.py:22-29` 将缺省 `software` 当作空配置，开关仍按启用处理。
- 历史文档证据：原 `docs/domains/storage.md` 只列首建四键，缺省语义未声明。现行说明已补至 `docs/modules/storage.md`。
- 决策：只补一句「缺省键由实现默认提供，属于初始化契约，不是历史兼容」，不改实现与 Schema。

## 验收场景
### S1：文档声明缺省语义（关联 R1、R2）
- 前置条件：settings 的键表与实现默认值均存在。
- 操作与输入：在 `docs/modules/storage.md`「数据根内协调」的配置表后补一句说明。
- 预期结果：读者能判断首建文件不含 `preview`/`software` 属预期；文档与 `_StorageSettings` 默认一致；导航测试仍通过。
- 当前验证：对照首建、校验、画布默认尺寸与软件配置读取实现复核文案；相对基线 `09a3d59` 的文档改动经独立只读审查通过。`pytest -q tests/packaging/test_document_navigation.py` 共 4 项通过。历史 `tests/backend/test_storage_init.py -k settings` 共 1 项通过，只覆盖初始化与设置读取。
- 未覆盖项：缺省键目前没有专门用例；首次配置、缺字段与损坏文件的组合未逐项验证。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/2026-11-27_设置文件预览与软件缺省语义/log.md`｜本场景建档；无附件迁移。
- 2026-12-07｜修改｜`docs/modules/storage.md`｜补充首建配置的缺省语义。
- 2026-12-07｜移动｜`.agents/features/2026-11-27_设置文件预览与软件缺省语义/` → `.agents/features/archive/completed/bugfix/2026-11-27_设置文件预览与软件缺省语义/`｜用户要求归档；前述活动路径为历史记录。

## 关键变化
- 2026-11-27（历史）：P-22 记「缺省是当前初始化结构的一部分，不能称旧版兼容」。
- 2026-12-06（第四阶段）：复核判为仍偏差，偏差点在文档而非实现。
- 2026-12-06（本轮）：拆为单一场景活动 Feature；未改文档与代码。
- 2026-12-07：用户确认文案并授权补入存储文档。完成文档验收和独立审查后，按用户要求归档。
