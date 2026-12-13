# 后端架构精简与 MCP 深度整合 · 第一阶段交付

## 1. 结论与边界

主线 `main`。阶段起点 `49e3b5ba0636a78212bd52b34e523dcb8cc3ac1c`，Step 08 提交 `4c11ddbcf7bd79eb66308039028e08e1fa542537`，Step 09 为本报告所在提交。逐步执行记录见[问题台账](issues.md)，验证数字和文件清单见[最终验收](evidence/implementation/step-09.md)。

1. 59 个业务工具通过宿主注入的公开服务访问六个分类。保留四个发现入口、外部 MCP HTTP 监听、浏览器公开 HTTP、页面 WebSocket、ComfyUI 原生队列与产物。扩展不再注册私有镜像。
2. 按最终 D3 采用单用户、单 Agent、单宿主。MCP 不比对存储或运行实例。保留开库就绪、工作线程租约、对象 ID、修订、删除影响和确认。公开 HTTP 自己的可选请求头校验独立保留。
3. 导入任务以完整操作 UUID 查询当前库。只提交一次，回执丢失且没有操作号时由用户核对任务和文件。历史步骤中的实例绑定、复合凭据和跨库拒绝不再作为验收条件。
4. 独立复核覆盖阶段起点至本步工作树。未发现新增 P0/P1。两项新增 P2 已修复并复核。Siril 实机故障按用户决定延期。未发布、未归档，未启动后续 Feature。

**验收结果**　真实宿主与跨盘均启用，1806 通过、55 跳过，前端 424 通过，管理类 HTTP 覆盖 68/68。真实 MCP 发现 59 个业务工具，本步实调 32 个。另一次启用 Siril CLI 的全量运行 1846 通过、15 失败，均属用户已延期的 Siril 测试。

## 2. 交付索引

| Step | 提交及主要变化 | 直连累计 | 证据 |
| --- | --- | ---: | --- |
| 00 | `26a35240` 基线、注册及依赖门禁 | 0 | [基线](evidence/implementation/step-00.md) |
| 01 | `f932989f` 注入服务、设备查询试点 | 1 | [试点](evidence/implementation/step-01.md) |
| 02 | `1ca1636e` 设备和组合客户端退出，`04db4489` 交接，`76060a71` 修复验收 | 10 | [设备](evidence/implementation/step-02.md) |
| 03 | `111d8de7` 调度与变更事件归属，`2a3a028e` 验证事务顺序和重试 | 10 | [存储](evidence/implementation/step-03.md) |
| 04 | `fa47eae5` 素材、子帧、校准，`5b80ba2d` 入参和回执 | 23 | [素材](evidence/implementation/step-04.md) |
| 05 | `c0dccf52` 导入及回查，删除 MCP 私有来源库。凭据以后续 D3 为准 | 26 | [导入](evidence/implementation/step-05.md) · [复核](evidence/implementation/step-05-review.md) |
| 06 | `99e07734` 项目树与引用，`a1cdfa98` 测试日期，`3e7b8250` 分工 | 36 | [项目](evidence/implementation/step-06-review.md) |
| 07 | `cbabb1d1` 画布和节点共用页面服务 | 47 | [画布](evidence/implementation/step-07.md) |
| 08 | `4c11ddbc` 工作流、队列、按 ID 操作项目、单宿主简化 | 59 | [工作流](evidence/implementation/step-08.md) |
| 09 | 本报告所在提交，撤掉内部 HTTP，核对服务、公开路由、实机与构件 | 59 | [验收](evidence/implementation/step-09.md) |

## 3. 审查与遗留

- [综合审查](evidence/implementation/step-00-08-review.md)的 P1-01、03、04 和队列取消、迁移门禁已按[整改计划](plan-03-review-remediation.md)落实。允许本机路径，未分类异常归一仍待后续诊断工作处理。
- [台账](issues.md) I-001 至 I-017 逐项见记录。I-004 增加已迁移集合等于运行注册表的断言。I-008 由静态边界与测试请求拦截共同覆盖。I-011 显式传递宿主夹具。I-013 以设备投影、成员、原目标、分页及前后端对照验证当前行为，不追认旧客户端用例一一等价。
- I-014 仅设备和组合有变更事件生产者，preset 分支目前不可达。属于原有设备逻辑，和本步 HTTP 清理无关，留设备领域后续评估。I-018 已软删的测试名称不复用，保留开发库。I-019 本轮未复现，继续观察。I-020 为 Siril 重设计时复验的独立事项。
- 历史 P2 中的直连日志关联、画布大回执、大小写续页、登记产物租约、超限导入错误、队列失败日志和数据库相对导入门禁未纳入本次批准整改。按原报告分别由后续诊断、工作流和数据层工作复核，承接计划待确定。
- 工作流管理重设计和 Core 声明式 Preview 仍属独立工作。真实浏览器主链、自动化替身及真实软件的结果分别记录。没有据此认定全部客户端、Manager 安装流程或用户界面体验验收通过。

## 4. 早期验证记录

| Step | 交付 | 测试 | 独立审查 | 备注 |
| --- | --- | --- | --- | --- |
| 00 | 基线实测与证据；`tests/packaging/test_mcp_service_boundary.py`（13 项）；R7/R8 规则同步 | 全量 1597 passed / 59 skipped | 2 轮（`f57b0152`、`a5f2867b`） | 首轮发现注册门禁因 `CategoryDisclosure` 空转，已改为经 `list_category_tools` 取 59 个业务名 |
| 01 | `HostServices`/`EquipmentCalls`、`protocol/binding.py`、`classify_failure`/`evidence_for`/`dump_output`；`equipment_get` 直连 | 全量 1604 passed / 59 skipped | 3 轮（`effe4f8d`、`0d682b79`、`6435da89`） | 首轮 P1：直连丢失 `stage`/`reason_code`，已由 `evidence_for` 修复 |
| 02 | 设备与组合 10 个工具直连；删除 `mcp/api/equipment/{client,models}.py`；P-9 未确认语义 | 全量 1585 passed / 59 skipped | 2 轮（`88e8715d`、`3fbeb191`） | 第 2 轮 P1：`get_group` 误报 `CREATE_UNCONFIRMED`，已恢复读路径语义并补集成用例 |

截至 Step 02 累计迁移工具 10 / 59。交接提交 `04db4489` 后完成 CR-01–07 修复及独立复核。修复轮 pytest 1588 通过、59 跳过、1 条既有 Astropy 警告。HTTP 观察器 68/68。原始逐步结果保留在上表。

### 实机验收

2026-12-12，8188 与 8765 使用同一开发宿主及隔离数据根。未开库时设备查询返回 INSTANCE_UNAVAILABLE。用户打开面板后状态为 ready。

1. MCP 创建「MCP 验收相机 01」（ASI2600MM Pro，黑白，3.76 μm）和「MCP 验收组合 01」。两项列表查询各命中一条，详情双向关联正确。8188 的两个 resolve 接口回读参数和关联 ID 一致。用户确认前端可见。
2. 用户明确授权删除。先检查组合影响，无引用后确认删除，回查 TRAIN_NOT_FOUND。再重新检查相机影响，无引用后确认删除，回查 EQUIPMENT_NOT_FOUND。两项列表均返回零条，用户确认前端已消失。
3. 十个设备工具均已实机调用。出站拦截、跨实例拒绝及异常回执由隔离自动化测试覆盖。
