# 自动拉伸节点精简 — DEV

## 开发进度
| 需求 | 状态 | Chat | 下一步 |
| --- | --- | --- | --- |
| R1 — 自动拉伸节点内容 | 已实现 | @chat1 | 真实宿主视觉检查及收尾测试 |

## 测试收尾修复

- R21、R25–R30 已实现：`extension/siril/node.py` 和 `nodes/scientific.py` 使用实际宿主的可选输出阻断类型。固定索引与 `astrophoto_paths` 保留，`tests/conftest.py` 对齐宿主模块位置。
- R28–R29 已实现：`extension/siril/stacking.py` 修复显式归一化模式下快速归一化和 RGB 背景均衡的参数映射。更新 `tests/backend/test_siril.py` 与 `docs/domains/siril.md`。
- R23、R28、R34 已实现：`astrophoto/storage/{cache,runtime,node_results,paths}.py` 在启动时建立默认缓存身份，并对 Windows 瞬时发布、清理冲突限次重试；`astrophoto/core/config.py`、`extension/siril/{session,software}.py` 复用同一重试边界。更新 `tests/backend/{test_node_results,test_siril,test_storage,test_storage_init}.py` 与存储、Siril 文档。
- R31–R33 已实现：`frontend/src/features/nodes/NodeTree.tsx` 使用通用编号分类顺序，移除 Siril 名称特判。更新 `frontend/tests/components/NodeCatalog.test.ts`、`docs/architecture/frontend.md` 并重新构建前端资源。

## 实施方案
### R1 — 自动拉伸节点内容
- 复用原生节点参数及现有预览、比较面板；比较面板已有用途及参数帮助，单色 RGB 禁用已有实现。
- 已完成：自动拉伸不再挂载命令详情；其他节点保持现有说明。预览、状态及按钮继续复用现有实现。
- 修改记录：@chat1 修改 extension/siril/frontend/SirilNodes.tsx、frontend/tests/components/ScientificNodes.test.ts、docs/domains/siril.md，并构建 js/main.js 和 js/assets/main.css。
- 遗留：候选预览文案、工具提示清晰度与真实宿主视觉表现待进一步验收；不把未核实的文案调整作为已完成。

### R2 — 阴影裁剪调节
- 状态：已实现；@chat1。
- 为原生浮点 Widget 明确提供浮点数可表示范围，避免宿主默认 0 和 2048；不改变后端业务校验。
- 修改记录：extension/siril/node.py、tests/conftest.py、tests/nodes/test_registration.py、docs/domains/siril.md。
- @chat1 将容易复发的 CLI 参数映射问题提炼为 .agents/skills/cli-to-node/SKILL.md，并从 AGENTS.md 路由。以目标 CLI 契约为准，Agent 不自行设定数值上下限或默认行为。ComfyUI 省略上下限会采用 0 和 2048，阴影裁剪仅在宿主控件层显式使用有限浮点表示范围，后端参数契约无业务上下限。

### R3 — 节点当前结果
- 状态：已实现；@chat1。
- 已开始：extension/siril/processing.py 使用直接路径读取，预览不再复制输入和计算完整哈希；tests/backend/test_siril.py 修正串联输出身份断言。
- 实现前的缺口：节点当前结果目录及替换、预览复用、下游失效、MCP 契约、移除正式 outputs 及文档；需核验特殊 FITS 与输入不变性。

- @chat1 实现：extension/siril/{node,previews,processing,routes,bundle}.py 和 extension/siril/frontend 让 AutoStretch 的手工调参、队列和下游使用同一份节点结果。路径包含版本 UUID，结果发布后清理上一版本。普通输入由 Siril 直接读取，扩展 HDU 单独准备。
- @chat1 实现：astrophoto/api/{canvas,node_tuning}.py、astrophoto/bundles.py、frontend/src/host/canvasBridge.ts、frontend/src/bundles/types.ts、mcp/src/astrophoto_mcp/tools/{canvas,node_tuning}.py 使用 canvas_apply → node_inspect → node_compare，删除单节点候选写回与历史查询。
- 修改记录：同步 docs/domains/{siril,workflow}.md、docs/api 契约及生成清单，更新 tests/backend/test_siril.py、tests/integration/{test_canvas_api,test_siril_api}.py、frontend/tests/components/ScientificNodes.test.ts 和 frontend/tests/host/{siril-host.mjs,sirilPreviewApi.test.ts}，构建 js/。


---

## 合并来源：2026-11-28-01-document-contract-governance

# 文档体系与契约治理 — DEV

## 开发进度
| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R4 — 实施与迁移 | 已实现 | 长期文档、入口、生成器和归档已完成 |
| R5 — 验证 | 已实现 | 已完成适用的静态、链接和运行时清单检查，范围见 TEST |

## 实施方案
- 保留现行需求与实际行为；阶段性调查和 Feature 原文完整归档并重定位引用。整理长期知识到其责任文档，避免以报告替代重构。
- 保留本次开始前工作树的未提交修改。文档与测试的结构性调整不改业务逻辑。

## 遗留问题
- 本次迁移和跨边界内容已核对；无法由现有证据确定的事项见“未确定与后续核实”。

## 迁移记录
- 原前端设计规范完整保存在归档的 frontend-host-alignment Feature 中，长期有效的规范迁至 docs/architecture/frontend.md；组件与交互仍以当前实现和获准方案为依据。
- 四份阶段性架构调查保存在归档的 contract-governance Feature 中；明确可从现行需求、实现和活动 Feature 核对的责任、数据流和工程规则分别写入架构、领域、API 和 AGENTS。调查中的建议和候选不自动升级为设计。
- 两个指定 Feature 整体归档，保留原始未完成事项与测试范围；不把归档当成代码治理或前端治理完成的证明。

## 未确定与后续核实
- 机器可读 MCP 输出 Schema 多为宽泛 object；不得凭空推断完整响应字段，需对照生产者、消费者与行为测试逐工具补充。
- Desktop 端口锁、真实第二物理卷、跨平台 Siril 子进程强杀清理等的覆盖需以实际环境重新验证；历史模拟结果不能外推。
- 原产品文档中待调研的宿主安装及版本差异、PixInsight 调用、科学类型、观测地数据、sqlite-vec、客户端 Skills 支持与多用户隔离等事项保留为后续研究，不是已确认实现契约。

## 知识与迁移核对

| 来源 | 处理及权威位置 |
| --- | --- |
| 原 AGENTS、根 README | 保留全局约束和工作纪律；补充来源权责与冲突处理，修正入口状态，链接 docs 导航。 |
| 原 DESIGN_SYSTEM | 全文及历史证据保存在前端 Feature 归档；当前宿主、状态、组件、主题和交互规则迁入 `docs/architecture/frontend.md`，Skill 和入口更新。 |
| 原 architecture/overview | 总览保留系统组成、装配和核心数据流；Bundle/宿主生命周期移至集成，状态及组件移至前端，路径语义移至工作流，业务不变量分别由现有领域和 API 承担。 |
| 四份架构调查 | 原文及引用重定位至 contract-governance Feature 的 assets；有现行设计或源码依据的职责、生命周期与工程治理进入 AGENTS、ownership 和相关领域。建议、历史清单与未完成事项保留为历史，不当作现行契约。 |
| 产品、存储、素材、设备、Siril | 保留现行目标和不变量、明确职责；工作流来源和聚合迁入 workflow，Siril CLI 配置迁入集成，Siril HTTP 操作迁入 HTTP 契约。历史运行记录退出 docs。 |
| HTTP 与 MCP | 操作、结果、错误归 contracts；HTTP 示例重命名为 examples；实际 105 个 HTTP 注册全部纳入文档覆盖检查；分类 Schema 和路由通过清单生成。MCP 集成只概述进程、发现、部署及产品 Skill，操作指向契约。 |
| 开发、发布 | 环境与命令保留 setup，测试责任归 testing，发布归 publishing；历史发布检查和单次测试记录退出 docs。 |
| 两项指定 Feature | 原目录、需求、实施、测试及资源完整迁入 archive；归档不等于完成，原缺口继续保留。 |

## 最终文档树

```text
AGENTS.md / README.md
docs/
  README.md
  product/requirements.md
  architecture/{overview,ownership,frontend}.md
  domains/{storage,assets,equipment,siril,workflow}.md
  api/README.md, inventory.json
    http/{README,contracts,routes,examples}.md
    mcp/{README,contracts,examples,connection,equipment,equipment_groups,library,projects,canvas,workflow,node}.md
  integrations/{comfyui,mcp,siril}.md
  development/{setup-and-testing,testing,publishing}.md
.agents/
  skills/（可复用方法）
  features/2026-11-28-01-document-contract-governance/（本次记录）
  features/archive/（指定 Feature 和历史原文）
```


---

## 合并来源：2026-11-28-03-asset-node-simplification

# 素材节点精简 — DEV

## 开发进度
| 需求 | 状态 | Chat | 下一步 |
| --- | --- | --- | --- |
| R6 — 素材节点内容 | 已实现 | @chat1 | 用户查看界面 |

## 实施方案
### R6 — 素材节点内容
- 复用宿主控件与选择器，移除手动路径入口。
- @chat1：修改 frontend/src/host/fitsSource.tsx、frontend/src/i18n/locales/{zh,en}/sidebar.json、frontend/tests/components/SourceSync.test.ts、docs/domains/siril.md，构建 js/main.js 和 js/assets/main.css。

## R7 调参预览连续显示
- @chat1 已实现：extension/siril/frontend/SirilNodes.tsx 保留同一输入最近成功图片并管理释放；frontend/src/features/nodes/preview/Inspector.tsx、inspector.css 展示更新状态与淡入；失败可使用现有刷新按钮。
- 测试修改：frontend/tests/components/ScientificNodes.test.ts。

## R8 Siril 文件路径端口
- @chat1 开发中：extension/siril/node.py、commands.py、nodes/scientific.py、scripts/siril_locales.py、locales/zh/nodeDefs.json 将三个单图像节点及选择文件节点统一命名，并区分六个双图像命令的输入和参考文件；docs/domains/siril.md 同步。
- 仍待开发：fftd、ffti、通道提取、坏像素列表、StarNet 等已调查命令的角色化多文件输入输出；继续逐项核对其余命令，不能将显示名称调整视为完整适配。

## R9 Siril 流程分类
- @chat1 已实现：extension/siril/command_presentation.py 映射全部命令，数字前缀用于宿主流程排序；frontend/src/features/nodes/NodeTree.tsx 保证原始及字母排序模式的流程顺序；生成 locales/en/main.json、locales/zh/main.json 及 locales/zh/nodeDefs.json。
- 同步 docs/domains/siril.md、tests/nodes/test_registration.py、frontend/tests/components/NodeCatalog.test.ts、frontend/tests/host/siril-presentation.mjs。

## R10 移除文件与序列节点
- @chat1 已实现：extension/siril/commands.py、node.py 移除节点注册和命令目录入口，保留其他节点需要的会话执行能力；command_presentation.py 调整目录，scripts/siril_locales.py 与 locales/{en,zh}/main.json、locales/zh/nodeDefs.json 更新翻译。同步 docs/domains/siril.md、tests/nodes/test_registration.py、tests/integration/test_siril_api.py、frontend/tests/components/NodeCatalog.test.ts 与 frontend/tests/host/{siril-host,siril-presentation}.mjs。

## R11 导出坏像素图
- @chat1 已实现：extension/siril/node.py、processing.py、session.py 专用端口及直接读取、节点当前 .lst 替换，cosme 文件输入接受坏像素图；extension/siril/frontend/SirilNodes.tsx 隐藏通用命令面板；scripts/siril_locales.py、locales/zh/nodeDefs.json、docs/domains/siril.md、tests/nodes/test_registration.py、tests/backend/test_siril.py 同步。
- Siril 1.4.5 find_hot 两阈值必填，无 CLI 默认或上下限；节点 3/3 参考其校准界面初值，-1 禁用对应检测。Siril 本机两个 -1 同时传入会崩溃，错误传出，不加禁止条件。

## R12 CFA 坏像素自动修正
- @chat1 已实现：extension/siril/{commands.py,node.py,processing.py,command_presentation.py} 单张及批量专用节点，共用参数并以 Siril 直接读取输入、缓存替换结果；frontend/SirilNodes.tsx 移除通用命令界面；scripts/siril_locales.py、locales/zh/nodeDefs.json、docs/domains/siril.md、tests/nodes/test_registration.py、tests/backend/test_siril.py 同步。批量 convert 扫描输入目录支持的图像，不执行 debayer。

## R13 校准与坏像素节点重设计
- @chat1 已实现：extension/siril/{node.py,processing.py,commands.py,command_presentation.py,frontend/SirilNodes.tsx} 提供 13 个专用节点接口、单张/批量受控执行、序列准备和当前结果替换；nodes/scientific.py、frontend/src/host/fitsSource.tsx 提供外部坏像素图选择；scripts/siril_locales.py、locales/zh/nodeDefs.json、docs/domains/siril.md 同步，更新 tests/{nodes/test_registration.py,backend/test_siril.py,integration/test_siril_api.py}。
- Siril fix_xtrans 会忽略部分内部错误返回值，适配器识别明确的不可处理错误并报告失败；真实受支持相机的修复效果仍需数据验证。

## R14 数据输入及坏像素图分类
- @chat1 已实现：nodes/scientific.py 使用 Data Input 分类，坏像素图选择器移动到 extension/siril/node.py 并由 Siril Bundle 管理；extension/siril/frontend/index.ts 同步可用性，frontend/src/features/nodes/NodesPage.tsx、locales/{en,zh}/main.json 更新目录名称；docs/domains/siril.md、tests/nodes/test_registration.py、tests/integration/test_siril_api.py 和 frontend/tests/components/NodeCatalogVisibility.test.ts 同步。

## R15 统一坏像素修复
- @chat1 已实现：extension/siril/{node.py,commands.py,processing.py,session.py,frontend/SirilNodes.tsx,frontend/index.ts} 统一节点、目录契约及结果替换；移除 nodes/scientific.py 坏像素图类型和 frontend/src/host/fitsSource.tsx 坏像素图选择控件；scripts/siril_locales.py、locales/zh/nodeDefs.json、docs/domains/siril.md、tests/{conftest.py,nodes/test_registration.py,backend/test_siril.py,integration/test_siril_api.py} 和 frontend/tests/{components/NodeCatalogVisibility.test.ts,host/siril-presentation.mjs,host/siril-host.mjs} 同步。

## R16 AutoStretch 固定结果路径
- @chat1 已实现：extension/siril/previews.py 移除版本目录及读取者保留逻辑，改为节点目录固定结果；同步 tests/backend/test_siril.py、docs/domains/siril.md、docs/domains/workflow.md。

## R17 文件与文件夹绝对路径入口
- @chat1 已实现：nodes/scientific.py 改为单路径输出并适配整理节点；frontend/src/host/fitsSource.tsx 与 frontend/src/features/assets/AssetsPanel.vue 移除文件夹入口对子帧组的使用；locales/zh/nodeDefs.json、docs/domains/workflow.md、tests/{conftest.py,nodes/test_sources.py,nodes/test_registration.py,integration/test_siril_api.py}、frontend/tests/components/SourceSync.test.ts 同步。

## R18 子帧组存储规则
- @chat1 已实现：astrophoto/database/catalog_models.py 与 models.py 增加子帧组外部目录及成员关联；astrophoto/assets/{imports,direct_import,service,library,catalog,managed_delete}.py 按目录和文件名登记及解析外部引用，复制导入整组选择一个受管目录。
- astrophoto/storage/migration.py 按整组迁移，重试与追加沿用目标；frontend/src/features/assets/ImportAssets.vue、mcp/src/astrophoto_mcp/tools/catalog.py 及 docs/domains/{assets,storage}.md、docs/api/{http/contracts,mcp/contracts,mcp/library}.md、docs/api/inventory.json 已同步。
- 恢复上一轮多改的画布入口和来源选择器。相关验证见 tests/{backend/test_storage.py,backend/test_library_availability.py,integration/test_direct_import.py,integration/test_photography_library.py,nodes/test_sources.py}。
# @chat1 子帧组画布入口

开发中：素材库子帧组复用导入文件夹节点，拖入画布绑定子帧组 ID；节点执行时解析引用目录或工作区目录。涉及 `frontend/src/features/assets/AssetsPanel.vue`、`frontend/src/host/fitsSource.tsx`、`astrophoto/assets/service.py`、`nodes/scientific.py` 和 `docs/domains/workflow.md`。

## R19 通用节点接口首批接入
- @chat1 已实现：`nodes/scientific.py` 共用来源 Schema 和执行入口。`astrophoto/storage/{runtime,node_results}.py` 接管节点目录及启动清理。`extension/siril/{bundle,previews}.py` 将 AutoStretch 的当前 FITS 和 PNG 交给共享结果存储。同步 `docs/domains/{workflow,siril}.md` 与 `tests/{nodes/test_sources,backend/test_siril}.py`。
- @chat1 已实现：`.agents/skills/cli-to-node/SKILL.md` 改为「业务能力转节点」，沿用调用名。以导入文件、导入文件夹和 AutoStretch 为例，说明业务契约、宿主端口、执行适配、结果发布与最小验证，保留参数约束和原生批量原则。
- @chat1 已实现：`.agents/skills/cli-to-node/` 更名为 `.agents/skills/node-develop/`，增加节点方案确认流程，并更新 `AGENTS.md` 入口；此前记录保留当时路径。
- @chat1 已实现：`.agents/skills/node-develop/SKILL.md` 增加工作流取舍、端口命名、说明和合并判断，保留参数契约与原生批量规则。
- @chat1 已实现：`.agents/skills/node-develop/SKILL.md` 补充关联能力组合的评估方法、步骤契约及中间数据判断；保留方案确认和批量规则。
- @chat1 已实现：`.agents/skills/development-optimizer/SKILL.md` 增加可复用决策识别、现有规则覆盖核对与建议证据要求。
### R20 — 整理到文件夹接入通用结果存储
- @chat1：已实现。`nodes/scientific.py` 通过 `NodeResultStore` 发布文件夹，`astrophoto/storage/aggregation.py` 复用已有复制逻辑；移除旧的按任务清理生命周期，并更新 `__init__.py`、`astrophoto/storage/runtime.py`、`docs/domains/workflow.md` 及相关测试。
### R21 — 汇集和提取文件
- @chat1：已实现。`nodes/scientific.py`、`astrophoto/api/storage.py`、`extension/siril/node.py`、`frontend/src/host/fitsSource.tsx`、`frontend/src/styles/fits-source.css`、双语文案及 `locales/zh/nodeDefs.json` 接入节点、目录解析、多选界面和批处理目录回执；工作流及 HTTP 契约同步。
- @chat1：已实现。`nodes/scientific.py`、`frontend/src/host/fitsSource.tsx`、`locales/zh/nodeDefs.json` 统一四个节点端口命名；`frontend/tests/components/SourceLabels.test.ts` 更新动态端口测试。
### R22 — 导入文件夹显示成员
- @chat1：已实现。`frontend/src/host/fitsSource.tsx` 复用目录浏览和子帧组成员 API，`frontend/src/styles/fits-source.css`、中英文文案和 `docs/domains/workflow.md` 同步；`frontend/tests/components/SourceSync.test.ts` 覆盖来源和分页。
- @chat1：文件列表折叠入口复用现有 `DetailAccordion`，更新 `frontend/src/host/fitsSource.tsx`、`frontend/src/styles/fits-source.css` 与组件测试。
- @chat1：提取文件的素材库选择改用与导入节点相同的分页成员 API，复用设计系统复选框和按钮；更新 `frontend/src/api/assets.ts`、`frontend/src/host/fitsSource.tsx` 与 `frontend/tests/components/SourceSync.test.ts`。
- @chat1：提取选择改用 `@comfyorg/design-system` 的 MultiSelect，并在选择变化时直接更新节点值；涉及 `frontend/src/host/fitsSource.tsx`、`frontend/src/styles/fits-source.css` 和组件测试。
- @chat1：移除全选，约束多选控件宽度并使用简短选择提示，避免长文件名撑出节点；涉及 `frontend/src/host/fitsSource.tsx`、`frontend/src/styles/fits-source.css` 和 `frontend/tests/components/SourceSync.test.ts`。
- @chat1：已实现。`nodes/scientific.py` 将汇集输入拆为两组 Autogrow，并注册为可单独执行的输出节点；`frontend/src/host/fitsSource.tsx` 移除说明、设置端口标签并添加宿主按钮，`frontend/src/host/runFileNode.ts` 使用已有上游值仅提交当前节点；更新相关组件和节点测试、`docs/domains/workflow.md`。节点作为输出节点会参与整个工作流的执行。
- @chat1：统一文件夹端口显示名称，更新 `nodes/scientific.py` 与 `locales/zh/nodeDefs.json`。

### R23 — 节点结果缓存生命周期
- @chat1：已实现。`astrophoto/storage/node_results.py` 扩展作用域撤销及发布阻断；`astrophoto/api/scientific.py` 提供统一删除入口；`nodes/scientific.py` 与 `frontend/src/host/nodeResultScope.ts` 接入节点实例作用域；AutoStretch、汇集和提取使用统一入口，关闭存储时清理节点结果。同步 `astrophoto/bundles.py`、`extension/siril/{routes.py,frontend/SirilNodes.tsx,frontend/api.ts}`、`docs/domains/workflow.md`、HTTP 清单和契约及 `tests/backend/test_node_results.py`。

### R24 — Siril 节点业务化重构
- @chat1：开发中。读取当前注册定义，建立 `SIRIL-NODE-INVENTORY.md`：160 个命令节点与 1 个坏像素修复业务节点；列出当前命令语法、接口和批量配对候选。清单不代表已核实 CLI 细节或已确认合并方案。待用户确认具体节点设计后实施。
- @chat1：新增 `SIRIL-CALIBRATION-PROPOSAL.md`，列出首批节点输入输出、命令映射、参数取舍、界面与验证；官方在线稳定版文档为 1.4.4，1.4.5 真实范围及批量条件仍待核实，草案待确认。
- @chat1：从本机 Siril 1.4.5 CLI 采集当前注册命令及坏像素四个底层命令的帮助，保存于 `.artifact/siril-1.4.5-command-help.txt`；仅作为后续核对依据，不代表所有参数范围、实际输出和节点设计已确认。

### R25 — 坏像素修复端口与结果结构
- @chat1：已实现。`extension/siril/node.py`、`processing.py` 使用统一作用域及结果发布；`extension/siril/frontend/SirilNodes.tsx` 复用节点作用域并标记未使用输出，保留连线。`scripts/siril_locales.py`、`locales/zh/nodeDefs.json`、`docs/domains/siril.md`、`tests/nodes/test_registration.py` 和 `tests/backend/test_siril.py` 同步。

### R26 — 合并单张和批量校准
- @chat1：已实现。`extension/siril/{node,commands,processing}.py` 注册合并节点并映射选项、使用统一结果存储；`extension/siril/frontend/SirilNodes.tsx` 接入作用域与输出状态；`scripts/siril_locales.py`、`locales/zh/nodeDefs.json`、`docs/domains/siril.md`、`tests/{nodes/test_registration.py,backend/test_siril.py,integration/test_siril_api.py}` 同步。
- @chat1：已实现。`extension/siril/node.py`、`extension/siril/frontend/SirilNodes.tsx`、`scripts/siril_locales.py` 和 `locales/zh/nodeDefs.json` 统一校准端口命名；`tests/nodes/test_registration.py`、`frontend/tests/components/ScientificNodes.test.ts` 覆盖节点定义及输出状态。

### R26 — 均衡 CFA 平场通道节点适配
- 已实现：按确认方案统一单张输入输出的中英文用途命名，并补充平场均衡及校准选项说明；修改 `extension/siril/node.py`、`extension/siril/command_presentation.py`、`scripts/siril_locales.py`、`locales/zh/nodeDefs.json`。
- @chat1：已实现。`extension/siril/node.py`、`frontend/SirilNodes.tsx` 使用现有节点作用域和统一结果发布；`scripts/siril_locales.py`、`locales/zh/nodeDefs.json`、`docs/domains/siril.md` 及节点与后端测试同步。

### R27 — X-Trans 伪影修复节点适配
- @chat1：已实现。`extension/siril/node.py` 和 `extension/siril/frontend/SirilNodes.tsx` 接入节点结果作用域；`extension/siril/command_presentation.py`、`scripts/siril_locales.py`、`locales/zh/nodeDefs.json` 更新说明和端口；同步 `docs/domains/siril.md` 与 `tests/nodes/test_registration.py`。

### R28 — 配准图像节点适配
- @chat1：已实现。`extension/siril/registration.py` 和 `extension/siril/node.py` 实现配准、结果计数与 Drizzle 权重发布；`extension/siril/frontend/SirilNodes.tsx` 接入状态及宿主警告；`extension/siril/command_presentation.py`、`scripts/siril_locales.py`、`locales/zh/nodeDefs.json`、`docs/domains/siril.md`、`tests/backend/test_siril.py` 和 `tests/conftest.py` 同步。Siril 默认最多检测 2000 星；CLI 未对 pixfrac 给出上下限。独立叠加业务节点与权重联调待验证。
- @chat1：参考帧适配：`extension/siril/registration.py` 解析转换报告及序列帧映射，并分阶段核对自动配准、导出；`extension/siril/node.py`、`frontend/src/host/fitsSource.tsx`、`extension/siril/frontend/SirilNodes.tsx` 接入策略与文件选择；同步本地化、领域文档及定向测试。真实 Siril 及宿主联调待验证。

### R29 — 叠加图像节点
- 开发中：`extension/siril/stacking.py`、`extension/siril/node.py` 接入叠加及剔除图，`extension/siril/frontend/SirilNodes.tsx` 接入控件状态，`scripts/siril_locales.py` 与 `locales/zh/nodeDefs.json`、`docs/domains/siril.md`、`tests/backend/test_siril.py` 同步。Siril 命令解析的归一化初始值与帮助文本不一致；真实配准和 Drizzle 产物联调待验证。

### R30 — 裁剪图像节点
- 已实现。后端与入口见 `extension/siril/cropping.py`、`extension/siril/node.py`、`extension/siril/routes.py` 和 `astrophoto/assets/fits.py`。节点按文件夹中的直接 FITS 成员准备原生序列，检查每帧的边界和 CFA 网格，并用 Siril 规范 TOP-DOWN 行序以匹配预览。Drizzle 权重由叠加消费。
- `extension/siril/frontend/CropRegion.tsx` 和 `cropRegion.css` 接入原尺寸坐标编辑，与 `SirilNodes.tsx`、`frontend/src/host/runFileNode.ts` 连接宿主。同步命令目录、本地化、Siril 领域及 HTTP 接口文档。测试见 `tests/backend/test_siril_crop.py` 和 `tests/nodes/test_registration.py`。

### R31 — 移除旧 Siril 节点
- 已实现。`extension/siril/commands.py` 限定业务节点注册和目录，`extension/siril/node.py` 删除通用节点执行类；同步 `scripts/siril_locales.py` 生成的节点翻译、`docs/domains/siril.md` 和 `tests/nodes/test_registration.py`。

### R32 — 九节点按业务模块组织
- 已实现。`extension/siril/registry.py` 驱动宿主类装配、目录和离线翻译，`node.py` 负责 V3 公共入口，九个节点的定义与命令处理位于对应业务模块。复用 `processing.py` 的脚本执行、检查点和文件发布入口，保留现有结果收录及恢复路径。
- `SirilNodes.tsx` 仅挂载业务所需的专用交互。科学来源、裁剪预览与单节点运行按输出槽消费 `astrophoto_paths`。用实际 Siril 1.4.5 核对并修正配准序列名和按需生成时序。
- 同步 `scripts/siril_locales.py`、`scripts/check_node.py`、两份 Siril 宿主测试、节点 Schema 基线与打包检查。业务入口和验证方式已写回 `node-develop` 和 Siril／工作流领域文档。
- @chat1 已实现：细化 `.agents/skills/node-develop/SKILL.md` 的 Siril 开发流程，明确普通与专用控件范例、单次登记、离线翻译生成、共享执行边界、按输出槽读取结果和定向验证。序列命名、格式及跨节点产物变更按风险用目标软件验证，证据与用户视觉验收分别记录。

### R33 — 校准与叠加分类及参数提示
- 开发中：`extension/siril/command_presentation.py`、`bad_pixels.py`、`calibration.py` 合并分类；`registration.py`、`stacking.py` 与前述业务模块更新中英文提示，`locales/en/main.json`、`locales/zh/{main,nodeDefs}.json` 同步。部分参数场景覆盖和英文与中文语义一致性仍需逐项核对，禁用控件的提示可见性待确认。
- Siril 1.4.5 CLI 帮助由 `.artifact/Siril-1.4.5-CLI-help.md` 移至 `reference/Siril/Siril-1.4.5-CLI-help.md`。
- 发现 `extension/siril/stacking.py` 中归一化分支判断 `normalization not in NORMALIZATIONS` 不可达，导致快速归一化和 RGB 背景均衡参数未传递；尚待修复。用户要求移除节点命令用法，现行前端源码已移除通用挂载，真实界面待确认。

### R34 — Siril 结果预览
- 开发中：`extension/siril/previews.py`、`routes.py` 增加只读显示任务；`extension/siril/frontend/{SirilNodes.tsx,api.ts}` 接入单图、批量和叠加输出选择，复用 `NodePreview`、`Inspector`；`tests/backend/test_siril.py` 增加替身验证，`docs/domains/siril.md` 和 `docs/api/http/{contracts,routes}.md` 同步。
- 正式 FITS 不由显示任务发布或覆盖。工作流恢复目前仅依赖宿主输出回执，结果作用域在运行时恢复时会清理，尚未满足正式结果仍有效时可靠恢复预览的目标；CFA 显示、结果替换后的预览失效、失败时上次结果标识及剔除图默认线性显示均待进一步核对。
- 已实现：`.agents/skills/node-develop/SKILL.md` 补充宿主运行与缓存、预览生命周期、中英文参数情景和参数到实际调用的核对流程，保留既有参数契约和批量规则。

### R35 — Siril 图像翻转
- 已实现：`extension/siril/flip.py` 实现上下／左右翻转并复用单图处理；`extension/siril/registry.py` 登记节点，`extension/siril/frontend/SirilNodes.tsx` 接入结果预览；`scripts/check_node.py`、`tests/backend/test_siril.py`、`tests/nodes/{test_registration.py,siril_schema.json}`、`locales/zh/nodeDefs.json` 和 `docs/domains/siril.md` 同步。

### R37 — 节点双语适配
- 已实现：`nodes/scientific.py`、`extension/siril/` 的 11 个业务模块补充公开输出的英文提示，中文输出提示由 `DEFINITION.locale` 生成至 `locales/zh/nodeDefs.json`；数据输入节点补充中文提示及三处节点描述。`tests/nodes/test_registration.py` 检查业务节点描述与输出提示的双语完整性。
- 已实现：`frontend/src/host/fitsSource.tsx` 按完整 Autogrow 端口键（如 `files.file0`、`folders.folder0`）更新名称与悬停。Siril 的画布和大图复用同一份选项文案，大图读取现有参数说明。补齐绘图节点定义、合并和裁剪参数提示、校准搜索别名及执行失败通知。入口位于 `extension/siril/frontend/{SirilNodes,SingleImagePreview}.tsx`、`extension/siril/frontend/optionLabels.ts`、`frontend/src/main.ts` 及现有节点和前端翻译资源。
- ComfyUI 的原始异常详情和 Siril 日志用于诊断，项目提供本地化失败摘要。涉及 `nodes/`、`extension/siril/`、`locales/`、`docs/domains/node-list.md` 及当前节点注册、前端组件测试。

### R36 — Siril 图像旋转
- 已实现：翻转和旋转的 `extension/siril/{flip,rotate}.py` 由各自业务模块统一定义默认值。`extension/siril/frontend/{SirilNodes,SingleImagePreview}.tsx` 从注册钩子读取 Schema，复用 `frontend/src/features/nodes/preview/nodeParameters.ts` 与 `frontend/src/i18n/nodeDefinitions.ts`。AutoStretch 共用画布参数写入逻辑，保留现有拉伸参数规则。已更新 `docs/domains/siril.md` 和 `.agents/skills/node-develop/SKILL.md`。
- 已实现：更新 `.agents/skills/node-develop/SKILL.md` 的自动预览生命周期及验证流程，修正 `extension/siril/frontend/SingleImagePreview.tsx` 的无输入提示。已核对宿主 `/object_info` 的旋转节点包含默认值和选项；前端参数去重方案仍需核对宿主公开接口及工作流重载。
- 已实现：`extension/siril/frontend/SingleImagePreview.tsx` 在预览可见时对输入及参数变化进行防抖更新，并取消旧任务；`SirilNodes.tsx` 移除 AutoStretch 的手动刷新入口，保留参数重置。同步 `docs/domains/siril.md`。
- 已实现：以 `extension/siril/frontend/SingleImagePreview.tsx` 提供可配置的单图预览，`SirilNodes.tsx` 登记翻转和旋转参数。复用 AutoStretch 工具栏和大图查看器，区分参数编辑、重置与刷新。`extension/siril/{previews,routes}.py` 和前端 `api.ts` 接入单图候选接口；`astrophoto/storage/node_results.py` 支持仅替换预览目录。同步 Siril 领域与 HTTP 接口文档及 `tests/backend/test_siril.py`。
- 已实现：修复 `extension/siril/frontend/SirilNodes.tsx` 中翻转和旋转共用预览在节点加入画布前读取连线，导致工具栏初始化失败的问题。前端构建已更新。
- 已实现：`extension/siril/rotate.py` 实现角度和选项映射，`extension/siril/registry.py` 登记节点并在 `extension/siril/frontend/SirilNodes.tsx` 接入预览；同步 `scripts/check_node.py`、`locales/zh/nodeDefs.json`、节点契约及后端测试、`docs/domains/siril.md`。`SIRIL-CLI-AUDIT.md` 逐条追踪命令覆盖，待核查不等于可独立发布。
- 已实现：`extension/siril/{flip,rotate,previews,routes}.py` 共用正式和候选的命令映射、独立临时预览作业；`extension/siril/frontend/{SirilNodes.tsx,api.ts}` 在展开时根据已有上游及节点参数生成候选，并提供刷新和节点参数重置；`tests/backend/test_siril.py`、`docs/domains/siril.md`、`docs/api/http/{contracts,routes}.md` 和 `docs/api/inventory.json` 同步。
