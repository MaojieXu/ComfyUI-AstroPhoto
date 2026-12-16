# 公共节点系统设计

## 当前状态

- 活动。2026-12-08 按用户要求恢复。[Core 节点 UI 声明式迁移](../../../completed/refactor/2026-12-08_Core节点UI声明式迁移/log.md) 承接 Core 节点的声明、共享 UI 组件与挂载契约。下列实施及调研证据保留原记录。
- 状态：调研与方案讨论中；整体设计尚未获用户确认。
- 目标：简化新增节点的多步骤流程，设计面向全部 AstroPhoto 节点的公共节点系统。
- 当前进度：确认节点单文件、统一声明与周边流程、节点和 extension 分层声明式登记；以 Auto Stretch 走查节点声明、函数和前后端联调，草案见 `autostretch-walkthrough.md`；运行现有 Auto Stretch 相关测试。
- 剩余工作：用 Auto Stretch 完整走查设计，细化声明接口、前后端能力、extension 装配、预览及结果生命周期；核对复杂节点并形成可审阅方案与验收计划。
- 边界：当前只讨论、调查并持续完整记录；用户明确纠正未授权实施，不修改业务代码或进行试点实现。

## 当前需求
- R1（用户确认）：覆盖所有 AstroPhoto 节点，包括现有非 Siril 节点和 Siril 节点；统一节点声明及注册、翻译、目录等周边流程，降低新增节点的工作量。
- R2（用户确认）：每个节点一个文件，集中节点自身的 definition、双语文案、驱动方法、输入输出、参数及参数 helper；节点声明使用哪些公共 UI 组件，如 preview、crop、单点/多点选择和区域选择。具体组件契约和适用范围待设计。
- R3（用户确认）：参数 helper 同时包括参数帮助说明与辅助填写，例如通过选点或选区回填参数。
- R4（用户确认）：节点声明式加入所属 extension 的节点集合；extension 再声明式加入项目 extension 集合。
- R5（用户确认）：预览更新方式由每个节点声明，可按节点选择自动或手动；实现细节和现有行为如何衔接待设计。
- R6（用户确认）：先以 Auto Stretch 检验设计；这是方案走查，并非授权实施试点。
- R7（用户确认）：按 feature-lifespan 持续完整记录需求、讨论、决策、进展和验证；保持已确认、建议及待定事项分明。
- R8（用户提出）：走查 Function 的完整设计及前后端联调，包括 Auto Stretch 节点执行、预览和结果所需契约；具体接口仍待讨论。

## 方案与决策
- 已确认方向：节点文件作为节点自身内容的集中入口，公共机制提供可复用能力；具体声明 API、UI 值绑定、组件生命周期和各层责任尚未定稿。
- 讨论中的方案（未整体确认）：节点声明生成 ComfyUI V3 Schema、翻译、目录和前端能力配置；节点绑定自己的执行方法；公共组件按声明接入。Siril 的软件规则和执行留在对应能力模块。示例代码只是草图，并非最终接口。
- 现状静态调查：`astrophoto/workflow/node_definition.py` 支持双语文本、端口、后端函数、Schema 生成、日志及部分预览声明；`nodes/scientific.py` 和 `nodes/collect_result.py` 的五个通用节点直接实现 V3 类。`extension/siril/registry.py` 当前登记 66 个 Siril 节点，其中 Auto Stretch 和 Asinh 使用公共声明后被包装进旧声明，其他节点使用旧声明；当前观察不是未来设计。
- Auto Stretch 现状：`extension/siril/nodes/autostretch.py` 包含参数、双语帮助、输入输出、执行与预览声明，但目录和翻译仍经 Siril 的旧注册结构；`extension/siril/frontend/SirilNodes.tsx` 特判其手动预览，公共声明写 `parameter_change`，且无 candidate，`astrophoto/workflow/preview/candidates.py` 不会将其作为通用候选预览发现。上述是静态代码观察，不等同于真实界面验收。
- 装配现状：根 `__init__.py` 将 `SirilBundle()` 传入宿主扩展；`extension/frontend-entry.ts` 独立传入前端 `sirilBundle`。统一声明如何映射两端生命周期和组件尚待设计。
- 关联 `.agents/features/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`：涉及已记录的 Siril 公共声明迁移目标；需结合当前实现和用户最新决定明确承接关系。历史记录不自动代表当前设计。
- 待定：声明 API 与数据类型、节点专属代码和公共服务的具体边界、UI 组件清单及坐标和参数绑定契约、预览/正式处理隔离及资源释放、目录与翻译生成、extension 前后端声明关联、迁移兼容和完成标准。应以 Auto Stretch、裁剪、动态输入及批处理等实际形态检验。
- Auto Stretch 节点与函数设计、当前链路、预览复用、正式结果租约、前后端联调场景及未决问题见 `autostretch-walkthrough.md`。示例 API 和联调方案为提案，不表示用户已批准。
- Auto Stretch 文件复杂度分析：`PARAMETERS` 与 `PARAMETER_TEXT_ZH` 分别维护参数和翻译，`parameter_input` 再转为声明；标题等仍来自 `commands`，节点同时承担来源追踪、版本收集、scope、预览复用、正式结果发布和宿主输出包装。公共声明及上下文可承接适合共享的机械工作，但来源追踪、文件版本、预览复用和结果租约的职责不可直接删去；`StorageError` 被捕获后缺少部分来源/版本信息，是否符合追踪契约仍待核对，不能认定为必需行为。上述为基于源码的分析与建议，非已批准实现。
- Auto Stretch 业务内容评估：`PARAMETERS` 和 `PARAMETER_TEXT_ZH` 内有三个参数的双语说明和调整建议，这是用户此前要求保留在节点单文件中的帮助文本；其默认值、`targetbg` 范围和 `rgb_only` 是节点/处理语义。`execute` 内来源身份与哈希、软件版本、工作流、节点 ID、时间和正式发布是追踪与生命周期逻辑，不是用户界面文案；可以研究下沉公共服务并保留职责。`commands.py` 另有单通道参数归一化及 Siril 参数顺序/`-linked` 映射，属于实际业务规则，当前分散在节点外。未决定缩短或删除用户可见帮助文本；具体归属和是否精简文案待用户决定。
- 用户进一步明确关注 `execute` 设计：建议节点函数只表达 Auto Stretch 的处理输入、参数和 Siril 操作；宿主适配层负责上下文、scope、输出包装及中断，公共结果服务负责通用来源信息和 prompt 租约，Siril 服务负责软件版本、处理与预览复用。仅为待讨论职责提案，具体接口及是否适用于其他节点待核查。来源追踪错误回退的现行语义及是否符合契约待确认，不能因简化改变；参数校验、资源和并发保证保留。不得用一个只改名的大函数掩盖依赖与职责。
- 用户明确不希望节点外重新构建一套 Siril API，询问在节点内直接驱动；先前 `siril.process_image`/`AutoStretch` API 示例撤回。现有 `processing.py` 的 `run_script`、`process` 和 `script_target` 可供调查，是否直接复用及与预览、正式结果的衔接待设计；路径、参数、取消、进程和资源边界须保留。
- 用户要求继续精简后明确纠正：**保留节点 `run()`，在函数内直接描述 Siril CLI 命令**；此前助手提出省去 run 并用 `SirilCommand` 声明是误解，不作为设计方向。现有 `processing.run_script` 接收 Siril 脚本命令，`asinh.py` 已有节点函数组织 `load`、处理命令和 `save` 的同类方式；具体如何复用、处理参数与路径、预览复用及结果租约尚待设计。不能执行 Agent 提供的任意 shell，需保留验证、取消和资源责任。
- 用户进一步明确：不要层层打包抽象，在 `run()` 内直接写一套 Siril script；复用现有脚本执行、路径处理和进程管理，不额外构建每个命令的 API。run 的签名、输入/输出准备、预览与正式结果衔接尚待设计。Auto Stretch 的参数类型、范围、单通道 `linked` 语义及结果版本保护仍需保留。
- 用户进一步明确：run 内直接驱动 CLI，其他内容只作为环境依赖传入，例如 CLI 路径、输入输出路径、工作目录；不把节点具体命令包装成另一个 API。具体函数签名、依赖传递方式、输出和资源生命周期待设计；路径、参数验证、中断、进程及预览/正式结果职责仍需端到端核对。
- 用户要求展示几种实现策略：候选为每次调用 CLI 使用脚本文件 `-s file`、每次调用 CLI 用标准输入 `-s -`、复用常驻 CLI 标准输入。三者都在 run 写原生 Siril 脚本，环境依赖传入；前两种按次启动，第三种需要进程生命周期、串行化及中断恢复。现有 `processing.run_script` 使用脚本文件，`resident_preview.py` 使用常驻 stdin；性能与当前行为兼容需实际验证。策略仍待用户选择，不构成实施授权。
- 用户询问常驻 CLI 能否解决冷启动：常驻可避免进程存活时每次重新启动 Siril，但首次启动、失效重启、加载/处理/保存仍有开销；Windows 当前 `PreviewService` 已创建 `ResidentPreview`，对应路径可用于预览及队列处理回退，内存预览另有路径，预览结果也可能被正式执行复用。`ResidentPreview` 使用锁串行执行，失败后关闭，后续调用按需重启；不假设消除所有冷启动，也不能无基准断言加速幅度。是否将其作为新方案统一策略仍未决定。
- 用户提出按软件共享按需启动的进程：首个节点使用时启动并加载环境配置，后续节点共享，空闲一段时间后关闭。当前 `ResidentPreview` 已有按需启动、按 CLI 身份重启、锁及关闭功能，未核实存在空闲自动关闭；预览结果 TTL 不代表进程 TTL。设计需确定空闲计时（进行中与排队请求不关闭）、配置变更与隔离、请求取消及进程失败处理；时长尚未确定，现为讨论方向，无实施授权。
- 用户进一步提出由 extension 控制软件生命周期并在内部适配。调研 Siril 官方 CLI、pySiril、async-siril 和 sirilpy，证据及现有项目对照见 `siril-lifecycle-research.md`。建议公共层只规定应用所需生命周期与协调，extension 管理各自软件和具体通信；不可假设所有软件均支持常驻。该建议及成熟库选型待讨论，未新增依赖。
- 用户认为现有设计过度复杂且未遵循 AGENTS.md；核对后：节点入口聚合来源解析、追踪、软件版本、预览协调、发布及宿主输出，和项目按领域组织业务、适配层处理协议的要求存在职责边界问题。来源/版本读取捕获 `StorageError` 后继续，属于需要核对的静默降级，与避免无依据兜底和吞异常的规则有关，但当前来源追踪失败契约尚未确认；不能仅凭此断言所有捕获均应删除。函数职责和约 40 行规则在 AGENTS.md 中明确标为 P1 独立草稿建议，不应当作已生效强制门禁。
- Siril 目录中可替换的旧节点声明、重复目录/翻译和前端特判，以及须保留或承接的实际职责见 `siril-consolidation-audit.md`；为静态初步审查，不是已批准的删除清单。
- 用户要求先设计 NodeDefinition；字段职责、Auto Stretch 伪代码、运行链和未决事项见 `node-definition-design.md`。属于建议，声明执行方式尚未决定，未获整体批准。

## 验收场景
### S1：Auto Stretch 方案走查（关联 R1、R2、R5、R6）
- 前置条件：完整读取其当前声明、执行、注册、翻译及预览链路。
- 操作与输入：展示一个节点文件如何声明身份、双语、端口、参数、帮助、执行和预览，追踪其登记、前后端展示、预览与正式输出。
- 预期结果：读者能定位所有节点特有内容，理解公共系统承担的工作，发现现有行为及提案差异，并确认现有节点契约如何保持。
- 状态：已形成静态走查及方案草案 `autostretch-walkthrough.md`，待用户讨论；现有执行、注册、翻译及预览链路已核对关键入口，完整动态行为未验证。既有测试 6 通过、1 跳过，仅证明当前实现的部分行为，不证明新设计。

### S2：不同节点与 UI 能力（关联 R1、R2、R3）
- 前置条件：Auto Stretch 的声明草案可用，选择裁剪、动态输入、批处理及结果入库作为代表。
- 操作与输入：描述单点、多点及区域选择如何关联图像与参数，检查复杂输入输出、部分成功、帮助文案和副作用。
- 预期结果：声明能表达各场景及错误、取消和资源生命周期；真实尚未存在的能力标注待设计或待实现。
- 状态：未执行；未进行真实宿主或用户界面验收。

### S3：extension 声明与完整设计审阅（关联 R4、R7）
- 前置条件：节点及 extension 的职责、前后端装配和生命周期已设计。
- 操作与输入：从节点文件追踪到所属 extension、项目集合、宿主注册及前端能力，审查重复身份、失败及清理；核对所有决定与待定事项。
- 预期结果：方案可审阅，新增节点与 extension 的流程清楚，已确认需求、建议和未决事项均可追溯。
- 状态：未执行；整体方案尚未获用户确认。

## 影响文件
- 2026-12-07｜新增｜`.agents/features/2026-12-07_节点公共inference系统设计/log.md`｜建立初始需求记录。
- 2026-12-07｜移动及修改｜`.agents/features/2026-12-07_节点公共inference系统设计/log.md` → `.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜根据用户澄清修正名称、目标和验收场景。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜补充用户确认、调查结果、测试边界和未授权实施的澄清。
- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/autostretch-walkthrough.md`｜记录 Auto Stretch 节点与 Function 设计、现有链路和前后端联调方案。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录走查进展、用户新增关注点及未验证范围。
- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/siril-consolidation-audit.md`｜盘点 Siril 节点接入收敛候选、必要职责及删除前提。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜链接 Siril 目录只读审查与限制。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录 Auto Stretch 文件复杂度来源及可简化方向。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜区分参数说明、处理语义与来源/结果业务流程，记录待决定的文案范围。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录用户明确关注 execute 设计及分层职责提案。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录用户规则反馈及对照 AGENTS.md 的证据和待核对项。
- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/node-definition-design.md`｜记录 NodeDefinition 提案及 Auto Stretch 例子。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜链接 NodeDefinition 提案及待决定事项。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/node-definition-design.md`｜标记新增 Siril API 的示例已撤回，记录节点直接驱动方向。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录用户不另建一套 API 的要求。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录进一步精简简单节点执行包装的候选与条件。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜修正节点直接写 CLI 的要求，并撤回省略 run 的误解。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜明确 run 内直接编排 Siril script 的用户要求。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录 run 与执行环境解耦的候选及未验证事项。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜按用户澄清，记录 run 内直接驱动 CLI、其他作为环境依赖传入。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜比较脚本文件、一次性标准输入与常驻标准输入方案。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录常驻 CLI 对启动开销的作用及现有代码范围。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录用户提出的按需共享进程、配置和空闲关闭方向。
- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/siril-lifecycle-research.md`｜记录公开成熟方案、项目现状和 extension 生命周期方向。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/log.md`｜记录外部调研和用户的 extension 生命周期建议。

## 关键变化
- 2026-12-08：从暂缓区恢复至活动区，保留工作性质、原日志与四份附件。待核对 Core 的控件、预览来源、端口绑定和执行动作声明，实施及验收由新版 Feature 记录。

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-07：用户最初使用 inference 一词，随后澄清目标为简化例如 Siril 新增节点的多步骤流程并设计公共节点。
- 2026-12-07：用户确认覆盖全部节点、统一声明及周边流程、统一现有节点；节点和 extension 分层声明登记；一个节点文件承载节点自身内容，参数 helper 同时包括说明和辅助填写，预览触发由节点决定。
- 2026-12-07：执行 `.venv\Scripts\python.exe -m pytest tests/nodes/test_registration.py tests/backend/test_siril.py tests/integration/test_siril_api.py -q -k autostretch`，结果 6 passed、1 skipped、111 deselected；跳过的真实 Siril 集成用例要求设置 `ASTROPHOTO_SIRIL_TEST_CLI` 指向官方 Siril 1.4.5。测试针对现有实现，不是新设计验收。
- 2026-12-07：用户提出先通过 Auto Stretch 测试；助手误将其解释为实施并提出试点选择，用户明确纠正没有要求实施。未修改业务代码；当前只用 Auto Stretch 检验设计并记录。
- 2026-12-07：用户要求继续走查并补充 Function 完整设计与前后端联调；形成 Auto Stretch 静态走查草案，确认当前正式执行可能复用合格预览并持有 prompt 租约；通用预览发现及前端触发差异需在方案中处理。未实施、未新增测试。
- 2026-12-07：用户要求查看 Siril 目录哪些内容在公共节点设计下可砍掉；静态审查归纳旧声明、兼容包装、节点元数据与前端特判等收敛候选，区分节点登记与软件/资源职责；未删除代码，完整审计和方案确认待后续。
- 2026-12-07：用户询问 Auto Stretch 文件为何仍复杂；核对发现公共声明仍是试点，参数翻译转换、追踪数据、正式结果包装及旧目录耦合共存；进一步设计需区别节点特有信息、公共职责和待确认的异常策略。
- 2026-12-07：用户询问文件中的业务描述；静态核查区分双语参数帮助、参数默认/校验及 Siril 映射、来源追踪和结果发布，说明它们的不同职责；未决定删除或缩短内容，未实施。
- 2026-12-07：用户粘贴 Auto Stretch execute，明确关注执行函数的设计；提出节点、宿主适配、公共结果和 Siril 服务职责分层草案，尚未批准或实施。
- 2026-12-07：用户指出 Auto Stretch 过度复杂且不符合 AGENTS.md；核对规则与代码，记录适配层混合职责、静默降级风险和 P1 草稿性质，后续按用户确认的公共节点方向设计，不删除现有保护逻辑。
- 2026-12-07：用户要求优先设计 NodeDefinition，形成字段、职责和 Auto Stretch 伪代码草案；执行表达方式和其他节点覆盖待讨论，未实施。
- 2026-12-07：用户提出不在节点外重新构建一套 Siril API、询问节点内直接驱动；撤回此前虚构 API 示例并核对现有执行器，具体接口仍待设计。
- 2026-12-07：用户要求继续精简；研究对简单节点直接声明命令及参数映射、复用现有处理流程的可能性，尚未确定实现或通过验证。
- 2026-12-07：用户纠正不是砍掉节点 run，而是让 run 直接使用原本 CLI 的描述；前述无 run 的方向撤回，已核对项目 `run_script` 与 Asinh 同类调用，尚未实施。
- 2026-12-07：用户进一步要求 run 内直接写运行 script，避免层层打包抽象；后续示例应以现有脚本执行器为依据，未实施。
- 2026-12-07：用户询问能否继续解耦；记录由现有运行环境准备执行资源、节点 run 直接描述 Siril 脚本的候选，具体传递方式和预览/正式运行兼容待定，未实施。
- 2026-12-07：用户进一步澄清 run 内直接使用 CLI，其他仅作为环境依赖传入；具体签名和预览复用等细节待设计，未实施。
- 2026-12-07：用户要求先展示几种实现策略；记录脚本文件、一次性 stdin 与常驻 stdin 候选及现有实现依据，尚未选择或实施。
- 2026-12-07：用户询问常驻 CLI 与冷启动；静态核查 Windows 现有常驻实现和预览/队列路径，未执行性能测试，尚未决定策略。
- 2026-12-07：用户提出软件首次使用启动、加载环境、共享及空闲后关闭；记录现有实现与待设计条件，时长及策略未确定。
- 2026-12-07：用户要求调查网上成熟实现，进一步提出 extension 控制生命周期并内部适配；核对 Siril 官方协议、pySiril、async-siril 和 sirilpy、对照现有代码并记录来源，未测试或安装依赖。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/research/2026-12-07_公共节点系统设计` → `completed/research/2026-12-07_公共节点系统设计`。归档前状态：活动；调研与方案讨论中，整体设计尚未获用户确认；2026-12-08 恢复后由 Core 节点 UI 声明式迁移承接 Core 部分。。
- 目标与当前方向：简化新增节点的多步骤流程，设计面向全部 AstroPhoto 节点的公共节点系统；方向仍属现行 Extension 与节点接口工作。
- 已完成与证据：已确认节点单文件、统一声明与周边流程、节点与 extension 分层声明式登记；以 Auto Stretch 走查节点声明、函数与前后端联调，草案见 [autostretch-walkthrough.md](autostretch-walkthrough.md)、[node-definition-design.md](node-definition-design.md)、[siril-consolidation-audit.md](siril-consolidation-audit.md)、[siril-lifecycle-research.md](siril-lifecycle-research.md)，并运行现有 Auto Stretch 相关测试。
- 未完成与已知问题：整体设计未获用户确认；声明接口、前后端能力、extension 装配、预览与结果生命周期未细化；复杂节点未逐一核对，未形成可审阅方案与验收计划。
- 未执行验证：仅调研与草案，未做真实宿主验收；未修改业务代码（当时用户未授权实施）。
- 承接：Core 节点部分由 `completed/refactor/2026-12-08_Core节点UI声明式迁移` 承接；全节点公共系统设计后续承接待定，与 `paused` 收口的 `2026-12-06_节点接口单轨迁移`（已归档到 `completed/refactor/`）为同一方向的遗留项。
