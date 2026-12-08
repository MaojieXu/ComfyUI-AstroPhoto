# Siril 正式回执单一标识与搬迁校验

## 当前状态

- 状态：已完成（completed／refactor）。正式回执只使用 run_id 与 command_id，搬迁按登记命令校验回执。
- 目标：同一运行身份只有一个名字；回执与登记不一致时预检拒绝并保留源文件。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（已确认，D4，来源 2026-11-25-06-v1-legacy-remediation）：回执统一 run_id 与必有 command_id，删除 output_id／asset_id 与默认命令名。
- R2（已确认，D3）：工作区搬迁与 `/storage/migrations/*` 保留，只清理旧回执与旧目录格式；fail-fast 保留。

## 方案与决策

- 回执字段：`run_id`（运行与输出同一 UUID）与 `command_id` 必填，AutoStretch 也写 `autostretch`；缺字段按 RECOVERY_REQUIRED 或 PREVIEW_STALE 处理，不静默补默认值。
- 搬迁分组校验把已登记的 command_id 与 manifest 比对，不一致在预检阶段报错；已收录输出的素材位置仍随工作区一起搬迁（原变量名 legacy 改为 collected）。
- 删除为旧注册形态保留的未登记输出特判与旧 plan／旧回执分支。

## 验收场景

### S1：正式结果与必需回执一同搬迁

- 前置条件：工作区含正式输出与其回执，目标位置满足配额。
- 操作与输入：运行 `tests/backend/test_storage.py::test_partial_migration_moves_formal_result_and_required_receipt_together`。
- 预期结果：回执与正式结果成组搬迁，缺失或错配时预检失败且源文件保留。
- 当前验证：本轮实际运行该用例与下游预览用例合并 2 passed，本用例通过。未覆盖项：真实 Siril CLI 产出的回执（原记录称本机未安装 Siril 1.4.5，历史记录同样跳过）。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_storage.py -k partial_migration_moves_formal_result_and_required_receipt_together` → **1 passed**（52 deselected，退出码 0），即原「合并 2 passed」中的本用例；本机现已安装 siril 1.4.5，但该用例不调用真实 CLI。

## 影响文件

- 2026-11-25｜修改｜`extension/siril/{processing,previews,routes}.py`、`astrophoto/storage/migration.py`、`astrophoto/assets/{fits,service}.py`｜回执字段与搬迁校验。
- 2026-11-25｜修改｜`tests/backend/{test_storage,test_siril}.py`、`tests/integration/{test_storage_api,test_siril_api}.py`、`docs/domains/siril.md`｜断言与文档同步。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_Siril正式回执单一标识与搬迁校验/log.md`｜承接 F-chat1-002／005／007 与 chat4-F05。
- 2026-12-07｜修改｜`.agents/features/archive/completed/refactor/2026-11-25_Siril正式回执单一标识与搬迁校验/log.md`｜追加第七阶段复核命令与结果；更正原「未覆盖项」的环境描述（本机已有 Siril 1.4.5，但该用例不调用真实 CLI）。

## 关键变化

- 2026-11-25：回执四名并存问题登记为 P0，统一为 run_id + command_id。
- 2026-11-25：评审复现「command_id 错配仍被搬迁接纳」，改为预检拒绝。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮定向用例通过。
- 2026-12-07：第七阶段复核，复跑 1 passed，维持 completed；真实 Siril CLI 回执仍属未覆盖项。
