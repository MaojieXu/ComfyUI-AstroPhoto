# 第一阶段实施报告（阶段快照：Step 00–02）

本文件是阶段进度快照，不是最终交付报告。按 [实施指南](guide_prompt-implementation.md)，最终 `implementation-report.md` 应在 Step 09 提交前写全；当前只完成 Step 00–02，其余步骤未开始，因此先记录已交付内容与准确恢复点，避免长任务中断后丢失状态。

## 1. 仓库与提交

| 项 | 值 |
| --- | --- |
| 仓库 | `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto` |
| 分支 | `main`（跟踪 `origin/main`） |
| BASE | `49e3b5ba0636a78212bd52b34e523dcb8cc3ac1c` |
| Step 00 | `26a352407ae87ce7d6ebe88432cf3d77e9aa2fa7` — `Add the MCP direct-service baseline and gates` |
| Step 01 | `f932989faf5a736eccf45400bded18af252c1b3c` — `Call the equipment service directly from MCP` |
| Step 02 | `1ca1636e4e11682c57679b9b2b3c1e06748e8058` — `Move equipment and group tools to the business service` |
| Step 02 代码 HEAD | `1ca1636`（3 个本 Feature 提交，未推送） |

工作树残留：`.agents/features/paused/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md` 的删除与 4 个并行 Feature 目录未跟踪，均不属于本 Feature；`js/main.js`、`js/assets/main.css` 仅有行尾差异，未提交。

## 2. 已完成步骤

| Step | 交付 | 测试 | 独立审查 | 备注 |
| --- | --- | --- | --- | --- |
| 00 | 基线实测与证据；`tests/packaging/test_mcp_service_boundary.py`（13 项）；R7/R8 规则同步 | 全量 1597 passed / 59 skipped | 2 轮（`f57b0152`、`a5f2867b`） | 首轮发现注册门禁因 `CategoryDisclosure` 空转，已改为经 `list_category_tools` 取 59 个业务名 |
| 01 | `HostServices`/`EquipmentCalls`、`protocol/binding.py`、`classify_failure`/`evidence_for`/`dump_output`；`equipment_get` 直连 | 全量 1604 passed / 59 skipped | 3 轮（`effe4f8d`、`0d682b79`、`6435da89`） | 首轮 P1：直连丢失 `stage`/`reason_code`，已由 `evidence_for` 修复 |
| 02 | 设备与组合 10 个工具直连；删除 `mcp/api/equipment/{client,models}.py`；P-9 未确认语义 | 全量 1585 passed / 59 skipped | 2 轮（`88e8715d`、`3fbeb191`） | 第 2 轮 P1：`get_group` 误报 `CREATE_UNCONFIRMED`，已恢复读路径语义并补集成用例 |

累计迁移工具 10 / 59。交接提交 `04db4489` 后完成 CR-01–07 修复及独立复核。修复轮 pytest 1588 通过、59 跳过、1 条既有 Astropy 警告。HTTP 观察器 68/68。原始逐步结果保留在上表。

### 实机验收

2026-12-12，8188 与 8765 使用同一开发宿主及隔离数据根。未开库时设备查询返回 INSTANCE_UNAVAILABLE。用户打开面板后状态为 ready。

1. MCP 创建「MCP 验收相机 01」（ASI2600MM Pro，黑白，3.76 μm）和「MCP 验收组合 01」。两项列表查询各命中一条，详情双向关联正确。8188 的两个 resolve 接口回读参数和关联 ID 一致。用户确认前端可见。
2. 用户明确授权删除。先检查组合影响，无引用后确认删除，回查 TRAIN_NOT_FOUND。再重新检查相机影响，无引用后确认删除，回查 EQUIPMENT_NOT_FOUND。两项列表均返回零条，用户确认前端已消失。
3. 十个设备工具均已实机调用。出站拦截、跨实例拒绝及异常回执由隔离自动化测试覆盖。

## 3. 未完成步骤

Step 03–09 未开始。按计划顺序：

| Step | 目标 | 状态 |
| --- | --- | --- |
| 03 | 整合存储、数据库与公共运行职责 | 未开始 |
| 04 | 素材、子帧与校准 13 个工具 | 未开始 |
| 05 | 导入、追加与来源凭据（方案 A） | 未开始 |
| 06 | 项目 10 个工具（管理类收口） | 未开始 |
| 07 | 画布 9 + 节点 2 个工具 | 未开始 |
| 08 | 工作流 12 个工具（59 个逐一核销） | 未开始 |
| 09 | 清理内部传输、发行与阶段复核 | 未开始 |

恢复方式：读取 `issues.md` 的“当前恢复点”，核对交接提交 `04db4489` 与后续修复后，以最新 HEAD 为 BEFORE按 `step-03.md` §1–§5 执行；闭环模式（实现 → 测试 → 全量验证 → 独立审查 → 修复复核 → 记录 → 单次提交）与 Step 00–02 相同。每步必须先读计划、把 `MIGRATED_THROUGH` 更新到本步编号、并把旧用例删除与新增承载点写进该步 `evidence/implementation/step-NN.md` §4。

## 4. 遗留事项

| 编号 | 内容 | 影响 |
| --- | --- | --- |
| I-004 | 每步提交前必须更新 `MIGRATED_THROUGH` | 门禁可能空转 |
| I-005 | Step 05 删除 `task_origins.py` 时同时改 `LEASE_ALLOWED` 与 `test_library_architecture.py` | 两处豁免重复 |
| I-008 | 静态门禁只覆盖直接引用 | 间接回退由各步运行时出站拦截覆盖 |
| I-010 | 实机验收完成 | 已关闭 |
| I-011 | `library_client` 给 storage 挂测试专用 `host_runtime` | 仅测试用，Step 09 评估 |
| I-012 | 存储错配诊断已对齐 | 已关闭 |
| I-013 | Step 02 删除 33 项旧客户端用例、新增 14 项 | 原报告统计未证实，净减 19，见 issues.md 最新复核 |

## 5. 证据位置

- 基线：`.artifact/mcp-integration/00/`（`collect-before.txt`、`inventory.json`、`handshake.json`、`after.txt`）。
- Step 01：`.artifact/mcp-integration/01/`（`results.txt`、`host-mcp.json`）。
- Step 02：`.artifact/mcp-integration/02/`（`results.txt`）。
- 逐步报告：`evidence/implementation/step-00.md`、`step-01.md`、`step-02.md`。
- 审查输出：Pi 会话目录下的 `subagent-artifacts/*_reviewer_output.md`（未入库）。

原始测试产物、日志与审查原文保留在本地，不提交。
