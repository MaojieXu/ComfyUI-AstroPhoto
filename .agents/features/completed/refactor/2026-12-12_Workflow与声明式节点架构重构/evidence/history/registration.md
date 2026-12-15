# 节点接口与扩展注册层重设计

> 合并前的历史记录。仅调整文档导航。当前决策与验收以[统一设计日志](../../log.md)为准。文中旧路径和“当前”均指记录当时。

## 当前状态

- 状态：2026-12-12 已按用户决定恢复，由 [Core 声明式节点与 Preview 重构](core-preview.md) 统一承接 R1–R5、Q1–Q5、S1–S4。本记录保留原始需求、候选方案和验收基线，不单独实施或验收。未改业务代码。

### 暂缓时的记录（历史）
- 暂缓原因：接口与注册层的候选方案（A/B/C）与五个待确定事项需要用户拍板，尚不具备实施条件；归档时本 Feature 未产生任何代码或文档变更。
- 恢复条件：用户确认 Q1–Q5 后，将目录移回 `.agents/features/active/refactor/`，先按当时的源码布局重新核对「现状基线」，再继续。
- 目标与范围：重新设计节点声明接口（`astrophoto/workflow/node_definition.py`）与 extension 层的节点注册方式和装配形态（`extension/<id>/bundle.py` 及其注册表），使新增节点只改声明文件与所属分组登记；schema、中文资源、文档表、Schema 快照、测试映射、发行清单从声明派生。范围的判据是「以后能快速注册节点，并进行使用」。
- 当前进度：现状盘点完成（见「方案与决策」的现状基线），迁移与注册层改动均未开始。
- 剩余工作：确认方案与范围后，先统一声明单轨，再改 extension 注册形态，最后改派生链路并同步测试与文档。
- 待决定事项：见「方案与决策」的 Q1–Q5。

## 当前需求

- R1（2026-12-11 用户提出，方向已确认，方案未确认）：重新设计对外提供的节点接口，以及今后在 extension 层的节点注册方式；目的是以后能快速注册节点并进行使用。
- R2（沿用 2026-12-05 用户已确认、至今未实施）：全部 Siril 节点迁移到公共声明接口，不保留长期双轨。来源 [节点接口单轨迁移](../../../../../completed/refactor/2026-12-06_节点接口单轨迁移/log.md) 的 R1–R5。
- R3（待用户确认）：快速注册的量化判据。拟定：新增一个 Siril 节点需要人工编辑的文件不超过 3 个（节点模块、所属分组登记、可选测试映射），Core 节点不超过 2 个；其余派生物由脚本生成或由检查脚本校验，人工同步清单为 0 处。
- R4（待用户确认，默认沿用既有约定）：节点 ID、端口、参数、默认值与分组保持不变，既有工作流继续可加载执行。历史记录中此项一直被列为硬约束，本次接口重设计未获豁免。
- R5（待用户确认）：extension 层的节点登记保持显式单点，不改为目录扫描自动发现。依据是已完成的 [业务节点显式注册与离线翻译](../../../../../completed/refactor/2026-11-28_业务节点显式注册与离线翻译/log.md)。

## 方案与决策

### 现状基线（2026-12-11 静态核对，未运行测试）

- 节点总数 71：Core 5 个（`extension/core/nodes/`），Siril 66 个（`extension/siril/nodes/`），与 `docs/modules/nodes.md:3` 一致。
- 声明双轨：只有 `extension/siril/nodes/asinh.py`、`autostretch.py` 使用公共 `astrophoto/workflow/node_definition.py`；其余 64 个 `from ..node_definition import NodeDefinition`，使用 `extension/siril/node_definition.py` 的旧记录类型（`command`、`node_id`、`locale: dict`、`load`、`catalogue_overrides`）。
- 双轨的过渡点：`extension/siril/registry.py:5` 导入旧类型，`:73-87` 的 `_registered_declaration` 把 2 个新声明包装回旧类型，`NODE_DEFINITIONS`（`:87`）66 项中前 2 项经该适配。
- 注册装配链路：`__init__.py` → `AstroPhotoExtension(extensions=(SirilBundle(),))` → `astrophoto/host/extension.py:get_node_list()` = `extension/core/bundle.node_types()` + 各 extension 的 `node_types()`；Core 由 `extension/core/nodes/registry.py` 的 5 项元组给出，Siril 由 `extension/siril/registry.py` 的 66 项元组给出。
- 分组与顺序：Siril 的节点分组由 `extension/siril/command_presentation.py` 的 `PUBLIC_WORKFLOW_GROUPS` 定义 16 个分组及命令归属，节点与命令是多对一（如 `calibrate`/`bad_pixel_repair`、`register`/`stack`、`subsky`）；旧声明通过 `command` 字段取 `COMMANDS[command].describe()` 得到 category。
- 已派生的部分：`scripts/node_locales.py` 已从两个注册表取 `definition.locale` 生成 `locales/zh/nodeDefs.json` 与 `main.json` 的 nodeCategories；`scripts/release.py` 与 `tests/packaging/test_contents.py` 的 Core 清单已按注册表派生。
- 仍需手工维护的清单：`extension/siril/registry.py` 的逐条导入与元组顺序、`extension/siril/command_presentation.py` 的分组命令串、`tests/nodes/siril_schema.json` 快照、`scripts/check_node.py` 的 `NODE_TESTS`/`BACKEND`/`FRONTEND` 映射、`docs/modules/nodes.md` 的 71 行表。旧声明还要求把同一份中英文文案在 `define_schema()` 与 locale dict 各写一遍。
- 历史结论：新增一个 Siril 节点需人工编辑 9–12 个文件，其中 6 处是同一信息的平行清单。来源 [节点快速注册规划](../../../../../abandoned/research/2026-12-08_节点快速注册规划/log.md)。

### 候选方案（待用户选择，尚未实施）

- 方案 A：声明单轨化。64 个旧节点改写为公共 `DECLARATION`，删除 `extension/siril/node_definition.py` 与 `_registered_declaration`。这是 R2 的直接落地，也是 B/C 的前置条件。
- 方案 B：注册单点化。每个 extension 在一个文件中声明自己的有序分组与成员（拟定 `extension/<id>/nodes/groups.py`），`registry.py` 与 bundle 的 `node_types()` 从该结构派生，不再逐条 import 每个节点模块；Core 与 Siril 使用同一形状。新增节点时只在这里增加一行成员登记。
- 方案 C：派生物单源。分组命令串、Schema 快照、文档节点表、`check_node.py` 的节点测试映射、发行清单统一从声明与分组结构派生，保留既有 `--check` 入口（`scripts/node_locales.py --check`、`docs/modules/nodes.md` 校验、快照比对），不新建基础设施。命令元数据仍留在 Siril 侧，公共 `NodeDefinition` 不添加 Siril 专有字段。
- 与既有记录的差异：本 Feature 不再单独追求「迁移」，而是把迁移作为「接口与注册层重设计」的一部分；`节点快速注册规划` 已放弃的 P1–P5 分阶段计划不自动沿用，需在方案确认后重新排期。

### 待确定事项

- Q1：分组登记落在 `extension/<id>/nodes/groups.py`，还是并入 `bundle.py`／`registry.py`？前者让节点目录自持分组，后者文件更少。
- Q2：是否接受在分组登记里为每个节点写一行成员（显式单点），而不做目录扫描自动发现。建议接受，见 R5。
- Q3：旧声明的 `command` 字段（节点到 Siril 命令的绑定）在单轨化后放在节点模块常量还是分组登记。建议放节点模块，避免分组文件承担命令知识。
- Q4：本次是否一次性迁移全部 64 个节点，还是先按 2–3 个分组试点并在验证后继续。一次性迁移成本高但能立即删除双轨。
- Q5：R3 的量化上限（Siril ≤3、Core ≤2 个文件）是否接受为验收判据。

## 验收场景

### S1：新增节点成本（关联 R1、R3）

- 前置条件：方案 A、B、C 按确认范围实施完成。
- 操作与输入：按现有文档步骤新增一个 Siril 节点与一个 Core 节点。
- 预期结果：Siril 节点人工编辑文件 ≤3 个，Core ≤2 个；人工同步清单 0 处；`scripts/node_locales.py --check`、Schema 快照与文档表检查通过或由生成脚本一次更新。记录实际文件清单。
- 当前验证：**未执行**。

### S2：双轨消除（关联 R2）

- 前置条件：方案 A 完成。
- 操作与输入：`rg -l 'from \.\.node_definition import' extension/siril/nodes/`、`rg -n 'extension/siril/node_definition'`、`rg -n '_registered_declaration'`。
- 预期结果：前两条在源码、脚本、测试、文档中返回 0；`NODE_DEFINITIONS` 不再包含包装项；`tests/packaging/test_contents.py` 不再把旧模块列为发行必需文件。
- 当前验证：**未执行**。现状 64 个旧声明 / 2 个公共声明。

### S3：契约与工作流兼容（关联 R4）

- 前置条件：迁移前后各生成一次节点目录、翻译资源与 Schema 快照。
- 操作与输入：对比迁移前后 `/object_info` 的节点 ID、输入输出顺序、类型、默认值、category，以及 `locales/zh/nodeDefs.json`。
- 预期结果：全部一致；既有工作流加载后节点与连线不变。
- 当前验证：**未执行**。需先在真实宿主记录迁移前基线。

### S4：注册与派生一致（关联 R1、R2）

- 前置条件：方案 B、C 完成。
- 操作与输入：运行节点注册测试、翻译检查、Schema 快照、文档导航检查与打包内容测试。
- 预期结果：注册集合、分组顺序、翻译资源、文档表、快照与发行清单互相一致；无人工同步遗漏。
- 当前验证：**未执行**。

## 影响文件

- 2026-12-11｜新增｜`.agents/features/active/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md`｜建立 Feature 记录。

- 2026-12-12｜移动并修改｜`.agents/features/paused/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md` → `.agents/features/active/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md`｜按用户决定恢复并关联新记录。

## 关键变化

- 2026-12-11：用户提出重新设计节点接口与 extension 层注册方式，目标为以后能快速注册并使用节点；本 Feature 建立，方向已确认，方案与范围待用户选择。未改动业务代码。
- 2026-12-12：按用户要求归档到 `paused/refactor/`。选择暂缓而非完成或放弃：本 Feature 未实施，方案仍待用户确认，恢复成本低。
- 2026-12-12：本记录「现状基线」中的路径是 2026-12-11 源码布局迁移前的基线。同日迁移把 `extension/core/` 移到 `src/astrophoto_plugin/`、`extension/siril/` 移到 `src/astrophoto_software/siril/`、`frontend/` 移到 `src/frontend/`、`mcp/src/astrophoto_mcp/` 移到 `src/astrophoto/mcp/`，并由根 `__init__.py` 把 `src/` 注入导入路径。恢复本 Feature 时必须按新路径重新盘点，本节的模块路径不再直接可用。
- 2026-12-12 用户指定恢复并由第三个 Feature 统一承接，取代原先等待 Q1–Q5 全部确认才恢复的条件。原提案仍待评估。
