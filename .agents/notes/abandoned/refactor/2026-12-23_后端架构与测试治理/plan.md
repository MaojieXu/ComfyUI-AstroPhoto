# 后端架构与测试治理

以本文件最后一个接续点为准。2026-12-23，分支 backend-frontend-backup，起点 b27bd198，有 235 个原有变更条目，无暂存。本轮禁止回退用户改动，未授权提交、发布、独立评审或操作用户页面。已授权五名 DeepSeek V4.1 Flash Max 实施、临时迁移脚本、隔离打包、公共与两套 Software 全量 Python 回归、扩展开发依赖 Hypothesis。日常宿主在统一验证后按项目规则集中重载。

## 不随压缩丢失的决定

- 目标为模块化单体。技术层内按业务组织，规则只有一个裁决点。公共框架、具体节点、业务服务、宿主装配各有职责。路径变更不改变业务协议、事务归属、像素精度和已有节点 ID。不留旧导入别名。
- 原七个资源声明归 basic_nodes/nodes/resources，仍按可信本地和核心可用性注册。node_sdk 改名 nodes。正式包一起交付 Basic Nodes、Siril 适配代码和运行资源，排除测试、手册、开发 Demo。不捆绑 Siril 程序。原生 IMAGE 样板保留但不提前注册。正式 Zarr、全量 IMAGE 迁移及前端架构均为其他需求。
- 测试按实际行为分层，FIRST 和 AAA 以反例、独立预期及失败后状态为依据。公共测试使用独立声明。具体软件测试留在软件目录，实机与离线证据分列。

## 章节和验收

| 章节 | 核销目标 |
|---|---|
| 01 根目录 | 前序完成，发行缺口见 09 |
| 02 架构与规则 | 可执行依赖检查，真实反例能失败，路径可定位 |
| 03 公共测试 | 共享构造器、夹具、归属、独立收集 |
| 04 Core | 配置、异常、文件系统和日志职责明确 |
| 05 数据与存储 | 数据库进程、库绑定、节点存储分开，重开及故障行为不变 |
| 06 业务 | 共享规则、环境与诊断、命名及验证 |
| 07 节点和软件 | 迁移声明、SDK、Siril 适配、独立注册与测试 |
| 08 协议和宿主 | 共用业务、分离 HTTP/MCP 表达、正式装配 |
| 09 CI 和发行 | 两套 Software、公共回归、隔离 ZIP 加载和复打包 |
| 10 属性与 Agent | 可复现属性反例、开发任务和评价数据，区分观测与推断 |

## 接续点

- 起点已保存 .artifact/code-structure/before.json，1342 文件、解析错误 0。临时数据位于 .artifact/temp/architecture-1223。初始联合收集 1644 项并有一处错误，siril/tests/unit/test_parameters.py 导入未来 IMAGE 样板。此数不等于测试通过数。
- 已执行授权的临时迁移脚本，46 个 Python 文件移动，共 306 个文件受影响，原文临时副本在 input.zip。脚本只能从起点执行一次。已迁移 core/errors、filesystem、database/postgres、storage/library、storage/nodes、services/environment、nodes、resources、Siril adapter 和 tests/support/nodes。20 个配置用例可收集。脚本与批量路径核对由主 Chat 管理。
- 分工依次为架构检查、发行 CI、测试夹具与协议、节点注册与资源专项、领域和环境。01a2a493-cfeb-7c51-bdc3-5a199a9b63d7 Franklin，01a2a493-d051-79e3-9ea2-d4bf3ec78092 Hypatia，01a2a495-543c-7e92-81a6-c9824597865f Maxwell，01a2a495-5496-7e72-b3ba-30f43c7722a2 Mill，01a2a495-54f5-7d81-91f8-7cea702aec50 Aristotle。写入范围见本轮 ASSIGN。主 Chat 接口、样板隔离、剩余测试、文档、属性与回归整合。
- 首次复测 337 通过、1 失败。夹具把原目录复核当成了目录切换，已改为比较路径。真实小型 FITS 跨协议、运行时设备及配置复测 12 通过。路径、JSON、矩阵、Zarr、限幅、Demo 入口与结构工具 107 通过。扩展开发环境新增 Hypothesis 6.177.3 和 sortedcontainers 2.4.0，未改宿主依赖。真实 Zarr 专项只验证配置与缺块行为。
- 第 06、07、09 区已交回。统一 master 领域判定，移除重复 UTC 转换，磁盘诊断与事务分开。框架测试改用独立节点，资源副本重开归 Basic Nodes。原测试数据库根逻辑已提取至 tests/support/temp_roots.py。旧跨协议测试按单图、序列拆入 tests/integration/protocols/，使用真实小型 FITS 与进程内 HTTP/MCP。新 CI 分公共、Basic Nodes、Siril。首次工作树打包并隔离解压、复打包通过，共 315 项。首次 Fast 找出 166 个文件，多数为路径迁移被视为新增，仍需按最终版核销。全量回归进行中，当前发现旧数据库断言、正式收集依赖和独立临时根问题。
- 五名实施者已全部交付。公共初轮 872 + 537 通过，另有 7 项失败，分别修订真实 PostgreSQL 写入回滚与事务判定、强拉伸及启动失败断言、损坏库拒绝与协议夹具。定向复测两项数据库、27 项宿主与显示、8 项服务均通过。首轮 Basic Nodes 209 通过，Siril 126 通过、1 项外部诊断缺样本。已移除审计测试的路径豁免，资源与软件 ID 在安装前统一去重，清理停用拉伸节点翻译，公共最终回归按互斥路径启动。
- 2026-12-23 15:03 本地。最终公共集合 1431，CI core 875 与 business 556 互斥且并集相同。实际四组 contracts 118、host/runtime/mcp 173、services 374 与 rest 757 全通过，另跳过相机样本 9。Basic Nodes 209，Siril 126 通过、缺本地诊断轨迹跳过 1；含 15 项未进默认 CI 的 Siril 探针自检。联合收集 1767 无错误。迁移前 21 个参数化实例的原名不再收集，替代用例涵盖发行缺项、资源与算法分开注册、环境、并发、旧库拒绝及服务行为；有 144 个新名称对应的实例。独立工具检查 3 项初次失败，根因是将模块导出的 psycopg.connect 错当作未绑定函数，修复并加描述符反例后 62 通过（含部分公共测试，不重复加总）。后续声明校验小幅提取，需复跑受影响组。
- 第 02～10 章整合。docs/backend/development.md 按十项典型任务列出入口与最小反例。ARCH001～007、TEST001～004、PACK001～002 接入本地和 CI。Fast 覆盖 1373 文件、530 条变化，解析错误 0，134 个候选，103 项核对、31 项附保留理由，待处理 0。超限集中在历史探针、已迁移的进程所有权与事务范围，不等于历史债务消失。未重跑全项目性能测试，也未做模型前后对照。
- 发行 0.0.1 隔离打包 315 项，含 Basic Nodes、Siril 适配器及翻译。解压装载、目录来源及复打包一致性通过。样板和演示入口排除，未发布。947 个文件 Ruff 格式通过，扩展规则、架构、uv lock、git diff --check、文档相对路径与源码模块引用通过。移除仅余 pyc 的旧 node_sdk 和 e2e/media 目录。
- 最终 15:10。提取区域控件与数值默认校验、补说明后重新跑全部 1767 项，最终结果与上述分组相同，1757 通过、10 跳过、0 失败，工具自检 62 通过。此前额外计时自检包含三张小型合成 FITS 的 smoke，未开展实际性能优化实验。警告转错误。保留协议取值签名和必要复杂度的依据可查 .artifact/code-structure/reports/fast.md。
- 统一重载一次。已核验旧监听进程、解释器、独立控制台和库身份，发送正常退出信号，确认端口和根锁释放后使用原启动脚本。新 PID 37528 监听 HTTP 8188 与 MCP 8765，Vite 55460 复用。状态 ready、MCP running、库身份不变。只读 object_info 和本地目录逐项一致，共 81，资源 7、Basic Nodes 51、Siril 22，另有 PreviewTarget。未注册 Demo 或未来接口样板。
- 接续边界。本次已完成，临时脚本、迁移快照与隔离 ZIP 仅为本轮使用，清理后不要从中间状态重放迁移。未提交、未发布、未操作用户页面。暂未覆盖外部相机样本、本地历史诊断轨迹、远端 Windows Actions 和模型效果对照。FIRST、AAA 用于重构用例和新测试，未逐例改写全部历史用例。无正式独立评审。

## 2026-12-23 命名 P0 接续点

- Batch 1～7 本地实施完毕。取消行数治理及自动报告，保留按需调用图。按[分层命名](../../../../../docs/standards/naming.md)执行 Python AST、英文 Google Docstring、前端 ESLint 与 Git 策略检查。Core 源码和测试共 41 文件无历史例外，公共调用方同步改名。对外协议字段保留。
- 变更前工作树包含 562 个既有状态条目。旧问题按当时源码与本轮结束版本交集固定，Python 536 文件 30,051 项，前端 280 文件 3,117 项。全量检查新增 0。首次登记需先让原有文件进入可信版本，随后通过专门维护流程启用。当前相对 HEAD 触发 POLICY002 和 POLICY007，含既有未提交的 i18n 基线。用本轮开始前快照核实 85 个 HEAD 缺失路径，隔离检查通过，未修改真实索引或远端。
- 5 名实施者交付。扩展开发环境曾受跨平台命令影响，获准后按锁恢复，146 包检查通过。公共 Python 1,693 通过，9 项相机样本跳过。Basic Nodes 209 通过。Siril 含离线探针 126 通过，1 项需本地轨迹。前端 822 通过。结构分析 7 通过。Ruff、架构、i18n、前端类型检查、ESLint、322 项隔离实包通过。统一重载后 8188 与 8765 就绪，库身份一致，JS 和 CSS 与构建一致。未操作页面、提交、发布或执行独立评审。未在远端运行 CI。

## 后续复核入口

- 开发路径和十类任务见 [后端开发指南](../../../../../docs/backend/architecture.md#后端功能接入流程)，规则见 [后端架构](../../../../../docs/backend/architecture.md) 和 [测试](../../../../../docs/testing.md)。章节 02、09 对应架构检查与归档反例；03、08 对应跨端回读与注册；04～07 对应目录迁移与分组回归；10 对应属性测试和任务定位表。
- 需要复跑时按实际授权选用以下命令。完整软件目录命令包含离线工具自检，CI 分组入口排除性能目录。

```powershell
uv run --no-sync python scripts/check_architecture.py
uv run --no-sync python scripts/ci_tests.py all -W error
uv run --no-sync python -m pytest src/astrophoto_software/basic_nodes/tests -q -W error
uv run --no-sync python -m pytest src/astrophoto_software/siril/tests -q -W error
uv run --no-sync python -m pytest tests/performance/check_entrypoints.py tests/performance/support/check_measurement.py tests/unit/storage/test_import_transaction_audit.py .agents/skills/code-structure-analysis/tests -q -W error
uv run --no-sync python scripts/release.py check
uv run --no-sync python scripts/release.py registry --output .artifact/registry.zip
uv run --no-sync python scripts/release.py artifacts --registry .artifact/registry.zip --verify-install
```
