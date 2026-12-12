# 探查报告索引

本目录是 [后端架构精简与 MCP 深度整合](../log.md) 的独立探查报告。10 份报告由 10 个并行只读 Subagent 分别完成，全部返回后由主 Agent 交叉核验，裁决记录见 [analysis-01](../analysis-01-current-architecture.md) §6。

统计时点：2026-12-12，`main` @ `9ec3ec40`，工作树另有并行改动（`tests/conftest.py`、`tests/support/`、`src/astrophoto_software/siril/tests/`）。

| 报告 | 范围 | 行数 | 主要结论 |
| --- | --- | ---: | --- |
| [report-01-mcp-layering.md](report-01-mcp-layering.md) | `src/astrophoto/mcp/` 内部分层 | 292 | 56/59 工具为单 return 转发；契约抄 3 遍；4 处确认无用代码；列出必须保留的 14 项职责 |
| [report-02-mcp-backend-mapping.md](report-02-mcp-backend-mapping.md) | 工具 → HTTP → 服务全量映射与直连可行性 | 284 | 36 个工具是 self-call、23 个依赖宿主；重复模型/校验/投影/错误链；直连障碍是 `dispatch.py` 的运行时职责而非服务函数 |
| [report-03-assets-domain.md](report-03-assets-domain.md) | `src/astrophoto/assets/` | 332 | 56 文件；五件套合理，被切碎的是 service 之上的 12 个协调模块；两条导入各写一遍流水线；`catalog↔library` 循环 |
| [report-04-equipment-core-database.md](report-04-equipment-core-database.md) | `equipment/`、`database/`、`core/` | 322 | devices/trains 逐层同构 11 组；11 个 schema 类无调用方；`EQUIPMENT_UNAVAILABLE` 双重登记；时间戳两种格式 |
| [report-05-storage-domain.md](report-05-storage-domain.md) | `src/astrophoto/storage/` | 331 | 24 文件 6 202 行；两代重置状态机并存；`st_nlink` 校验 26 处；给出 12–13 文件的目标划分 |
| [report-06-workflow-host-nodes.md](report-06-workflow-host-nodes.md) | `workflow/`、`nodes/`、`host/`、`api/` | 372 | `workflow` 实为 4 个包；`host/` 与 `api/dispatch.py` 含业务；`preview` 4 个薄适配；节点基础设施与 Siril 共用 |
| [report-07-cross-cutting.md](report-07-cross-cutting.md) | `system/` 与全仓横切重复 | 297 | 两份 RunLog 是同一职责两段；五件套占 69%；3 份 pagination、4 种错误信封、6 类概念多处定义；ZIP 导出已不存在但文档仍称存在 |
| [report-08-mcp-special-capabilities.md](report-08-mcp-special-capabilities.md) | 实例/任务/跨实例/画布/句柄/日志归属 | 355 | 只有 3 件事只能由 MCP 拥有；镜像路由唯一消费者是 MCP；给出 6 项最小职责与 8 条调用链、7 条移交风险 |
| [report-09-reference-projects.md](report-09-reference-projects.md) | `reference/` 五个成熟项目 | 207 | comfy-mcp 薄在「零业务判定」而非文件数；本项目模块中位 81 行 vs comfy-cli 322；8 条可借鉴原则 |
| [report-10-history-and-impact.md](report-10-history-and-impact.md) | 历史决策考古 + 影响面统计 | 272 | 22 条历史决策分「硬约束/可推翻」；测试 import 712 条、docs 引用 215 处、发行白名单 60+ 条；成本排序 A–F 档 |

## 阅读顺序建议

1. 先读 [analysis-01](../analysis-01-current-architecture.md)：当前结构、12 个问题、6 条根因、交叉核验裁决。
2. 再看 [proposal-01](../proposal-01-target-architecture.md)：目标分层、MCP 最小职责、依赖规则、调用链对比。
3. 需要逐文件处置时读 [proposal-02](../proposal-02-file-consolidation.md)。
4. 需要拍板时读 [decision-list](../decision-list.md)。
5. 本目录的报告用于复核具体事实与行号。

## 报告可靠性

- 全部报告只读，未修改源码、测试、文档，未运行 git 写操作。
- 报告中的文件数、行数已被主 Agent 复算确认（`report-01` 的 69、`report-03` 的 56、`report-04` 的 23、`report-05` 的 24 与本机 `find | wc -l` 一致；首轮任务书的估算值已作废）。
- 报告间不一致的 8 处已裁决，见 [analysis-01](../analysis-01-current-architecture.md) §6；其中 X3（canvas/workflow 能否进程内）与 X5（`reset.py` 是否死代码）由主 Agent 按源码改判。
- 未运行任何测试、未启动真实宿主、未做性能测量；所有「可行性」判断均为静态阅读结论。
