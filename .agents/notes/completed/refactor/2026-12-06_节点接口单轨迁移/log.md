# 节点接口单轨迁移

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**已确认、未实现**（尚无实施排期，未获准改动业务代码）。用户于 2026-12-05 确认「全部 Siril 节点迁移到公共声明接口，不保留长期双轨」，实施至今只完成 2 个试点节点。
- 目标与范围：把 `extension/siril/nodes/` 下全部 Siril 业务节点改用 `astrophoto/workflow/node_definition.py` 的公共 `NodeDefinition` / `DECLARATION`，完成后删除 `extension/siril/node_definition.py` 的旧记录类型与 `extension/siril/registry.py` 的 `_registered_declaration` 过渡适配。
- 当前进度：66 个 Siril 节点模块中 **2 个**使用公共声明（`asinh.py`、`autostretch.py`），**64 个**仍 `from ..node_definition import NodeDefinition`；`extension/siril/registry.py:5` 仍导入旧类型，`:73-87` 的 `_registered_declaration` 仍在，`NODE_DEFINITIONS`（`:87`）66 项中前 2 项经该适配包装。
- 剩余工作：逐类盘点 66 个节点的声明差异（单图/批处理/多输入输出/`with_node_context`/预览候选/`catalogue_overrides`），补公共接口表达力，分批迁移，最后删除旧模块并同步发行清单与脚本。
- 待决定事项：是否继续实施本迁移，或正式保留双轨。`phase-04-decisions.md` 无对应条目（0 命中）；`report-03-development.md:54`（D16）只记录现状、未裁决。三个可选方向见「方案与决策」。
- 记录来源：本 Feature 由第四阶段归档收尾建立，用于承接 `.agents/features/archive/2026-12-05-04-modular-node-interface/PRD.md:28-34` 的已确认决定与 `DEV.md:52-54` 的归档交接；原目录保留在原位未改动。

## 当前需求
- R1（2026-12-05 用户确认，未实现）：全部 Siril 节点迁移到 `astrophoto/workflow/node_definition.py` 的公共声明接口，不保留长期双轨。来源 `.agents/features/archive/2026-12-05-04-modular-node-interface/PRD.md:30`。
- R2（同次确认）：迁移前盘点单图、批处理、多输入输出、特殊执行、预览、错误和结果发布各类节点；公共接口不能表达的能力按实际需求补充，不把 Siril 专有字段塞进共享类型。来源同文件 `:31`。
- R3（同次确认）：保持节点 ID、端口、参数、工作流兼容性、处理行为和输出契约；确需改变用户可见行为时先说明并取得确认。来源同文件 `:32`。
- R4（同次确认）：同步节点注册、目录、翻译生成、调用方、文档和测试；完成后删除 `extension/siril/node_definition.py` 的旧记录类型与 `_registered_declaration` 过渡适配。来源同文件 `:33`。
- R5（同次确认）：Siril 只作为内置能力使用，统一为包内相对导入；同步调整测试、脚本与打包清单。来源同文件 `:34`。

## 方案与决策
- 现状基线（2026-12-06 静态核对，未运行测试）：
  - `rg -l 'from \.\.node_definition import' extension/siril/nodes/` → **64** 个文件。
  - `rg -l 'DECLARATION' extension/siril/nodes/` → **2** 个文件（`asinh.py`、`autostretch.py`），经 `extension/siril/_dependencies.py:17,27` 重导出公共 `NodeDefinition`。
  - `ls extension/siril/nodes/*.py` → 67 个文件，其中 `__init__.py` 1 个、节点模块 **66** 个，与 `docs/domains/node-list.md:3` 的 66 个 Siril 节点一致。
  - `rg -n 'node_definition' extension/siril/registry.py` → `:5`（旧类型导入）；`_registered_declaration` 定义 `:73-87`，`NODE_DEFINITIONS` 定义 `:87`。
  - 旧类型消费者：`scripts/siril_locales.py:8,15`（取 `definition.locale`）、`scripts/check_node.py:10,56`（取 `describe()["id"]`）、`extension/siril/commands.py:161-163`（取 `describe()`）、`tests/packaging/test_contents.py:117`（把 `extension/siril/node_definition.py` 固定为发行必需文件）。
  - `catalogue_overrides` 出现在 **25** 个节点文件、各 1 处（`rg -l 'catalogue_overrides' extension/siril/nodes/` 与 `rg -c` 均为 25），需要映射到公共声明的 `search_aliases`/标题字段。
- 迁移判据：公共声明已能表达节点 ID、分组、中英名称与说明、输入输出、参数、预览配置、`backend`、`with_node_context`（`docs/development/node-interface.md:4-5`），因此逐个节点的差异应落在参数与候选函数上，而不是新增 Siril 专有字段。
- 待用户选择的方向（来自 `report-02-a16-library-modular.md:71` 的 B-02，尚未选择）：
  - A 立项完成迁移：改 64 个节点文件并删除旧模块，成本最高但消除双轨，符合 `AGENTS.md`「删除废弃代码」。
  - B 明确暂不迁移：在 `docs/development/node-interface.md` 记录旧类型仍服务 64 个节点，并把 R1 标为未执行，保留技术债。
  - C 放弃「全部迁移」目标，把公共声明限定为新增节点的接入入口（需用户改需求）。
- 未决事项：本 Feature 不自行选择方向；在用户选择前不修改 64 个节点文件、旧模块、`registry.py`、脚本与发行清单。

## 验收场景
### S1：全部节点使用公共声明（关联 R1、R2）
- 前置条件：66 个节点模块存在，公共声明已覆盖各自所需的参数与执行形态。
- 操作与输入：逐模块改写为 `DECLARATION = NodeDefinition(...)`，并按公共注册入口登记。
- 预期结果：`rg -l 'from \.\.node_definition import' extension/siril/nodes/` 返回 0；`rg -l 'DECLARATION' extension/siril/nodes/` 返回 66；`NODE_DEFINITIONS` 不再包含 `_registered_declaration` 包装项。
- 当前验证：**未执行**。现状 64 个旧声明 / 2 个公共声明（2026-12-06 静态统计，见「方案与决策」）。

### S2：节点契约与工作流兼容（关联 R3）
- 前置条件：迁移前后各生成一次节点目录与翻译资源。
- 操作与输入：对比迁移前后 `commands.py` 的 `describe()` 输出、`docs/domains/node-list.md` 的 71 个节点行、`locales/` 中文资源与既有工作流的节点 Schema。
- 预期结果：节点 ID、端口、参数、默认值、分组、中英名称与说明一致；既有工作流可加载执行。
- 当前验证：**未执行**。`docs/domains/node-list.md:3` 的 71 个节点与 `registry.py:87` 的 66 项 + `nodes/` 5 个公用节点一致这一前置条件已静态核对。

### S3：旧模块删除与消费者同步（关联 R4、R5）
- 前置条件：S1 完成且无节点再导入 `extension/siril/node_definition.py`。
- 操作与输入：删除 `extension/siril/node_definition.py` 与 `registry.py:73-87`，同步 `scripts/siril_locales.py`、`scripts/check_node.py`、`extension/siril/commands.py`、`tests/packaging/test_contents.py:117`、`docs/development/node-interface.md:3`。
- 预期结果：`rg -n 'extension/siril/node_definition'` 在源码、脚本、测试、docs 中返回 0；打包内容测试通过；翻译生成与节点目录生成仍可用。
- 当前验证：**未执行**。`tests/packaging/test_contents.py:117` 目前仍把旧模块列为发行必需文件，是删除前必须先处理的门禁点。

### S4：声明与注册入口的目录归属（关联 R4、R5；并入自原 `2026-12-05-04-modular-node-interface`，历史标识）

- 前置条件：当前工作树；ComfyUI 使用顶层 `nodes.py`。
- 操作与输入：核对公共声明实现位置、注册入口与宿主可装配的处理 Bundle 数量。
- 预期结果：声明在 `astrophoto/workflow/node_definition.py`、注册入口在 `nodes/registry.py`、Siril 侧经 `extension/siril/registry.py` 显式登记；把可离线导入的声明放进 `nodes/` 的名称冲突不发生；宿主只装配单个可选处理 Bundle，不把多 Bundle 视为现成能力。
- 当前验证：**未执行**；静态核对历史记录中的目录选择理由与 `docs/development/node-interface.md:3` 的结果描述，迁移后需复测。
- 未覆盖：其他能力模块的中文资源生成仍只消费 Siril 注册表、试点候选预览未统一，转由 `2026-12-06_节点声明接入统一翻译生成与候选预览` 承接。
- 来源：`archive/2026-12-05-04-modular-node-interface/DEV.md` 与 `PRD.md` 的已确认试点段；本 Feature 已承接其全部节点迁移主体。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`｜按 feature-lifespan 六章节建立本 Feature，承接 2026-12-05 已确认、未实现的全量节点迁移决定与本次静态计数；未改动任何业务代码。
- 2026-12-06｜核对（未改动）｜`extension/siril/nodes/`（66 个节点模块）、`extension/siril/node_definition.py`、`extension/siril/registry.py`、`extension/siril/_dependencies.py`、`scripts/siril_locales.py`、`scripts/check_node.py`、`extension/siril/commands.py`、`tests/packaging/test_contents.py`｜只读统计双轨范围，用于本日志的计数与消费者清单。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-05：用户确认全部 Siril 节点迁移到公共声明接口、不保留长期双轨，并确认迁移前盘点各类节点、保持节点契约、同步注册与文档测试、完成后删除旧记录类型与过渡适配（原记录 `.agents/features/archive/2026-12-05-04-modular-node-interface/PRD.md:28-34`）。当时 R1 仍记为开发中，试点只完成 AutoStretch 与 Asinh。
- 2026-12-06：第四阶段归档收尾静态统计双轨现状——64 个节点模块仍用旧 `NodeDefinition`，2 个使用公共声明，`_registered_declaration` 仍在，旧模块仍被发行清单固定。据此建立本 Feature 记录「已确认、未实现」，不自行选择迁移或保留双轨的方向。
- 2026-12-06：核对到 `phase-04-decisions.md` 无本主题条目、`report-03-development.md:54`（D16）只记录现状未裁决，因此「正式保留双轨」与「完成迁移」两类决定目前均无记录。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-06_节点接口单轨迁移` → `completed/refactor/2026-12-06_节点接口单轨迁移`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`docs/README.md` 仍把「节点接口单轨迁移」列为已确认目标、未实施。
- 已完成与证据：本文件记录 2026-12-05 用户确认单轨目标与 2 个试点节点已迁移。
- 未完成与遗留：66 个节点的声明差异盘点、公共接口表达力补齐与分批迁移未完成；`extension/siril/node_definition.py` 旧接口未删除
- 未执行验证：按迁移面运行节点注册测试未执行
- 承接：与 `completed/refactor/2026-11-28_业务节点显式注册与离线翻译`、`completed/research/2026-12-07_公共节点系统设计` 同方向，后续承接待定
