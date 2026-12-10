# 节点快速注册规划

本文回答一个问题：新增一个 AstroPhoto 节点，从"写代码"到"能被宿主注册、被文档记录、被测试锁定、被翻译覆盖"，最少要手工改哪些文件，以及把这些手工步骤压到最低的方案。当前进度与决策状态见 [log.md](log.md)。

## 1 目标与判据

"快速注册"必须有可测的判据，否则只是口号。本规划用三个指标衡量：

| 指标 | 现状（2026-12-08 静态核对） | 目标 |
| --- | --- | --- |
| 新增一个 Siril 节点必须手工编辑的文件数 | 9–12 个 | ≤3 个（节点模块、行为测试、必要时命令表行） |
| 新增节点后需要人工同步的"平行清单"数量 | 6 个 | 0 个 |
| 新增一个 Core 节点必须手工编辑的文件数 | 5 个 | ≤2 个（节点模块、注册表） |

判据来自实际代码，不是推测：见第 2 节逐项清单。

## 2 现状盘点

### 2.1 一个节点的信息分散在哪些位置

以新增一个 Siril 命令节点为例，今天必须触碰：

| # | 位置 | 承担的信息 | 是否可派生 |
| --- | --- | --- | --- |
| 1 | `extension/siril/nodes/<name>.py` | 输入输出、参数、预览、后端执行 | 源头 |
| 2 | `extension/siril/registry.py` | import 行 + `NODE_DEFINITIONS`（当前 66 项） | 可派生 |
| 3 | `extension/siril/commands.py` | `COMMANDS` 表：命令名、参数标签、默认值、帮助 | 可内联到节点模块 |
| 4 | `extension/siril/command_presentation.py` | `GROUPS`、`PRESENTATION`（中英标题/说明）、`SEARCH_ALIASES` | 可内联到节点模块 |
| 5 | `extension/siril/command_table.py` | CLI 语法与前置条件（上游 1.4.5 命令表） | 仅新命令需要 |
| 6 | `locales/zh/nodeDefs.json` | 中文节点与端口翻译 | 已由 `scripts/siril_locales.py` 生成 |
| 7 | `tests/nodes/siril_schema.json` | 每个节点的 Schema 快照 | 应生成，现为手工维护 |
| 8 | `tests/nodes/test_registration.py:150-163` | 66 个节点 ID 的字面量集合 | 应派生 |
| 9 | `tests/backend/test_siril_<x>.py` | 行为测试 | 不可派生 |
| 10 | `scripts/check_node.py` | `NODE_TESTS`、`BACKEND`、`FRONTEND` 三张映射表 | 可按约定派生 |
| 11 | `docs/modules/nodes.md` | 71 行节点表 + 首段统计数字 | 应生成 |
| 12 | `tests/packaging/test_contents.py:112-118,135` | 发行必需文件逐个列出 | 应用规则替代 |

Core 节点少两项（无命令表/presentation），但仍需 1、2、6、11、12 与测试，共 5 处。

### 2.2 已有的派生机制（可直接复用，不要另造）

- `scripts/api_inventory.py` → 生成 `docs/api/inventory.json`，已有"生成物提交 + 检查"的先例。
- `scripts/siril_locales.py --check` → 中文节点翻译的生成与漂移检查。
- `scripts/check_node.py` → 单节点契约 + 聚焦测试的统一入口，可扩展而非替换。
- `tests/nodes/siril_schema.json` → Schema 快照比对已存在，只缺生成器。

结论：不需要新基础设施，只需要把上述脚本合并成一个节点目录生成器，并让注册表与清单从声明派生。

## 3 目标形态

```
extension/{core,siril}/nodes/<name>.py      单一来源：NodeDefinition 声明
        │
        ├─ registry            ← 派生（发现或生成）
        ├─ locales/zh          ← 派生（现有 siril_locales.py 扩展到全部节点）
        ├─ docs/modules/nodes.md ← 派生（标记块内生成，人工说明段落保留）
        ├─ tests/nodes/*.json  ← 派生（Schema 快照）
        ├─ packaging 清单      ← 规则替代逐文件罗列
        └─ check_node 测试映射 ← 按约定推导，删掉三张表
```

人工维护面收敛为：节点模块、行为测试、（仅新命令时）`command_table.py` 一行。

与之配套的数据流契约（2026-12-08 确认，见 `docs/modules/workflow.md`）：节点之间只传引用（素材 UUID 或绝对路径），像素在处理节点使用点才打开；只有改变数据归属或可用范围的操作（入库、汇集、提取、结果固化）才复制内容。因此节点实现不需要搬运数据的代码，`execute` 保持在解析与校验的量级。

## 4 分阶段实施

### P1 派生清单与生成器（低风险，先做）

新增 `scripts/node_catalog.py`：

- 输入：`extension/core/bundle.py` 与 `extension/siril/bundle.py` 暴露的节点类（与宿主注册同一来源，避免另开一条读取路径）。
- 输出（`--write`）与校验（`--check`）：
  - `docs/modules/nodes.md` 的节点表（表格区域用 `<!-- generated: nodes -->` 标记包裹，前后人工段落不动）。
  - `tests/nodes/siril_schema.json`（全量节点）。
  - `locales/zh/nodeDefs.json`（合并 `siril_locales.py` 的职责，脚本随之删除）。
  - 发行文件清单（`tests/packaging/test_contents.py` 改为按规则校验：`extension/*/nodes/*.py` 必含、不得出现未登记模块）。
- 同步删除 `tests/nodes/test_registration.py:150-163` 的 66 项字面量，改为"注册集合 == 快照键集合"；保留 AutoStretch、BadPixelRepair、grey_flat 等特殊断言。

验收：改动任一节点的 tooltip 后不运行 `--write`，`--check` 必须失败并指出具体文件与行；运行后无差异。

### P2 注册表派生（中风险）

`extension/siril/registry.py` 的 66 行 import 与 `NODE_DEFINITIONS` 元组改为派生：

- 方案 A：包发现 + 声明属性过滤（模块导出 `DECLARATION` / `DEFINITION` 即登记）。
- 方案 B：生成式登记文件，`--check` 保证与目录一致。

两者都能做到"新增节点不改 registry"。区别在于公共面控制：A 靠导入即注册，B 靠生成物审查。倾向 B——登记结果仍在 diff 里可见，符合本项目"发行面显式"的偏好。

### P3 命令元数据归并（与暂缓 Feature 重叠）

把 `command_presentation.py` 的 `PRESENTATION`/`GROUPS` 与 `commands.py` 的 `COMMANDS` 条目内联进节点模块，`Command` 只保留 CLI 语法与前置条件。完成后 `commands.py` 退化为"命令表 → describe()"的薄层。

这一步等于 [节点接口单轨迁移](../../../completed/refactor/2026-12-06_节点接口单轨迁移/log.md) 的 R4/R5，也是该项暂缓工作中 64 个节点迁移的必要前置。**是否合并实施必须由用户决定**，见 D3。

### P4 脚手架（可选，最后做）

`scripts/new_node.py --kind core|siril --id <ID> --command <cmd>` 生成模块与测试骨架，随后运行 `node_catalog.py --check` 与 `check_node.py`。

只有在 P1–P3 落地后仍存在 3 个以上手工步骤时才有价值；若 P1–P3 已把成本压到 2 个文件，则不做，避免维护第三份模板。

### P5 计量

用一个真实的新节点走完整流程并记录：改动文件清单、命令耗时、`--check` 触发情况，填回第 1 节表格。规划是否成立以这次实测为准。

## 5 与暂缓 Feature 的关系

| 项 | 节点快速注册规划 | 节点接口单轨迁移（暂缓） |
| --- | --- | --- |
| 目标 | 降低新增节点的登记成本 | 消除 64 个 Siril 节点的旧声明双轨 |
| 交集 | P3 的命令元数据归并 | R4/R5 的注册与元数据同步 |
| 可复用 | 生成器、派生清单 | 双轨盘点结论（64 旧 / 2 新、25 处 catalogue_overrides） |
| 冲突风险 | 若先做 P3，等于启动了暂缓项的实施 | 若先做迁移，本规划的 P2/P3 判据会随之改变 |

处理方式待用户选择（D3）：合并为一条实施线，或先做 P1/P2（不碰 64 个节点文件），把 P3 留给暂缓项。

## 6 验收场景

- **S1 新增节点成本实测**：按文档步骤新增一个 Core 节点与一个 Siril 节点，记录编辑文件数与人工清单数；Siril ≤3、Core ≤2、清单 0。
- **S2 漂移检测**：只改声明不运行 `--write`，`node_catalog.py --check` 失败并定位到具体产物。
- **S3 存量零回归**：71 个节点的 Schema、中文翻译、文档表格与迁移前逐项一致；`tests/nodes`、`tests/integration`、前端、打包、`ruff` 全通过。
- **S4 文档可导航**：新增/修改的文档链接通过 `tests/packaging/test_document_navigation.py`。

## 7 待决定事项

| 编号 | 事项 | 选项 | 倾向 |
| --- | --- | --- | --- |
| D1 | 覆盖范围 | A 仅新节点；B 全量派生（存量 71 个也在生成链内） | B（快照与文档本就全量） |
| D2 | 注册表形态 | A 包发现；B 生成式登记文件 + `--check` | B |
| D3 | 是否与暂缓的单轨迁移合并 | A 合并；B 先做 P1/P2，P3 留给暂缓项 | 需用户决定 |
| D4 | 生成物 | A 提交 + `--check`；B 检查时生成 | A（沿用 `api_inventory.json` 先例） |
| D5 | 脚手架 | A 做 `new_node.py`；B 不做 | B（先看 P1–P3 后的实测） |
| D6 | 文档生成方式 | A 整页生成；B 标记块内生成 | B（保留人工说明段落） |
| D7 | 节点间数据传递 | A 只传引用（路径/UUID），入库与工作集才复制；B 像素随节点传递 | **A，已确认（2026-12-08）** |

## 9 实施状态（2026-12-08）

已按"先走通 `extension/core`"落地 P1 的 Core 部分，Siril 侧尚未开始。

| 环节 | 改前 | 改后 | 证据 |
| --- | --- | --- | --- |
| 中文翻译 | `locales/zh/nodeDefs.json` 中 5 个 Core 条目手写，与声明文案已出现差异 | 由 `scripts/node_locales.py` 从声明生成，`--check` 锁定 | 生成后与仓库内容零差异；`uv run python -m scripts.node_locales --check` 通过 |
| 发行清单 | `scripts/release.py` 与 `tests/packaging/test_contents.py` 各自逐文件列举 Core 模块 | 从 `extension.core.nodes.registry` 派生 | `tests/packaging` 相关用例通过 |
| 文档节点表 | 无校验，新节点容易漏行 | `tests/nodes/test_registration.py` 新增用例要求每个注册节点在 `docs/modules/nodes.md` 出现 | `tests/nodes` 19 passed |
| Core 包离线可导入 | 只能在宿主包名下导入（`....astrophoto`） | `extension/core/_dependencies.py` 按 `__package__` 解析两种包根，与 `extension/siril/_dependencies.py` 同构 | `uv run python -c "from extension.core.nodes.registry import NODE_DEFINITIONS"` 通过 |
| Core 节点模块的宿主导入 | 可用 | 可用（预览/声明行为不变） | 重启宿主后 `/object_info` 中 5 个公共节点均在，节点总数 1136 |

新增一个 Core 节点的成本从 5 个文件降到 3 个：节点模块、`extension/core/nodes/registry.py` 的一行、`docs/modules/nodes.md` 的一行；翻译与发行清单不再手写。

尚未做的部分：注册表自动派生（D2）、Siril 侧复用同一套生成器、命令元数据归并（P3）、脚手架 `new_node.py`（D5）。

## 10 不做的事

- 不引入外部模板引擎或代码生成框架；生成器只用标准库与现有脚本风格。
- 不改节点 ID、端口、参数、分组与既有工作流兼容性（沿用暂缓项的 R3 约束）。
- 不为"未来可能的动态注册"设计插件机制；节点集合仍在包内、发行时确定。
- 不在本规划阶段修改任何业务代码；P1 起才动实现。
