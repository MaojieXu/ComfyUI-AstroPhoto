# 前后端总体验收

## 当前状态

- 状态：活动 / 未验证（research，2026-12-09 建档）。
- 目标与范围：统一承接已暂缓的数据目录、素材库、设备库、项目、前端界面、真实宿主契约、发行物与双语验收记录（共 91 条来源），在真实宿主、真实客户端和真实数据上完成一次总体验收，形成统一结果台账；不含 Siril 节点、Extension 框架、画布与工作流、MCP 及归属待定项，也不含新增业务功能。
- 当前进度：91 条来源已合并到 `sources/`，场景索引 S1–S16 已建立；2026-12-09 起在真实宿主执行数据目录错误展示验收（缺库模拟），已发现并修复派生通知、文案与诊断补报问题，前端产物已重建，真实宿主复测待用户。
- 剩余工作：按 S1–S17 逐场景执行并记录证据；当前先复测 S17 并继续数据目录错误模拟；用户真实界面预览；双语适配剩余预览与未决事项（C1–C5）。
- 待决定事项：执行顺序与是否需要分批向用户请求授权；每轮结果记录在本日志还是来源日志（当前约定：本日志记录结论与证据链接，来源日志保持原样）。

## 当前需求

- R1（已确认，2026-12-09 用户要求合并）：本 Feature 覆盖前后端总体验收，来源共 91 条（验收类 10 条 + A/B/C/D/H/I 组 81 条）；每条来源的已确认需求与验收场景继续有效，原文保留在 `sources/`，清单见 [暂停 Feature 清单](inventory-paused.md)。
- R2（已确认）：真实宿主、真实客户端、真实数据与用户预览的结论才可标为通过；自动化用例只证明其断言范围。
- R3（已确认，`AGENTS.md` 协作与授权段）：用户可见界面由用户自行预览，Agent 不代按页面；未获用户确认不得记为已验收。
- R4（已确认，来源记录）：真实宿主请求、Siril 执行与发行物安装需要重启宿主或构建构件，执行前确认目标实例与授权。
- R5（已确认，2026-12-09）：来源目录整体合并到本 Feature 的 `sources/`，旧记录不改写；`sources/` 内 `log.md`、`report-*.md`、`guide_prompt.md`、`evidence/` 保持原样，其中「归档状态：暂缓」为合并前状态说明。
- R6（已确认，2026-12-09 用户决定）：不纳入 MCP、画布与工作流、归属待定项；纳入诊断契约与后端治理、测试文档与发行基建。Siril 节点、节点 UI、Extension 框架的 143 条记录不纳入。
- R7（已确认，2026-12-09 用户确认方案）：存储主错误已呈现时，由存储未就绪引起的任务轮询失败不重复发通知，只在任务面板内联「状态可能未更新」；其余轮询失败发一条说明失败操作与现象的通知，详情带错误码、阶段、原因码、请求号与事件号；诊断代次未建立或变化时待补报不丢弃，按新代次重放。

## 方案与决策

- 合并方式：来源目录从 `.agents/features/paused/` 整体移入 `sources/`，保留原文件名与内部结构；不复制、不改写来源内容，避免两处记录漂移。
- 第二批合并（2026-12-09）：A/B/C/D/H/I 共 81 条从 `paused/<kind>/` 移入 `sources/`，原 `paused/` 目录已移除；E（画布与工作流）、F（MCP）、J（归属待定）共 16 条仍在 `paused/`。
- 链接修正：来源内 Markdown 相对链接按新深度统一加两级上跳，共 794 条链接，17 处按目标位置单独修正；其中 6 处目标文件已从仓库删除（`extension/node_components/scientific.py`、`mcp/pyproject.toml`、`.codex/agents/product-manager.toml`）改为纯文本路径，保留历史证据表述。
- 本日志只做索引与结论台账：每个场景写明来源、前置条件、操作、预期与当前验证状态；执行细节与历史证据留在来源记录中。
- 来源分组与执行入口：
  - 前端端到端：S1 前端轮、S2 MCP 协助轮（共用 `sources/2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md`）。
  - 前端界面预览：S3 Siril 节点视觉、S4 存储状态与通知、S5 素材设备预设项目、S10 中文/英文界面。
  - 后端宿主与交付：S6 业务 HTTP 契约、S7 发行物可加载、S8 公用节点预览、S9 MCP 客户端连接与安装。
- 来源内的相对链接已按新位置修正（`sources/2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md` 的外部链接增加两级上跳）；`sources/2026-12-04_首轮端到端验收MCP协助轮/log.md` 对共享脚本的引用更新到合并后路径。
- 旧路径 `.agents/features/paused/research/<来源目录>` 已不再可访问，来源日志的「影响文件」中保留的旧路径是历史标识。
- 数据目录错误展示（2026-12-09）：派生判定放在前端，用轮询错误码与存储主错误状态判断，不新增后端契约；`cause_event_id` 留待后续统一方案。任务轮询错误保留阶段、原因、请求号与事件号，通知详情直接展示这些事实；存储未就绪时补一行诊断不可用说明。通知呈现上报在代次未建立时入队，409 后取得新代次重放，不批量丢弃。
- 待确定：S1 与 S2 是否共用同一次宿主会话；S6 与 S7 是否需要在同一隔离环境内顺序执行。

## 验收场景

### S1：前端轮跑通单张 FITS 全链路（关联 R1、R2、R3）
- 来源：[首轮端到端验收前端轮](sources/2026-12-04_首轮端到端验收前端轮/log.md)。
- 前置条件：已安装扩展并重启宿主；Siril 受支持且已启用；隔离数据根与输出目录；一张可读 FITS。
- 操作与输入：打开面板开库；从素材页导入 FITS；拖入画布；手动加入自动拉伸、结果入库与导出节点并连线；运行；刷新素材列表；打开导出文件。
- 预期结果：素材列表出现输入素材且可查；正式运行输出全尺寸 FITS；结果入库新增独立结果素材；导出文件可读。
- 当前验证：未执行（来源记录 2026-12-06 标注从未执行真实浏览器轮）。

### S2：MCP 轮导入并搭图后由用户运行（关联 R1、R2、R3）
- 来源：[首轮端到端验收 MCP 协助轮](sources/2026-12-04_首轮端到端验收MCP协助轮/log.md)。
- 前置条件：宿主已开库；MCP 已绑定该实例；Siril 已启用；在线可编辑主画布。
- 操作与输入：Agent 调用导入工具并查询任务；查询在线会话与节点定义；通过画布命令加入自动拉伸、结果入库与导出并连线；回读画布；用户点击运行。
- 预期结果：素材库只出现一条输入素材；画布出现目标节点与连线且未被自动提交；运行后结果入库新增独立素材，导出文件可读；Agent 能查询到同一素材 ID。
- 当前验证：未执行（来源记录 2026-12-06 标注真实 Agent 客户端未跑过）。

### S3：真实宿主与观测数据走查（关联 R1、R2、R3）
- 来源：[真实宿主视觉与观测数据验收](sources/2026-11-28_真实宿主视觉与观测数据验收/log.md)。
- 前置条件：8188 宿主运行、Siril 就绪、真实观测数据可用。
- 操作与输入：依次走文件来源选择、参数调优、预览对比、提交队列、查看结果与失败提示。
- 预期结果：显示与交互符合预期；禁用控件仍可查看说明；真实观测素材与批量帧表现正常；用户明确确认。
- 当前验证：未执行（来源记录 2026-11-28 起无用户确认记录）。

### S4：存储状态与通知在真实宿主显示（关联 R1、R2、R3）
- 来源：[存储界面状态与通知的用户预览验收](sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md)。
- 前置条件：真实宿主已加载扩展，数据根为空或处于等待用户处理状态。
- 操作与输入：打开面板触发开库；制造设置缺失触发 `settings_restored` 通知；查看恢复入口；关闭面板再打开；断线后恢复。
- 预期结果：状态、步骤与后端一致；错误详情与诊断可打开；通知列出被重置项并可确认；恢复入口只在适用场景出现；开库步骤显示在侧栏任务区且无虚构比例。
- 当前验证：未执行（来源记录 S3 组件用例与 typecheck/lint 通过，真实宿主预览未执行）。

### S5：素材、设备、预设、项目界面可用（关联 R1、R2、R3）
- 来源：[素材设备预设项目界面验收](sources/2026-12-05_素材设备预设项目界面验收/log.md)。
- 前置条件：宿主已加载扩展并开库，数据根内有一个项目、一台相机、一个子帧组与若干素材。
- 操作与输入：依次走设备新建与编辑、相机预设创建与删除、子帧组校准候选与绑定、项目建目录与加入素材。
- 预期结果：每步都有可见反馈，失败时给出错误码对应文案；刷新后状态与库内一致；无界面错位或空态误报。
- 当前验证：未执行（来源记录 2026-12-06 起无用户预览）。

### S6：真实宿主业务 HTTP 契约（关联 R1、R2、R4）
- 来源：[素材设备 HTTP 真实宿主验收](sources/2026-12-01_素材设备HTTP真实宿主验收/log.md)。
- 前置条件：官方宿主加载扩展；`COMFYUI_TEST_URL` 指向目标实例；`-m host` 显式开启。
- 操作与输入：按声明对全部业务路由发真实请求，记录成功状态与预期业务拒绝。
- 预期结果：现行 86 条路由全部观察到声明状态或预期拒绝；新增路由含在内。
- 当前验证：未执行（来源记录历史 61 条组合 106 次请求通过，现行路由未复核）。

### S7：发行物可加载（关联 R1、R2、R4）
- 来源：[发行物可加载验收](sources/2026-12-01_发行物可加载验收/log.md)。
- 前置条件：冻结依赖的干净环境；可构建的当前版本。
- 操作与输入：按 `scripts/release.py` 构建 Registry ZIP 与 wheel；核对清单；在独立虚拟环境安装并加载扩展。
- 预期结果：构件清单与实际内容一致；安装后扩展入口可加载并注册路由。
- 当前验证：未执行（来源记录 wheel 形态已从 stdio 独立包改为内置 HTTP 单包）。

### S8：公用节点文件预览真实宿主（关联 R1、R2、R3）
- 来源：[公用节点文件预览真实宿主验收](sources/2026-12-04_公用节点文件预览真实宿主验收/log.md)。
- 前置条件：宿主加载扩展；五个公用节点可用；存在可预览的 FITS 与素材。
- 操作与输入：逐个打开导入文件、导入文件夹、汇集文件、提取文件、结果入库节点，执行选择与预览。
- 预期结果：导入文件显示所选 FITS；文件夹类节点列出可预览文件并允许选择；结果入库成功后显示入库结果。
- 当前验证：未执行（来源记录模拟测试通过，真实宿主与用户预览未执行）。

### S9：MCP 客户端连接与安装（关联 R1、R2、R4）
- 来源：[MCP 客户端连接与安装验收](sources/2026-12-06_MCP客户端连接与安装验收/log.md)。
- 前置条件：宿主与内置 MCP 服务可用；五种目标客户端就位；可执行 Manager 安装与卸载。
- 操作与输入：按面板提供的配置连接 Codex、Pi、DeepSeek Harness、OpenCode、腾讯 WorkBuddy；调用工具；断线重连；记录角色；安装、升级、卸载扩展。
- 预期结果：五种客户端可连接并调用工具；角色或未知 Agent 记录正确；安装后 MCP 可用，卸载后随扩展移除。
- 当前验证：未执行（来源记录仅服务与配置指引实现完成）。

### S10：中英文界面与持续通知（关联 R1、R2、R3）
- 来源：[双语适配缺口审计](sources/2026-12-08_双语适配缺口审计/log.md)。
- 前置条件：宿主可切换中文与英文；涉及侧栏、素材、设备、项目、存储、节点、任务、诊断与确认弹窗的数据可用。
- 操作与输入：两种语言下逐区查看用户可见文案；切换语言；触发错误与持续通知。
- 预期结果：标题、正文、按钮、状态说明跟随宿主语言；错误摘要按稳定错误码翻译；持续通知更新且不堆叠；原始错误、路径与命令保持原样。
- 当前验证：未执行（来源记录已完成 15 项修复与两轮复审，真实宿主双语预览未执行）。

### S11：数据目录与存储行为（关联 R1、R2、R3）
- 来源：A 组 15 条，见[暂停 Feature 清单](inventory-paused.md)。
- 前置条件：宿主加载扩展；隔离数据根；可新增与删除存储位置；目录内有可浏览素材。
- 操作与输入：新增与删除存储位置并触发迁移；制造卷根、重叠路径与同名冲突；查看存储状态徽章、重排与目录浏览；打开数据库恢复入口；核对持久化与 FITS 行序处理。
- 预期结果：各来源记录的需求与拒绝规则成立；冲突与失败有明确提示；迁移与删除后文件与库状态一致；徽章与重排即时反映。
- 当前验证：未执行。

### S12：素材库与导入行为（关联 R1、R2、R3）
- 来源：B 组 37 条，见[暂停 Feature 清单](inventory-paused.md)。
- 前置条件：宿主已开库；可导入 FITS 与文件夹；存在子帧组、校准主帧与结果素材。
- 操作与输入：走直传导入、重复导入、文件夹导入与成员列表；筛选与批量操作；子帧分页与组合入口；校准绑定与替换；素材重定位与原件移动；结果入库与 provenance 查看。
- 预期结果：各来源记录的需求成立；冲突、离线与部分完成有明确提示；入库与重定位后引用一致；分页与筛选按全库实际值。
- 当前验证：未执行。

### S13：设备库与拍摄预设行为（关联 R1、R2、R3）
- 来源：C 组 15 条，见[暂停 Feature 清单](inventory-paused.md)。
- 前置条件：存在相机、镜头等五类设备档案与可编辑拍摄组合。
- 操作与输入：新增与编辑设备档案；创建和删除组合；删除被引用的设备；尝试用已删除设备或组合的名称新增、改名；创建相机预设。
- 预期结果：已删除记录仍占用名称，普通查询和新绑定只使用未删除记录。素材保留历史快照；删除相机清除预设。
- 当前验证：静态检查与前端监听构建通过；真实开发宿主使用新版数据库结构初始化为 ready。逐项名称占用和界面验收未执行。

### S14：项目行为（关联 R1、R2、R3）
- 来源：D 组 4 条，见[暂停 Feature 清单](inventory-paused.md)。
- 前置条件：项目树内有目录与素材。
- 操作与输入：移动项目节点；向项目添加素材；操作树行交互与存储页组件。
- 预期结果：移动不改文件并拒绝循环；素材添加与树行交互符合来源记录；存储页组件行为不变。
- 当前验证：未执行。

### S15：诊断、契约与后端治理（关联 R1、R2、R4）
- 来源：H 组 6 条，见[暂停 Feature 清单](inventory-paused.md)。
- 前置条件：可在真实宿主发请求；项目环境可运行 pytest、mypy 与打包检查。
- 操作与输入：核对 HTTP 成功路径门禁与路由断言映射；生成 OpenAPI 契约并运行 mypy；核对路由声明方式与错误体文档。
- 预期结果：成功路径被门禁覆盖；契约与实现一致；路由声明与文档描述一致。
- 当前验证：未执行。

### S16：测试、文档与发行基建（关联 R1、R2）
- 来源：I 组 4 条，见[暂停 Feature 清单](inventory-paused.md)。
- 前置条件：项目环境可运行 pytest 与打包检查。
- 操作与输入：核对合成测试数据可复现；检查文档对历史规划的标注与验收证据格式；核对历史归档调研结论。
- 预期结果：结果与来源记录一致；测试数据可复现；文档区分历史规划与未验证。
- 当前验证：未执行。

### S17：数据目录缺库的错误展示（关联 R2、R3、R7）
- 来源：A 组数据目录与存储行为；本次为真实宿主模拟。
- 前置条件：已开库一次的数据根；移走 `database/assets.db` 并重启宿主。
- 操作与输入：打开 AstroPhoto 面板，观察通知与任务面板；点「查看恢复选项」查看详情；恢复数据库后观察列表与通知。
- 预期结果：只出现一条主错误「无法打开 AstroPhoto 数据目录」，描述为 `RECOVERY_REQUIRED` 文案，带恢复入口；任务面板内联「状态可能未更新」，不出现第二条「无法刷新任务列表」通知；详情含错误码、诊断编号、数据目录、缺失数据库路径，并提供「导出诊断」与「复制排查信息」；恢复后通知消失、任务列表自动刷新；诊断库可用时补报的通知记录可查。
- 当前验证：后端已复现 `waiting_user` / `preparing_database` / `RECOVERY_REQUIRED`（请求 `9c8b8205-…`，事件 `3004275d-0587-4a54-a465-eb0c91a4e419`）；前端实现完成，`typecheck`、`lint` 通过，`vitest` 26 passed，`watch` 构建成功；真实宿主复测待用户确认，未标为通过。

## 影响文件

- 2026-12-09｜新增｜`.agents/features/active/research/2026-12-09_前后端总体验收/inventory-paused.md`｜`paused/` 全量清单与建议纳入/排除范围。
- 2026-12-09｜新增｜`.agents/features/active/research/2026-12-09_前后端总体验收/log.md`｜总体验收索引与结果台账。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-04_首轮端到端验收前端轮` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_首轮端到端验收前端轮`｜按用户要求合并。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-04_首轮端到端验收MCP协助轮` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_首轮端到端验收MCP协助轮`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-11-28_真实宿主视觉与观测数据验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_真实宿主视觉与观测数据验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-05_素材设备预设项目界面验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_素材设备预设项目界面验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-01_素材设备HTTP真实宿主验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-01_素材设备HTTP真实宿主验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-01_发行物可加载验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-01_发行物可加载验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-04_公用节点文件预览真实宿主验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_公用节点文件预览真实宿主验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-06_MCP客户端连接与安装验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_MCP客户端连接与安装验收`｜同上。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-08_双语适配缺口审计` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-08_双语适配缺口审计`｜同上。
- 2026-12-09｜修改｜`.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md`｜5 条外部相对链接按新深度增加两级上跳。
- 2026-12-09｜修改｜`.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_首轮端到端验收MCP协助轮/log.md`｜共享脚本引用更新到合并后路径，并注明合并移动。

- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_删除存储位置时迁移受管文件` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_删除存储位置时迁移受管文件`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_新增存储位置拒绝卷根与重叠路径` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_新增存储位置拒绝卷根与重叠路径`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_新增存储位置拒绝重叠路径` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_新增存储位置拒绝重叠路径`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_新增存储位置登记互不包含空目录` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_新增存储位置登记互不包含空目录`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_迁移同名冲突保留源与重试` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_迁移同名冲突保留源与重试`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_迁移进行中状态可见与活动目标保护` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_迁移进行中状态可见与活动目标保护`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_存储状态徽章` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_存储状态徽章`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_存储重排手柄` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_存储重排手柄`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_目录浏览路径导航按钮` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_目录浏览路径导航按钮`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_数据库恢复入口位置` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_数据库恢复入口位置`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-28_FITS行序规范化内部处理` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_FITS行序规范化内部处理`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-06_持久化计划按模型读写` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_持久化计划按模型读写`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-11-28_目录排序与搜索宿主验收` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_目录排序与搜索宿主验收`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-05_部分素材转移是否需要界面入口` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_部分素材转移是否需要界面入口`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-27_素材分页目标规模性能基准` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_素材分页目标规模性能基准`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/bugfix/2026-11-22_直传目标位置移除后需重新预检` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_直传目标位置移除后需重新预检`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/bugfix/2026-11-26_所选素材移除提示与离线区分` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-26_所选素材移除提示与离线区分`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/bugfix/2026-11-26_素材变更后侧栏与来源节点自动刷新` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-26_素材变更后侧栏与来源节点自动刷新`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/bugfix/2026-12-05_参数变更保留校准绑定` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_参数变更保留校准绑定`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_子帧组整组写入同一目录` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_子帧组整组写入同一目录`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_子帧组跨盘并行直写` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_子帧组跨盘并行直写`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_不同来源同内容文件各自独立入库` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_不同来源同内容文件各自独立入库`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_主帧与图像结果类型入库后固定` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_主帧与图像结果类型入库后固定`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_同类型校准新绑定替换旧绑定` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_同类型校准新绑定替换旧绑定`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_校准主帧仍受用途约束` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_校准主帧仍受用途约束`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_校准绑定预检列出被替换主帧` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_校准绑定预检列出被替换主帧`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_重复导入同一来源以冲突拒绝` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_重复导入同一来源以冲突拒绝`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-24_子帧组详情共享参数与只读单帧` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-24_子帧组详情共享参数与只读单帧`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-24_导入页不选项目` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-24_导入页不选项目`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-24_素材库离线时宿主通知与重试` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-24_素材库离线时宿主通知与重试`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-24_素材筛选分区按全库实际值` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-24_素材筛选分区按全库实际值`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_任务栏显示导入部分完成与绑定失败` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_任务栏显示导入部分完成与绑定失败`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_子帧分页与关联组合入口` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_子帧分页与关联组合入口`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_导入流程按钮与移除图标` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_导入流程按钮与移除图标`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_直传恢复动作按钮` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_直传恢复动作按钮`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_素材导入三处复选控件` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_素材导入三处复选控件`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_素材时间戳身份行与分类日期双来源` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_素材时间戳身份行与分类日期双来源`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_素材筛选浮层按钮` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_素材筛选浮层按钮`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_素材重定位与校准主帧` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_素材重定位与校准主帧`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_软件图标与子帧组链接` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_软件图标与子帧组链接`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-28_外部引用子帧组只登记登记成员` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_外部引用子帧组只登记登记成员`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-28_子帧组成员列表按登记分页` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_子帧组成员列表按登记分页`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-28_导入文件夹显示成员列表` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_导入文件夹显示成员列表`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-28_成员列表加载空与失败三态` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-28_成员列表加载空与失败三态`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-04_正式结果经结果入库成为独立素材` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_正式结果经结果入库成为独立素材`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-04_素材原件移动后重定位引用` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_素材原件移动后重定位引用`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_主帧Bias校准状态提示` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_主帧Bias校准状态提示`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_校准尺寸与通道差异提示` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_校准尺寸与通道差异提示`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_校准比较按主帧类型` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_校准比较按主帧类型`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_素材库批量与筛选界面` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_素材库批量与筛选界面`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-06_正式收录结果可追溯provenance` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_正式收录结果可追溯provenance`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-11-27_导入模式单选无现行载体` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_导入模式单选无现行载体`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/bugfix/2026-11-22_删除成功后的重放幂等` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_删除成功后的重放幂等`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/bugfix/2026-11-22_组合删除版本重放与幂等` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_组合删除版本重放与幂等`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_仅名称创建组合保存为草稿` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_仅名称创建组合保存为草稿`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_删除被引用设备前的影响确认与引用解除` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_删除被引用设备前的影响确认与引用解除`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_被引用设备拒绝删除并告知引用原因` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_被引用设备拒绝删除并告知引用原因`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_设备与组合归档恢复与名称占用` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_设备与组合归档恢复与名称占用`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_设备五类档案新增与编辑保存` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_设备五类档案新增与编辑保存`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_设备界面中英文文案` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_设备界面中英文文案`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_设备组合保存不完整配置与已配置状态` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_设备组合保存不完整配置与已配置状态`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-22_归档记录继续占用名称` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-22_归档记录继续占用名称`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_设备列表空态与分页刷新` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_设备列表空态与分页刷新`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_视频不参与拍摄预设` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_视频不参与拍摄预设`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-05_设备表单与相机预设界面` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_设备表单与相机预设界面`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-06_拍摄组合与设备预设` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_拍摄组合与设备预设`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-06_素材导入与设备表单` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_素材导入与设备表单`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-24_项目节点移动不改文件且拒绝循环` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-24_项目节点移动不改文件且拒绝循环`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-11-27_项目添加素材复选列表` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_项目添加素材复选列表`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-27_项目树行保留自研行交互` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_项目树行保留自研行交互`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-05_项目与存储页组件拆分` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-05_项目与存储页组件拆分`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-27_画布错误体与通用错误封装差异写入文档` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_画布错误体与通用错误封装差异写入文档`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-01_HTTP成功路径覆盖门禁` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-01_HTTP成功路径覆盖门禁`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-01_路由断言与测试映射表` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-01_路由断言与测试映射表`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-04_OpenAPI契约生成与mypy静态检查` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-04_OpenAPI契约生成与mypy静态检查`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-06_路由声明收敛为显式执行方式` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_路由声明收敛为显式执行方式`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-06_契约治理索引` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_契约治理索引`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-24_合成测试数据固定像素可复现` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-24_合成测试数据固定像素可复现`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-25_文档区分历史规划与未验证` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-25_文档区分历史规划与未验证`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-11-27_视觉验收证据格式写入长期文档` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-11-27_视觉验收证据格式写入长期文档`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜移动｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研` → `.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研`｜按用户决定合并到总体验收，原目录移除。
- 2026-12-09｜修改｜`.agents/features/active/research/2026-12-09_前后端总体验收/sources/**/*.md`｜794 条 Markdown 相对链接按新深度加两级上跳；17 处单独修正，其中 6 处已删除目标改为纯文本路径。
- 2026-12-09｜修改｜`.agents/features/active/research/2026-12-09_前后端总体验收/inventory-paused.md`｜记录最终范围决定，纳入组条目改为链接到 `sources/` 来源日志。
- 2026-12-09｜修改｜`docs/modules/assets.md`、`docs/modules/equipment.md`、`docs/modules/frontend.md`、`docs/modules/siril.md`、`docs/README.md`｜12 条指向已移入 `sources/` 的来源链接按新位置重算相对路径。
- 2026-12-09｜修改｜`.agents/features/active/refactor/2026-12-06_错误码与契约一致性/log.md`｜需求来源报告链接与路径文字更新到 `sources/2026-12-06_历史归档与项目文档重建调研/report-04-standardization.md`。

- 2026-12-09｜修改｜`frontend/src/features/tasks/taskState.ts`｜`taskPollError` 改为含错误码、阶段、原因码、请求号与事件号的结构。
- 2026-12-09｜修改｜`frontend/src/features/tasks/TaskPanel.vue`｜存储主错误存在时抑制派生通知；轮询失败通知改为说明操作与现象，详情展示失败事实；存储未就绪时补充诊断不可用说明。
- 2026-12-09｜修改｜`frontend/src/api/notificationReporting.ts`｜代次未建立时先入队；服务端拒绝已替换代次后取得新代次重放，不批量丢弃。
- 2026-12-09｜修改｜`frontend/src/i18n/locales/zh/sidebar.json`、`frontend/src/i18n/locales/en/sidebar.json`｜`taskPanel.updateFailed` 改为失败操作文案，新增 `updateFailedHint` 与 `diagnosticsUnavailable`。
- 2026-12-09｜修改｜`frontend/tests/components/TaskPanel.test.ts`、`frontend/tests/components/NotificationReporting.test.ts`｜新增派生抑制、通知事实字段与代次重放场景；更新文案断言。
- 2026-12-09｜修改｜`docs/modules/frontend.md`、`docs/modules/diagnostics.md`｜同步派生抑制、通知事实字段与待补报重放契约。
- 2026-12-09｜修改｜`js/main.js`｜`watch` 构建产物，含本次任务面板与文案改动。
- 2026-12-09｜修改｜`frontend/src/host/dialog.ts`｜`showDetails` 的附加动作接受数组，允许存储详情同时显示恢复、导出诊断与复制。
- 2026-12-09｜修改｜`frontend/src/features/storage/useStorageLifecycle.ts`｜数据目录恢复错误详情只保留清理并重建等恢复动作，移除导出诊断、复制排查信息、选择原数据库与改选备份；删除不再使用的 `selectDatabase` 与数据库选择器错误处理。
- 2026-12-09｜修改｜`frontend/src/i18n/locales/zh/sidebar.json`、`frontend/src/i18n/locales/en/sidebar.json`｜删除无调用方的 `storageLifecycle.selectDatabase`、`databasePickerError`、`databaseRecoveryFailed`。
- 2026-12-09｜修改｜`docs/modules/frontend.md`｜记录数据目录恢复错误详情的按钮例外。

## 关键变化

- 2026-12-10：用户确认设备和组合删除后继续占用名称。设备增加删除标记，列表和绑定排除已删除设备，保留原有预设清理；组合查重包含已删除记录。同步双语删除提示和设备、HTTP、MCP 文档。后端改动涉及 `astrophoto/database/equipment_models.py`、`astrophoto/equipment/devices/{queries,service,writes}.py`、`astrophoto/equipment/trains/queries.py`、`astrophoto/assets/{catalog,library}/queries.py`。旧开发数据根移至备份，8188 重启并初始化成功。
- 2026-12-09：用户要求新建前后端总体验收并合并相关暂缓记录；建档，10 条来源整体移入 `sources/`，统一台账生效，未执行验证。
- 2026-12-09：用户要求扩大到数据目录、素材库、设备库等除 Siril、节点、Extension 以外的范围；产出 `paused/` 全量清单，122 条建议纳入、143 条建议排除，等待确认后执行第二批合并。
- 2026-12-09：合并后的文档结构检查通过：`uv run pytest tests/packaging -q` → **33 passed**（含 `test_document_navigation.py` 的链接、日志章节与状态/性质目录布局检查）。业务验收场景 S1–S10 仍为未执行。
- 2026-12-09：用户确认第二批合并范围：H、I 组纳入，E、F、J 组不纳入。A/B/C/D/H/I 共 81 条移入 `sources/` 并移除原 `paused/` 目录；来源内链接按新位置修正，6 处指向已删除文件的引用改为纯文本。S1–S16 业务验收均未执行。
- 2026-12-09：合并后的文档结构检查通过：`uv run pytest tests/packaging -q` → **33 passed**。过程中修正了 `docs/modules/`、`docs/README.md` 与 `.agents/features/active/refactor/2026-12-06_错误码与契约一致性/log.md` 中 13 条指向旧 `paused/` 路径的链接。
- 2026-12-09：缺库模拟暴露三处问题：派生轮询通知与主错误重复、连带提示排在主错误上方、主错误无诊断事件且通知补报被 409 丢弃。用户确认外部与内部方案。
- 2026-12-09：方案实现完成。`pnpm -C frontend typecheck` 与 `pnpm -C frontend lint` 通过；`vitest` 两个相关文件 26 passed；`pnpm -C frontend watch` 构建成功并更新 `js/main.js`。真实宿主复测未执行。
- 2026-12-09：按用户确认补充存储主错误详情的「导出诊断」，与任务、节点详情规则一致；`showDetails` 附加动作扩展为数组。`typecheck`、`lint` 通过，`watch` 重新构建成功。
- 2026-12-09：用户决定数据目录恢复错误详情只保留清理并重建，移除导出诊断、复制排查信息、选择原数据库与改选备份；非恢复类存储错误保留复制排查信息。`typecheck`、`lint` 通过，`watch` 重新构建。

- 2026-12-09：按用户确认调整初始化时序。任务轮询在最新生命周期状态确认为 ready 时启动，在隐藏、失败、重置及离开 ready 时暂停，恢复后重新确认再启动；画布连接保留，工作流缓存同步等待 ready；移除前端启动时的预览设置提前请求。修改 frontend/src/features/tasks/taskState.ts、TaskPanel.vue、frontend/src/features/storage/useStorageLifecycle.ts、frontend/src/features/sidebar/Sidebar.tsx、SettingsPage.tsx、frontend/src/host/workflowCache.ts、frontend/src/main.ts 与 docs/modules/frontend.md，监听构建更新 js/main.js 和 js/assets/main.css。typecheck、lint、watch 构建通过；自动化场景待 Feature 闭环，真实宿主与用户界面预览未执行。

- 2026-12-10：素材变更订阅由宿主重连事件改为素材库生命周期确认 ready 后触发，避免重连时抢先读取素材。修改 frontend/src/host/libraryChanges.ts、frontend/src/features/storage/useStorageLifecycle.ts，更新 js/main.js 和 js/assets/main.css。前端 typecheck、lint、build 通过。首次初始化、宿主重连与失败恢复的真实页面复验待用户操作确认；自动化测试按 Feature 闭环阶段执行。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/research/2026-12-09_前后端总体验收` → `completed/research/2026-12-09_前后端总体验收`。归档前状态：活动、未验证；统一承接已暂缓的数据目录、素材库、设备库、项目、前端界面、真实宿主契约、发行物与双语验收记录（共 91 条来源）。。
- 目标与当前方向：在真实宿主、真实客户端和真实数据上完成一次总体验收并形成统一台账；不新增业务功能，仍属现行前端与宿主契约方向。
- 已完成与证据：91 条来源已并入 [sources/](sources/)，场景索引 S1–S16 已建立；2026-12-09 起在真实宿主执行数据目录错误展示验收（缺库模拟），发现并修复派生通知、文案与诊断补报问题，前端产物已重建。来源清单与范围决定见 [inventory-paused.md](inventory-paused.md)，计划见 [前后端及日志验收计划.md](前后端及日志验收计划.md)、[校准主帧候选筛选计划.md](校准主帧候选筛选计划.md)、[设备登记界面调整计划.md](设备登记界面调整计划.md)。
- 未完成与已知问题：S1–S17 未逐场景执行并记录证据；S17 复测与数据目录错误模拟未继续；用户界面预览未执行；双语适配剩余预览与 C1–C5 未决；执行顺序与是否需要分批授权待决定；本轮新增的两份设备与校准主帧计划尚未执行。
- 未执行验证：真实宿主复测、真实客户端与用户界面预览未执行；91 条来源中多数场景仍为未验证。
- 承接：后续承接待定；C1–C5 与执行顺序属用户产品决定。
