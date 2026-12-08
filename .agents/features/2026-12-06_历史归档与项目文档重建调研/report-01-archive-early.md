# 早期 7 个归档 Feature 的只读调查（2026-11-22 ~ 2026-11-27）

**模型披露**：PI_PROVIDER=`opencode-go`，PI_MODEL=`deepseek-v4.1-flash`，PI_REASONING_LEVEL=`high`。与「DeepSeek V4.1 High」不一致——实际运行的是 V4.1 **Flash**（推理等级 high）。本报告按此披露，不冒充其他模型。

**基线**：HEAD `d9807baf1a09e4c316ec3960fd224b04959b9551`，分支 main，调查日期 2026-12-06。工作树含他人改动（archive 重命名、`.agents/skills/feature-lifespan`），未纳入本次归属。无 `.codegraph`，用 `rg`/`read` 定点核查。全程只读：未运行测试，未执行 git 写操作，未修改仓库文件。

---

## 1. 执行摘要

- 7 个 Feature 共 62 个 Markdown（约 8,400 行、1.06 MB），主体结构为「索引 / PRD / UXUI / TECH / DEV(LOG) / TEST_PLAN / TEST_REPORT / CLOSE」。**主体文件（索引、PRD、TECH、CLOSE）已通读 7/7**；DEV_LOG、TEST_PLAN、AUDIT 这类超长过程记录按章节抽查（见 §2）。
- 长期价值集中在四类：**数据根与存储契约**（F1/F2/F3）、**素材/设备领域模型与命名契约**（F2/F3）、**MCP 本机直连与分类披露**（F4/F7）、**「v1 不保留兼容层」的整改原则与复用判定**（F5/F6）。其余是一次性验收取证、审查流水与已废弃的中间方案。
- **最重要的三处失效**（详见 §6）：
  1. 存储初始化触发点已从「`on_load` 自动建四目录」变为「用户开面板后 `POST /storage/open` 走生命周期」（C-01）。
  2. F2/F3 大量记录的 **Agent 导入提案 / elicitation 聊天审批 / `requires_new_approval` / `skipped_assets`** 在现行代码中已完全不存在（C-04），F2 TECH 标为「已确认」的 SPEC‑001 C 与 Q‑04 A 因此全部失效。
  3. Alembic 迁移链（F2 0001–0004、F3 0005–0011、F5 `0001_v1_baseline`）已被彻底删除，现在是 `SCHEMA_REVISION = 1` + `create_all`（C-05）。
- F1–F4 引用的 6 个文档目标（`docs/local-storage.md`、`docs/mcp.md`、`docs/development.md`、`docs/architecture.md`、`docs/equipment.md`、`docs/requirements.md`）**全部不存在**，被 F5 迁移到 `docs/domains/*`、`docs/integrations/*`、`docs/development/*`。22 个归档文件含此类死链（C-03，纯路径问题，低风险）。
- 归档自身存在**索引指向不存在附件**的缺陷（F1 `00_FEATURE_INDEX.md:13-14` 指向 `REVIEW-001_report.txt`/`REVIEW-002_report.txt`，实际存在但在 `assets/reviews/` 下且命名可用；而 `assets/reviews/REVIEW-001_code_state.md` 等 .md 未被索引提及），属可修文档瑕疵，不是设计问题。

---

## 2. 覆盖统计与文件清单

三层口径：**清点**＝只列文件名/大小；**通读**＝逐行读完全文；**代码核对**＝对照 `astrophoto/`、`nodes/`、`extension/`、`mcp/src/`、`frontend/src/`、`tests/`、`docs/` 并给行号。

| Feature | md 数 | md 行数 | 非 md 附件 | 通读 | 部分读 | 未读 | 代码核对 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 01 mcp-storage-init | 9 | 433 | 26 | 9/9（含两份 code-state、TEST_PLAN、TEST_REPORT） | — | 0 | 是（`astrophoto/host/extension.py`、`database/manager.py`、`storage/*`、`docs/domains/storage.md`） |
| 02 equipment-image-data-integration | 11 | 1,985 | 15 + 4 个 `*_INPUTS.json` | 00/01/02/03/06/07 | 04（章节标题 + 抽样）、05（章节标题） | `assets/reviews/REVIEW-001.txt`(37KB)、4 个 JSON 输入包、`assets/test-runs/*.xml` | 是（agent-imports/elicit 全仓无命中、数据库迁移、MCP 分类） |
| 03 asset-equipment-storage-integration | 11 | 1,581 | 43（多为 PNG 证据） | 00/01/02/03/07 | 04、05、06（章节标题） | `assets/DEEPSEEK-*.md`(13KB)、PNG、`*.sha256` | 是（受管路径、名称唯一、MCP 工具表、`storage/Local`） |
| 04 agent-asset-management | 8 | 400 | 6 | 8/8（DEV_LOG 前 120 行、TEST_PLAN 前 60 行） | — | 0 | 是（`frontend/src/host/notify.ts`、`docs/integrations/mcp.md` 无 token/审批） |
| 05 docs-reorganization | 8 | 846 | 0 | PRD / CLOSE / CONTENT_AUDIT / DEV / TEST_REPORT / REVIEW | DEV_LOG（177–300 关键决策段 + 全部标题）、TEST_PLAN（标题） | — | 是（V1 处置清单 vs 现行 `database/`、`api/routes.md`） |
| 06 v1-legacy-remediation | 8 | 2,046 | 0 | PRD / DEV(前 140 行) / CLOSE | AUDIT（1–40、57–80、382–400、全部标题）、REVIEW（标题）、TEST_REPORT（前 50 行） | AUDIT 正文 §6–§7（逐文件/逐用例清单，约 1,700 行） | 是（`SCHEMA_REVISION`、`create_all`、测试中的 alembic 退役断言、`toast` 新 API） |
| 07 agent-knowledge-software | 7 | 1,107 | 0 | PRD / CLOSE / REVIEW / DEV(前 120 行) | DEV_LOG（300–372 + 全部标题）、TEST_PLAN（未读，仅由 DEV 引用推知存在） | TEST_PLAN 全文 | 是（节点名与本地化、`discovery.py` 分类、`deletion.py` 确认流、`docs/api/mcp/README.md` 八类） |

未读取原因：附件多为二进制截图、pytest XML、SHA-256 清单与临时输入包，任务明确要求只清点；`AUDIT.md` §6–§7 是 327 文件/360 用例的逐项状态表，价值在于当时的完成度而非长期契约；`TEST_PLAN` 在 F3/F6/F7 中主要是用例矩阵，其结论已被 TEST_REPORT/DEV_LOG 复述。

---

## 3. 逐 Feature 信息提取清单

每条标注类型：【用户已确认需求】【文档主张】【历史决策】【代码实际行为】【测试覆盖】【推断】。

### 3.1 F1 `2026-11-22-01-mcp-storage-init`（扩展启动初始化数据根）

- **EARLY-01** 安装扩展后启动 ComfyUI 即自动创建 `config/`、`database/`、`storage/`、`runtime/` 四个顶层目录和 `config/manifest.json`、`config/settings.json` 两份 JSON，无需 MCP、无需手工创建。【用户已确认需求】`01_PRD.md:7-9,29,47-50`（FR-01…FR-04、AC-01）。**触发点已改变，见 C-01。**
- **EARLY-02** 统一触发时机定为 V3 `on_load()`，取代早期「MCP `init()` 工具」入口（原 D-01 被 D-08 取代）。【历史决策】`01_PRD.md:63-67`。
- **EARLY-03** 已初始化实例缺失 `database/`/`storage/`/`runtime/` 时，在取得实例锁后、打开业务存储前**一次性补齐全部缺项**，只建顶层目录、不覆盖文件、不建占位库。【用户已确认需求】`01_PRD.md:29,62`、`03_TECH.md:44`（`ensure_top_level_directories(root)`）。
- **EARLY-04** 根协调锚点从账号级 `~/.astrophoto-control/` 迁到数据根内 `config/`，不读取也不迁移旧外部记录。【历史决策】`01_PRD.md:71`（D-12）、`03_TECH.md:7-12`。**现行实现确认仍在根内**：【代码实际行为】`astrophoto/storage/data_root.py:54`（`anchor / "config/roots.json"`）、`:292,425`（`runtime/locks/host.lock`）、`docs/domains/storage.md:101`。
- **EARLY-05** 配置 JSON 字段契约：`manifest.json` 有 `instance_id`、`initial_workspace_id`、`initialized`、`format_version: 1`；`settings.json` 有 `schema_version: 1`、`revision`（从 0 起、保存时递增、用于拒绝过期写入）、`workspace.default_workspace_id`（首建时等于 `initial_workspace_id`）、`workspace.write_policy=default`、`imports.default_mode=reference`、`cache.path=<root>/runtime/cache`、`cache.max_size_gb=20`。【文档主张】`03_TECH.md:57-58`。**未核对**：现 `astrophoto/core/config.py` 字段是否仍一致（本轮未读）。
- **EARLY-06** 目录补齐的失败语义：目标路径非目录→报路径冲突并保留现场；权限/只读/空间不足→报真实原因；并发 `mkdir` → `FileExistsError` 后复核目标，若目标已消失则抛带绝对路径的 `STORAGE_INITIALIZATION_FAILED`（保留异常链）；部分成功保留已建目录，下次启动从磁盘现状继续。【文档主张】`03_TECH.md:38,62`、`04_DEV_LOG.md:82`（LOG-003 / R-03）。
- **EARLY-07** 验收范围被用户主动收窄为「只验收 AC-01 首建结构与两份 JSON 可读、ID 合法、默认工作区 ID 等于首建工作区 ID」；重启、目录补齐组合、路径冲突、JSON 损坏、真实宿主安装全部**退出本次验收**。【用户已确认需求】`01_PRD.md:73`（D-14）、`05_TEST_PLAN.md:15-17`、`07_CLOSE.md:14`。**这是「归档验收=通过」与「功能未全验」并存的原因，后续引用时不得把 F1 当作全场景已验证。**【测试覆盖】`06_TEST_REPORT.md:9`（1/1 通过，Windows 10.0.26200 / Python 3.12.16）。
- **EARLY-08** K-001（把 `docs/local-storage.md` 拆成「当前契约 / 历史交付基线」）**用户选择不合并**，理由与提案原文保留在 `07_CLOSE.md:23-28`。目标文件现已不存在（C-03）。【历史决策】

### 3.2 F2 `2026-11-22-02-equipment-image-data-integration`

- **EARLY-09** 本期把「设备 / 设备组合 / 图像数据」三个域的前后端、MCP 工具、`storage/` 与 `database/` 内部结构放在同一个 Feature 联合交付。【用户已确认需求】`01_PRD.md:7,18-19`（D-01/D-04）。
- **EARLY-10** 设备与组合的领域规则：组合允许保存不完整配置；**删除组合=隐藏并释放名称、保留 ID 与历史引用、用归档承接恢复**（Q-02 B）；禁止新增已归档设备的引用，允许移除。【用户已确认需求】`01_PRD.md:49`（FR-02）、`03_TECH.md:44`（Q-02）。
- **EARLY-11** 素材与项目的组织规则：项目=虚拟文件树根，文件夹可多层，拖放只改逻辑位置不动磁盘；同一项目内不得重复引用同一素材，跨项目可重复引用；项目树选中目录决定新建父级；Esc 取消、回车保存。【用户已确认需求】`01_PRD.md:56-66`、`02_UXUI.md:10`。
- **EARLY-12** 素材列表只有「全部素材」「项目」两个标签，顶部更多菜单（新建集合、收录正式产物、Agent 待审批、刷新）已移除；导入入口为「导入单张」「批量导入」，复制模式点击即开文件选择、登记模式进路径表单。【用户已确认需求】`01_PRD.md:68,72`。
- **EARLY-13** 设置首页固定「设备 → 软件管理 → 配置」三项顺序，移除「知识库 / 用户记忆与隐私 / Agent 上下文与 MCP / 系统状态」入口。【用户已确认需求】`01_PRD.md:153-155`（D-15/AC-23）。
- **EARLY-14** 错误与反馈统一走 ComfyUI 宿主通知，表单校验、版本冲突、加载重试、详细诊断留在页内；**成功拖放不产生任何提示**。【用户已确认需求】`01_PRD.md:165-167`（D-17/AC-25）。
- **EARLY-15** 删除存储位置时把受管文件迁移到用户选定的其余可写位置，最后一个位置受保护；仅登记的外部文件保留原路径。【用户已确认需求】`01_PRD.md:171`（D-18/AC-26）。**现行仍在**【代码实际行为】`docs/domains/storage.md:15`（位置删除/迁移/限额）。
- **EARLY-16** 侧栏底部全局任务框：折叠/展开、阶段与已处理/总量、结束记录仅从当前会话清除、刷新后从服务端恢复、直传中断需重选原文件。【用户已确认需求】`01_PRD.md:175-177`（D-19/AC-27）。**现行仍在**【代码实际行为】`docs/domains/storage.md:61`。
- **EARLY-17** 子帧成组与多盘直写：每个文件独立素材 ID、组内顺序、每组在所用位置各建一个目录；默认单盘，多盘需显式开启；同物理盘共享写队列，拓扑不明时串行；中断保留已完成帧、重放返回原结果。【用户已确认需求】`01_PRD.md:101-103`（AC-28）、`03_TECH.md:17-31`。
- **EARLY-18** MCP 待批提案有效期：24 小时到期、无到期字段的旧提案同样 expired、同时待批上限 100；混合分组导入预检有效期 30 分钟。【历史决策】`03_TECH.md:35`。**已随 C-04 失效**（提案机制整体移除）。
- **EARLY-19** 直传暂停与恢复：无上传在跑时返回 `paused` 可续传；用工作区租约 + 持久写入意图保护；目标位置消失返回 `DIRECT_IMPORT_REPLAN_REQUIRED`；任务列表合并活动任务与最近 16 项暂停/终态，逐帧错误上限 100。【文档主张】`03_TECH.md:39`。部分仍在（`docs/domains/storage.md:61` 提到暂停直传可继续），但**错误码清单未核对**。
- **EARLY-20** 绑定期版本变化的已确认口径 **SPEC-001 C**：`import_failed`（启动前）与 `binding_failed`（绑定阶段）都带 `requires_new_approval: true`；该字段按状态动态计算、不写库、重试成功后自动消失。连带记录了 A/B/C/D 四方案取舍与「版本单调递增导致重试永不成功」的关键洞察。【历史决策】`03_TECH.md:62-98`、`06_TEST_REPORT.md:128-141`。**代码已无该字段（C-04）；但「版本单调递增→重试不可能成功」这条推理对任何后续审批式流程仍成立，值得保留。**
- **EARLY-21** 已登记同源口径 **Q-04 A**：登记模式下指纹一致的已存在源计 `skipped`，不加入本次项目、不写批准属性、不建绑定，组仍为 `partial`，返回 `skipped_assets[{asset_id, reason:"ALREADY_REGISTERED"}]`；复制模式不做跳过。【历史决策】`03_TECH.md:100-133`、`01_PRD.md:197,210`。**代码已无（C-04）。**
- **EARLY-22** 测试与关闭结论：`INCOMPLETE`（已执行 45/54 TC 通过，24 Full + 21 Partial，0 产品缺陷），未覆盖真实 MCP 客户端、真实卷迁移、双物理 SSD、1000 帧、任务框、异常库；`ENV-001`（Vitest 并行 4 文件动态导入失败）记为环境问题。【测试覆盖】`06_TEST_REPORT.md:13,99-103,127`、`07_CLOSE.md:3,12`。用户明确接受缺口后按例外关闭。【用户已确认需求】`07_CLOSE.md:34-36`。

### 3.3 F3 `2026-11-24-03-asset-equipment-storage-integration`

- **EARLY-23** 素材分四类：子帧组（subframe collection）、视频、主帧、图像结果；子帧组可追加多个文件夹，主帧/图像结果各为单文件；视频不支持校准绑定。【用户已确认需求】`01_PRD.md:27,47`。
- **EARLY-24** 受管文件路径契约：默认工作区 `storage/Local`，复制素材为 `objects/{subframes|videos|masters|images}/<素材名称>/<原始文件名>`，不在目录或文件名里放 UUID；同名冲突拒绝覆盖、不静默改名。【用户已确认需求】`01_PRD.md:29`、`03_TECH.md:5`。**现行一致**【代码实际行为】`docs/domains/storage.md:33-35,119`。
- **EARLY-25** 四类素材名称**全库唯一**：忽略首尾空格、大小写折叠、Unicode NFC 规范化；子帧文件名不参与唯一约束；移除登记后名称可复用；已存在的测试重名升级时追加数字后缀。【用户已确认需求】`01_PRD.md:205`、`03_TECH.md:136`。
- **EARLY-26** 素材绑定快照语义：绑定时保存设备与滤镜快照，之后设备/组合被修改或归档不自动改写历史；用户可主动解绑或重绑；`filter_state = selected | none | unknown`，具体滤镜必须来自所选组合，组合无滤镜才可显式选「无」，未选组合不选滤镜。【用户已确认需求】`01_PRD.md:47,176`、`03_TECH.md:58-64`。
- **EARLY-27** 校准主帧模型：一份主帧=一条独立记录+一个文件，不引入版本组；类型 `dark|bias|dark_flat|flat`；`revision` 仅用于同记录并发控制；Light 可挂 Dark/Bias/Flat，Flat 可挂 Bias/Dark Flat；比较相机、ISO/Gain、Offset、Binning、读出模式、滤镜、组合，Dark/Dark Flat 加曝光、Flat 加组合与滤镜；**温度只存原值不比较**（D-10）；差异与未知只提示不阻止绑定（DEV-093/Q-10）。【用户已确认需求】`01_PRD.md:91-105,172`、`03_TECH.md:80,93`。**温度不比较现行仍需核对**（未读 `astrophoto/assets/catalog/rules.py`）。
- **EARLY-28** 校准状态三值 `calibrated|uncalibrated|unknown`，默认 unknown，与帧类型和是否绑定主帧相互独立；绑定主帧≠已校准。【用户已确认需求】`01_PRD.md:31,105`。
- **EARLY-29** 项目名称/路径契约：项目名项目库内唯一；同一父目录下文件夹与素材节点共用名称唯一约束；节点名不含 `/`；逻辑路径以 `/` 开头，`/` 表示项目根；批量建树「已存在文件夹视为满足、缺失父目录自动创建、有阻断冲突则整体不建」。【用户已确认需求】`01_PRD.md:65`、`03_TECH.md:70`。
- **EARLY-30** 删除/移除的语义分层：移除素材引用只删项目关系；空文件夹可直接删；删非空文件夹或项目先示影响数量再删结构、保留素材与文件；素材移除登记保留磁盘文件。【用户已确认需求】`01_PRD.md:67`。**已被 F7 FR-chat3-007 统一删除改写**（见 EARLY-73）。
- **EARLY-31** 数据库迁移链（当时的事实）：0001 设备、0002 摄影素材库、0003 子帧成员、0004 组合删除标记、0005 新素材/项目/校准表、0006 清理旧关系、0007 图像绑定、0009 素材名称、0010 `collection_directories`、0011 旧子帧组补齐；`0002_photography_library` 是当时基线。【文档主张】`03_TECH.md:11,66,99,138`。**已全部删除**（C-05）。
- **EARLY-32** MCP 工具面（当时）：设备/组合 12 个按名称操作的工具（`equipment_*`、`optical_train_*`，英文枚举、排序+不透明 keyset 分页，删除需可信聊天审批）；素材/校准/项目 27 个（后因主帧并入降为 26）。【文档主张】`03_TECH.md:103-118,126`、`00_FEATURE_INDEX.md:24-25`。**数量与授权模型均已改变**（C-06）。
- **EARLY-33** MCP 可省略字段：用 Pydantic 2.14+ 的 MISSING 区分「未传」与「显式 null」，生成 schema 不外露该标记；仅对允许清空的字段保留 null。【文档主张】`03_TECH.md:148-150`。**测试覆盖**：当时 `mcp/tests` 覆盖设备/组合/素材/项目更新。
- **EARLY-34** 目录列表分页语义：在 SQLite 读事务内按摘要筛选、排序、分页，再补齐当页位置与子帧统计；分页期间可读到新写入；锚点消失返回 `REVISION_CONFLICT`。【文档主张】`03_TECH.md:157`。
- **EARLY-35** 前端通用视觉约束：适配 ComfyUI 窄侧栏、紧凑字号、中英文与长文案不遮挡、可展开分区统一用线条箭头折叠控件（禁用浏览器实心三角）、仅在用户明确要求时用 Computer Use 检查界面。【用户已确认需求】`01_PRD.md:15-17`、`00_FEATURE_INDEX.md:13`。
- **EARLY-36** 环境事实：当机只有一块在线 NVMe 物理盘，双独立 SSD 吞吐无法验收；同盘多目录不计入该用例。【测试覆盖】`07_CLOSE.md:22`。**该结论有保质期**（换机即失效）。

### 3.4 F4 `2026-11-25-04-agent-asset-management`

- **EARLY-37** 本机可信直连**取消业务 token、聊天审批与引用/版本/影响确认门槛**：`Authorization` 不再作为 Agent 身份判据；但数据约束、事务、路径所有权仍是实现正确结果的机制，不作为人工审批门槛。【用户已确认需求】`01_PRD.md:45-47`、`03_TECH.md:5,8`。**现行一致**【代码实际行为】`docs/integrations/mcp.md` 全文无 token/Bearer/审批（`rg` 无命中）。
- **EARLY-38** 各类删除的已确认结果（高价值领域规则）：删设备→解除现有组合/主帧的当前关联但**保留素材历史快照**；删组合→不再可选，已有素材保留历史设备信息；注销素材→删登记与各项目节点、保留项目与磁盘文件，已绑定主帧自动解绑；Storage 删除→只删 AstroPhoto 受管文件（含数据根外的外置工作区受管文件），**归属判断不能只看是否在 `.astrophoto` 内**；移除位置 ≠ 删除该位置全部受管文件；删项目/文件夹→只删结构与引用。【用户已确认需求】`01_PRD.md:51-56`。**主体已被 F7 FR-chat3-007 强化为「统一删除 + 影响确认」**（EARLY-73）。
- **EARLY-39** 并发语义：同一字段以最后提交者为准，未提交字段不变；更新目标不存在→报告不存在，不重建、不伪报成功；删除目标不存在→明确报告已不存在。【用户已确认需求】`01_PRD.md:57`。
- **EARLY-40** 连接与自动发现：`--comfy-url`/`COMFYUI_URL` 显式优先且**显式地址不可达时不自动切换**；未配置时先找 Desktop（端口锁须核对 PID 与监听端口），再回退 `127.0.0.1:8188`、`127.0.0.1:8000`，并须验证「可访问 + 已加载扩展」；多实例必须由用户指定；MCP 先于 ComfyUI 启动、断连、Desktop 重启后重新发现，进行中操作不切换目标。【用户已确认需求】`01_PRD.md:75-79`、`03_TECH.md:6`。
- **EARLY-41** 导入任务来源绑定：自动模式把导入任务的地址与存储实例 ID 写入 MCP 自己的 SQLite，重启后按实例 ID 核对，原地址失效时仅「唯一匹配实例 ID」才恢复查询。【文档主张】`03_TECH.md:6`、`04_DEV_LOG.md:23-24`。
- **EARLY-42** MCP 六类渐进披露（FR-04）：初始只暴露 `list_tool_categories`、`list_category_tools`、`call_tool` 三个入口；按 connection/equipment/equipment_groups/library/projects/storage 展开；**分类披露不是授权边界**，按已知名称直接调用仍然有效；未实现的画布工具不展示。【用户已确认需求】`01_PRD.md:114-119`、`03_TECH.md:13-15`。**入口与语义现行一致**，但分类集合已扩到 8 类【代码实际行为】`docs/api/mcp/README.md:16-23`、`mcp/src/astrophoto_mcp/discovery.py:22`。
- **EARLY-43** 技术坑（可复用）：FastMCP 4.2.0 **不支持 server-level transform 与 SkillsExtension 共存**，必须把 `CatalogTransform` 装在 `local_provider` 上，否则 Skill 资源被隐藏；目标中间件须跳过发现与代理外层，内部真实工具调用仍要绑目标与任务来源。【文档主张】`03_TECH.md:15`、`04_DEV_LOG.md:75`。
- **EARLY-44** 产品 Skill 交付方式：Skill 随 MCP wheel/sdist 分发，`astrophoto-mcp --install-skill <skills父目录>` 导出；同名已存在报错不覆盖；客户端原生发现与磁盘加载需分别验收。【用户已确认需求】`01_PRD.md:99`、`03_TECH.md:11`、`04_DEV_LOG.md:30-31`。
- **EARLY-45** 验收事实与缺口：Pi 1.6.0 + OpenCode Go Plan 的 **DeepSeek V4.1 Flash** 真实 stdio 跑通 11 次业务工具调用、导入任务 `IMP-A136D026`、重复建项目得 409 `REVISION_CONFLICT`；**首次只给 read 权限时工具未进入模型可用列表，公开回读证实零写入**（权限最小化的可验证证据）。缺口：真实 Desktop 端口锁、第二物理卷、现场订阅断线、逐调用透传。【测试覆盖】`06_TEST_REPORT.md:7,11,17`、`07_CLOSE.md:3`。
- **EARLY-46** 知识候选 K-chat1-001/002 已写入（Pi 联调步骤 → MCP 文档；端口自动发现 + Desktop 实机验证分别列明 → 开发文档）。【历史决策】`07_CLOSE.md:7-13`。**落地目标文件已改名**（`docs/mcp.md`→`docs/integrations/mcp.md`，`docs/development.md`→`docs/development/setup-and-testing.md`）。

### 3.5 F5 `2026-11-25-05-docs-reorganization`

- **EARLY-47** 文档按「产品 / 架构 / 领域 / 集成 / 开发」重组并提供导航，现行说明须区分「历史 / 规划 / 未验证」。【用户已确认需求】`PRD.md:12-15`（FR-chat1-001 AC-01/AC-02）。
- **EARLY-48** 接口文档体系要求（对写 docs 有长期约束价值）：`docs/api` 分 HTTP 与 MCP；逐接口记录方法、参数类型/默认/约束、成功码与结果、错误、鉴权与大小限制、副作用、重试、源码/测试依据；**动态清单以运行时 `list_category_tools` 为准，分类不是权限边界**；无法确认的信息显式标缺口，不伪造 Schema 或示例；隔离数据示例且标注「示意/实测」。【用户已确认需求】`PRD.md:22-36`。
- **EARLY-49** 漂移检查：`scripts/api_inventory.py` / `scripts/render_api_reference.py` 生成清单与参考页，`tests/packaging/test_api_inventory.py` 做漂移断言；Schema 枚举比较按**成员集合**而非顺序。【用户已确认需求】`PRD.md:25,34`、`CLOSE.md:20`（K-chat1-002）。**现行仍在**【代码实际行为】`docs/api/inventory.json`、`docs/api/http/routes.md` 存在，`tests/packaging/test_api_inventory.py` 存在。
- **EARLY-50** V1 首次交付兼容边界（v3）：新安装从空 Data Root 以当前 v1 基线初始化、可重启继续用；开发期数据库与内容**无需迁移或保护**；遇不兼容库给出可辨认错误并指引新 Data Root。【用户已确认需求】`PRD.md:43`。**已被 F6 的 D1 进一步简化为「无迁移脚本」**。
- **EARLY-51** V1 处置清单（八行，逐项「对象→处置」）：0001–0011 合并为 `0001_v1_baseline`；退役 `/library/import-requests`、`/library/approvals`；退役 `/library/uploads` 与 `assets/import` 的 `uploads`；移除 `/library/sessions`、`assets/<id>/sessions`、`GET /assets`、`GET /assets/<id>/availability`（拍摄会话归规划）；移除旧孤立校准主帧聚合/编辑补建/项目回退；移除设备/组合 `expected_version` 与项目删除确认令牌；**保留**缓存/位置验证与重定位/卷额度/整库搬迁为维护用途并列入 V1 API；节点/Siril/正式产物登记接口保留。【历史决策】`DEV.md:94-107`。**除「0001_v1_baseline」外，其余仍可作「何者是产品能力、何者是开发期遗留」的判定依据。**
- **EARLY-52** 调查基线数字（有时效）：快照 105 条 HTTP 定义（含 15 条暂缓科学/Siril），MCP 自动/显式本机/显式非本机 39/38/2，另 3 个发现入口；`COMFYUI_URL=http://example.test` 时 auto 分组只剩 2 个工具（环境依赖 bug）。【文档主张】`DEV_LOG.md:188`。**数字已过时（C-06）；「auto 分组受 COMFYUI_URL 影响」这一缺陷类型值得保留为回归点。**
- **EARLY-53** 三轮独立审查的实质发现（对写测试有长期价值）：
  - P1 WAL：V1 首建事务只在 WAL 中时，`immutable=1` 探测会误判并把健康库判为 `DEV_SCHEMA_RESET_REQUIRED`；修复为读一致快照（含已提交 WAL）。【文档主张】`REVIEW.md:16`。
  - P1 无效字段：`confirmed`/`revision` 被接受但不消费，`confirmed:false` 仍删成功 → 必须「只接受空对象/有效字段，否则 400」。【文档主张】`REVIEW.md:17,50`、`DEV_LOG.md:233`。
  - P2 文档回执与错误码不符：`POST /storage/init` 返回 `checks`（非顶层 `workspaces`）、直传用 `entries[].workspace_id`、项目成环返回 `INVALID_LIBRARY_REFERENCE`（文档写 `FOLDER_CYCLE`）。【文档主张】`REVIEW.md:19`。
  - P1 目录写入 `revision` 无校验：`PATCH/DELETE /catalog/*` 收到 `revision:999` 仍 200 落库，而前端仍保留 `REVISION_CONFLICT` 重试路径 → 多窗口静默覆盖。【文档主张】`REVIEW.md:86`。**这一条后来按「显式 revision 才校验」处理**（`DEV_LOG.md:272`）。
- **EARLY-54** 关闭状态与知识选择：Feature **未完成最终验收**即归档（完整正式 RUN、TASK-chat1-006 独立复审、兼容清理均未完成）；三条知识候选（接口字段双向核对、Schema 枚举按集合比较、Windows 命令排错）**用户选择不写入长期知识**。【用户已确认需求】`CLOSE.md:7-11,15-28`。
- **EARLY-55** 运行数字：RUN-chat1-001 239 passed/2 skipped；RUN-chat1-002 309 passed/2 skipped（131 后端+HTTP、98 MCP、6 接口/导航、6+2 打包、66 前端）。【测试覆盖】`TEST_REPORT.md:23,48`。

### 3.6 F6 `2026-11-25-06-v1-legacy-remediation`

- **EARLY-56** 五条用户决断（本批最有复用价值的原则集）：
  - **D1** 删除 Alembic 基线与依赖，以 SQLAlchemy metadata 为唯一 Schema 源，用 `create_all` + 现有 `expected_schema()` + 独立 `SCHEMA_REVISION` 常量；开发期库可重建。【用户已确认需求】`PRD.md:21`。
  - **D2** 宿主 API 只用目标宿主新接口，删除旧宿主适配分支（含 `notify.ts` 的 `toast.add`）；基线 Backend 0.46.0 / Frontend 1.59.6；宿主通知不可用时的**页内反馈保留**。【用户已确认需求】`PRD.md:22`。**现行一致**【代码实际行为】`frontend/src/host/notify.ts:8`（`app.extensionManager.toast[kind]`）。
  - **D3** **保留**工作区搬迁 `storage/migration.py` 与 `/storage/migrations/*`（当前产品能力，只清旧回执/旧目录格式），保留 `DEV_SCHEMA_RESET_REQUIRED` 等 fail-fast。【用户已确认需求】`PRD.md:23`、`AUDIT.md:27-39`。
  - **D4** 每个概念只留一个 canonical API 名，清 `asset_id`/`output_id`、`asset_type`/`result_type` 等同义别名，并同步 HTTP/MCP/前端/文档/测试；`catalog.CAPTURE` 的「模型列名↔API 名」映射**保留并改名**（属映射，不是别名）。【用户已确认需求】`PRD.md:24`。
  - **D5** 验证必须能重启 8188 宿主并跑真实宿主集成 + `pnpm -C frontend test:host`，分别记录真实宿主与离线结果。【用户已确认需求】`PRD.md:25`。
- **EARLY-57** 「不是兼容层」的判定清单（避免误删的边界，长期有效）：工作区搬迁、`DEV_SCHEMA_RESET_REQUIRED`、`RECOVERY_REQUIRED`/`SOURCE_CHANGED`/`COPY_VERIFY_FAILED`/`STORAGE_BUSY` 与重试/租约/清理、系统窗口不可用回退网页浏览、宿主通知不可用回退页内反馈、`catalog.CAPTURE` 映射、`frontend/src/vendor/comfyui/**`、FastMCP `mode="legacy"`、ComfyUI 工作流序列化 `{image}`/`canvasDataURL`、`widget.options.getValue/setValue` 与 `serializeValue`。【历史决策】`AUDIT.md:27-39,386-395`。
- **EARLY-58** 31 项发现的可复用类型（P0 6 / P1 13 / P2 8 / P3 3 / info 1）：双 Schema 源、`output_id` 与 `asset_id` 双写、FITS 对旧输出兜底、`command_id` 可选+读取端默认 `"autostretch"`、旧路由 `/previews/autostretch`、旧候选目录恢复、`type`/`master_type` 双名、暴露内部表名 `catalog_kind`、MCP 旧 untyped 文本回执、死 token 校验、`toast.add`、`app.ui.settings.settingsValues` 手写持久化、canvas 预览设置校验但不保存、从未抛出的错误码、`image_result_type` 缺省 `master_frame`、pre-commit Ruff 版本落后、500ms 轮询代替宿主设置事件。**判据统一为「是否为了旧版本/旧数据仍能工作」。**【文档主张】`AUDIT.md:69-75` 与各 F-chat1-0xx 条目。
- **EARLY-59** 验证矩阵（关闭时的真实数字）：离线 230 passed/5 skipped/1 deselected；MCP 97 passed；打包 18 passed；Vitest 16 文件 139 passed；真实宿主 host pytest 1 passed/84 deselected，Classic 与 Nodes 2.0 书签均通过；CI Python 3.11/3.12 通过。【测试覆盖】`TEST_REPORT.md` RUN-chat2-005、`CLOSE.md:9-10`。未覆盖：真实 Siril CLI、第二物理卷、npm 无 1.59.6 类型包（vendored 组件实为 1.59.1）。
- **EARLY-60** 三条知识候选（**待用户选择，未落地**）：改公开字段时用真实维护脚本的计划函数+夹具跑 HTTP 预检并同时断言「新字段可用/旧字段被拒」；宿主设置持久化测试要覆盖「HTTP 拒绝 / 写入成功但回读断网 / 另一标签页先保存」；端到端验证前先确认 Data Root 与队列，部分失败先对账再续。【历史决策】`CLOSE.md:15-23`。

### 3.7 F7 `2026-11-25-07-agent-knowledge-software`

- **EARLY-61** 节点来源与聚合（FR-chat3-001 v2，替代 v1 单素材节点）：文件来源接受本地单文件或库/项目非组素材；文件夹来源接受本地目录或子帧组（跨位置子帧组按成员聚合，**不虚构单一目录**）；聚合节点把多种输入复制到同一临时目录并输出该目录，**默认不递归**、同名加后缀、保留原文件与副本对应关系，空间不足/不可读时阻止「不完整结果被当作成功」。【用户已确认需求】`PRD.md:24-32`。**现行一致**【代码实际行为】`nodes/scientific.py:50-113`、`docs/domains/node-list.md:10-17`。
- **EARLY-62** 分层软件节点清单 SOP（FR-chat3-002）：每软件一份软件描述 + 按分类拆分的操作清单；统一代码据清单生成并注册节点；**每软件保留独立 CLI 适配，禁止执行 Agent 提供的任意 shell 命令**；处理节点输出独立结果路径，原始结果与预览分离。【用户已确认需求】`PRD.md:45-53`。**知识已落地**【代码实际行为】`docs/domains/node-list.md` 存在并按「公用节点 / Siril 分类」列表。
- **EARLY-63** 素材变更自动同步（FR-chat3-003）：素材事务提交后经 ComfyUI 消息通道通知，侧栏/项目选择器/来源节点重新读取；刷新保留筛选、选择、连线与草稿；**暂时离线或请求失败不得误判为已删除**；异步导入部分成功要展示已成功结果。【用户已确认需求】`PRD.md:58-62`。
- **EARLY-64** MCP 在线画布（FR-chat3-004）：页面/工作流/图范围共同定位；写入前核对实际图对象、内容版本与编辑状态；批量命令先预检并回报实际执行项；已占用输入须显式要求替换。【用户已确认需求】`PRD.md:64-69`、`DEV.md:83-88`。
- **EARLY-65** 节点调参与六图预览（FR-chat3-005）：每轮基于**同一份节点输入**，最多一组参数；预览=最长边 1024 等比全图 + 中心与四角 512×512 原始像素裁片；候选参数**需显式写回**，工作流另行保存。【用户已确认需求】`PRD.md:71-76,103-107`。
- **EARLY-66** 三层记忆（FR-chat3-006，**未授权实施，仅设计**）：记忆由扩展统一管理、复用扩展现有 SQLite 按用途分表、Agent 只经 MCP 公开 API；Workflow 记忆=用途/适用素材/决定/推荐版本+变更原因；Canvas 记忆=结构理由/待检查项并与记录时版本绑定，结构变化后标「已变更」而不用历史覆盖实时图；Node 记忆=参数/输入特征/结果与评价，仅用户确认才晋升为跨工作流经验；全局操作日志记录操作者/动作/对象/时间/任务/结果，**不保存整段对话、完整记录或大图**；用户偏好仅在明确授意时写入、单次调参不自动成为偏好；检索优先级「本次指令 > 该工作流规则 > 全局偏好」。【用户已确认需求】`PRD.md:78-99`。**现状：`docs/product/memory/overview.md` 存在但未核对实现。**
- **EARLY-67** 统一素材删除（FR-chat3-007，**替代此前「Agent 选择保留或删除」方案**）：素材与单个子帧删除统一由素材库完成，移除独立 MCP 物理文件删除工具；按文件归属自动决定——外部引用只移除登记保留原件，受管文件连登记带文件删除；不设回收站；存在项目引用/校准关联/来源关系时须先说明影响并取得用户同意，**用户确认关联不自动绕过文件保护**；共享/修改/替换/占用/不可访问文件要保护并报告。【用户已确认需求】`PRD.md:111-115`。**现行一致**【代码实际行为】`mcp/src/astrophoto_mcp/operations/library/deletion.py:38-130`（`deletion_impact` → `confirmation` code → `confirmed` 二次提交）。
- **EARLY-68** 侧栏标题区画布状态（FR-chat3-017）：删除独立状态区，正常只显示图标、异常显示「未连接/未就绪」，详情展示完整工作流名与主图/子图范围、未保存与只读、刷新按钮；**状态只反映本页与扩展的桥接，不表示 Agent MCP 会话连接，不提供目标切换**。【用户已确认需求】`PRD.md:117-120`。
- **EARLY-69** MCP 前五类工具简化（FR-chat3-018，39 个工具）：Agent 侧用名称/路径/枚举/短期编号；8 个分页工具用「绑定原工具+查询条件+目标实例+调用上下文」的短期续读编号替代长 cursor（可并行、无全局「上一页」、维持每页上限、编号失效明确停止）；`library_deletion_impact` + `library_remove`/`library_remove_subframe` 用短期确认编号+显式确认信号替代 `impact_revision`，**短编号不是授权证明**，变更/失效/重启须重新查询并再次征求同意；保留省略/null/[]/嵌套字段的真实含义，不改导入默认值（含 binning=1）。【用户已确认需求】`PRD.md:122-128`。**现行一致**【代码实际行为】`docs/api/mcp/README.md`、`mcp/src/astrophoto_mcp/operations/library/deletion.py`。
- **EARLY-70** Siril 软件面板（FR-chat4-001）：状态 / 连接 Siril / 获取 Siril 三段；检测到**唯一**可用 CLI 时自动复验并保存，多个时候选一次后连接，无可用时保留手动输入与下载指引；检测不自动安装；失败保留原配置与输入；区分目标版本与实际版本；移除面板内 Siril 命令展示区（不影响节点与接口）。【用户已确认需求】`PRD.md:130-133`。
- **EARLY-71** 天文知识库方向（FR-chat2-001，**仅方向**）：面向处理目标/适用条件/阶段与依赖/方法取舍/技巧/结果检查/排障；把 Siril GUI 教程转为节点工作流知识；**单节点用途与参数由未来 `list_node` 提供，知识库不重复节点参数契约**；示例参数不得当作通用规则；知识须可追溯来源并区分推断与缺口；视频需考虑语音/画面/时间位置与许可。【用户已确认需求】`PRD.md:135-141`。**未实现**（`docs/product/knowledge/overview.md` 为产品规划页）。
- **EARLY-72** 七项独立审查发现（画布/运行回执类，长期风险模式）：手动运行可能先于 MCP 请求出队而拿到错误任务 ID；异步等待期间画布变化导致提交与回执修订不一致；已提交任务回执淘汰后重复提交产生错误拒绝；换上游文件后 MCP 仍用旧 CLI 结果；素材事件未更新已打开的子帧组详情；宿主测试仍引用已删节点；`.comfyignore` 把本地测试数据打进 Registry。【文档主张】`REVIEW.md:30-36`。**均标「已修复，待独立复审」，修复后未复审。**
- **EARLY-73** 工具清点事实（2026-11-27 08:18）：新建 stdio 进程只读列举得到 **8 个分类、66 个业务工具、3 个发现入口**，与 `docs/api/inventory.json` 一致；同一聊天里已打开的旧 MCP 连接仍返回旧 `storage` 分类且没有 `library_deletion_impact`——**「新会话清单不能证明旧连接已更新」**。【测试覆盖】`DEV_LOG.md:311-316`。
- **EARLY-74** 关闭状态：无正式 TEST_REPORT，局部测试与缺口散在 DEV_LOG；Chat1 Pi 联调、Chat2 知识库、记忆与历史版本均未完成；K-chat1-001（Pi 联调轨迹+独立回读）**未被选择**。【用户已确认需求】`CLOSE.md:3-6,10-12`。

---

## 4. 值得保留并迁移进 docs 的知识点（按目标页建议）

| 编号 | 知识点 | 建议目标页 | 现有页面是否已覆盖 |
| --- | --- | --- | --- |
| EARLY-05 | `manifest.json` / `settings.json` 字段、`revision` 递增与过期拒绝语义 | `docs/domains/storage.md`（数据根/配置表） | 部分：有 `config/` 说明（`:117`），未见逐字段契约 → 待核对 |
| EARLY-06 | 目录补齐失败语义（路径冲突 / 权限 / 并发 `mkdir` / 部分成功续做） | `docs/domains/storage.md` | 未见等价段落 → 需补 |
| EARLY-20 | 「版本单调递增 ⇒ 固定版本的审批重试永不成功」的推理 | `docs/domains/assets.md`（导入/绑定失败语义） | 未见 → 需补（作为设计约束） |
| EARLY-24/25 | 受管路径 `objects/<类型>/<名称>/<原文件名>`、全库名称唯一（NFC+casefold、子帧不计） | `docs/domains/storage.md`、`docs/domains/assets.md` | 已覆盖（`storage.md:33-35`） |
| EARLY-26/27/28 | 绑定快照不可回写、`filter_state` 三值、校准主帧独立记录、温度不比较、校准状态独立于绑定 | `docs/domains/assets.md` | 待核对（未读该页细节） |
| EARLY-29 | 项目/节点命名与路径唯一约束、批量建树「已存在视为满足」 | `docs/domains/assets.md` | 待核对 |
| EARLY-30 + EARLY-38 + EARLY-67 | 删除/移除语义分层与「归属决定文件去向」、影响确认不可绕过文件保护 | `docs/domains/assets.md` | `deletion.py` 已实现；文档是否写全待核对 |
| EARLY-39 | 并发与「对象不存在」的统一语义（最后提交者生效、不重建、删除报已不存在） | `docs/api/http/contracts.md` 或 `docs/architecture/ownership.md` | 待核对 |
| EARLY-40/41 | 显式地址优先且不自动切换、Desktop 端口锁需核对 PID+监听、多实例须用户指定、任务来源按实例 ID 恢复 | `docs/integrations/mcp.md` | 部分（`docs/api/mcp/connection.md` 存在；恢复语义待核对） |
| EARLY-42/43 | 三入口渐进披露、分类非授权边界、FastMCP 4.2 `local_provider` transform 约束 | `docs/integrations/mcp.md` + `docs/api/mcp/README.md` | 前半已覆盖（`README.md:6-8`），FastMCP 约束未见 → 宜补 |
| EARLY-48/49 | 接口文档要素清单、运行时为清单权威、枚举按集合比较 | `docs/api/README.md`、`docs/development/testing.md` | 待核对（`docs/api/README.md` 提及漂移检查） |
| EARLY-51 + EARLY-57 | 「何者是产品能力、何者是开发期遗留」判定表 + 「不是兼容层」白名单 | `docs/architecture/ownership.md`、`docs/development/standardization.md` | 未见成表 → 高价值补充 |
| EARLY-56 (D1–D5) | 单一 Schema 源（`create_all` + `SCHEMA_REVISION`）、宿主 API 只留新接口、canonical 名称、真实宿主验证门禁 | `docs/architecture/overview.md`、`docs/development/testing.md` | D1 已成事实，但「为何无迁移脚本」的理由未见成文 → 宜补 |
| EARLY-58 | 31 类「兼容残留」模式清单（双名、默认命令名、暴露内部表名、手写持久化轮询…） | `docs/development/standardization.md`（检查项） | 未见 → 宜补为检查表 |
| EARLY-61/62 | 来源/聚合节点语义（不递归、同名加后缀、不虚构单一目录）+ 分层节点清单 SOP | `docs/domains/node-list.md`、`docs/domains/workflow.md` | 节点表已覆盖；SOP 方法论未见 → 宜补 |
| EARLY-63 | 素材变更通知与「离线≠已删除」判定 | `docs/domains/assets.md` | 待核对 |
| EARLY-65/66 | 调参预览范围（1024 全图 + 五张 512 裁片）、三层记忆的范围与禁区（不存对话/大图） | `docs/product/memory/overview.md`、`docs/product/workflow/overview.md` | 属产品规划，已存在页面 |
| EARLY-69 | 短期续读编号 / 确认编号契约与「编号不是授权证明」 | `docs/api/mcp/contracts.md`、`docs/api/mcp/library.md` | 待核对（F7 称已同步） |
| EARLY-53 | 四类测试模式：WAL 未 checkpoint 的重启、只接受空对象/有效字段的写入、回执字段与文档一致、陈旧 revision | `docs/development/testing.md` | 未见成条 → 宜补 |
| EARLY-60 | 三条宿主/契约验证手法（新字段可用+旧字段被拒、设置持久化三分支、部分失败先对账） | `docs/development/setup-and-testing.md` | 未落地（用户未选择） |

---

## 5. 过期或重复内容

1. **入口机制叙述全部过期**：F1 的「`on_load` 建四目录」、F2「宿主加载时初始化」、F3「V3 `on_load` 初始化存储和业务库」——现行是「`on_load` 只注册路由与生命周期，开库由 `POST /storage/open` 触发」（C-01）。
2. **Agent 审批体系全部过期**：F2 的 Q-03 分组提案、elicitation、30 分钟预检有效期、24 小时提案有效期、`requires_new_approval`、`skipped_assets`、`retry-bindings`；F3 的 27/26 个工具与「删除需可信聊天审批」（C-04、C-06）。
3. **Alembic 与版本链全部过期**：F2 的 0001–0004、F3 的 0005–0011 与 `0002_photography_library` 基线、F5 的 `0001_v1_baseline`（C-05）。
4. **工具数量口径至少四套并存**：F2「6+7」、F3「12+27→26」、F4「六类」、F7「39」/「66+3」——任何引用具体数字的段落都会漂移（C-06）。
5. **文件路径目标过期（纯链接）**：`docs/local-storage.md`、`docs/mcp.md`、`docs/development.md`、`docs/architecture.md`、`docs/equipment.md`、`docs/requirements.md` 均不存在；22 个 F1–F4 文件含此类引用（C-03）。
6. **节点显示名过期**：F7 PRD `PRD.md:38` 记录「选择文件 / 文件夹 / 子帧组 / 整理到文件夹」，现行是「导入文件 / 导入文件夹 / 汇集文件 / 提取文件」（C-07）。
7. **重复度高的内容**：F2/F3/F4 各自复述一遍「本机可信直连 + 删除语义」；F5 与 F6 都记录 V1 兼容边界（F5 `PRD.md:38-46`、F6 `PRD.md:21-25`），后者更彻底。迁移时应以 F6 的 D1–D5 为唯一权威表述。
8. **内部冗余**：F3 `00_FEATURE_INDEX.md:1-46` 与 `01_PRD.md`、`DEV_LOG` 高度重叠（索引几乎是一份摘要台账）；F2 `06_TEST_REPORT.md:130-152` 与 `03_TECH.md:62-133` 是同一份 SPEC-001/Q-04 说明的两份拷贝。
9. **空文件**：F3 `assets/DEEPSEEK-full-astrophoto-1.md` 为 0 字节。
10. **一次性取证**：SHA-256 基线清单（F1 `07_CLOSE.md:12` 69 份、F5 `TEST_REPORT.md:8,33`、F6 各 RUN 的 diff 哈希）、pytest XML、PNG 截图——保留价值仅为可追溯性。

---

## 6. 冲突清单

> 格式：双方描述 → 影响 → 证据与不确定性 → 可选处理（含代价）→ 建议（不裁决产品行为）。

### C-01 存储初始化触发点（高）

- **归档主张**【用户已确认需求】：安装后启动 ComfyUI 即由 V3 `on_load()` 自动创建四目录与两份 JSON，MCP 与手工均不需要。`2026-11-22-01-mcp-storage-init/01_PRD.md:7,47-50,63-67`；`07_CLOSE.md:5,17`。
- **现行主张**【文档主张】：`on_load` 只注册路由；用户打开 AstroPhoto 面板后前端调 `POST /astrophoto/v1/storage/open`，后台按生命周期建目录，失败后台每 30 秒重试，通知只发一次。`docs/domains/storage.md:17`；`AGENTS.md`（"用户打开 AstroPhoto 面板后由前端调用开库 API"）。
- **代码实际行为**：`__init__.py:8-11` → `astrophoto/host/extension.py:40-89`（`on_load` 内无建目录调用，只有 `bootstrap(...)`/`lifecycle.view()`/`register_routes`）；`astrophoto/storage/initializer.py:117-122` 的 `ensure_top_level_directories/ensure_data_root` 仍存在但由生命周期调用。
- **影响**：F1 的 AC-01 若作为现行验收会失败；任何「扩展启动即建目录」的文档/测试叙述都是错的。
- **不确定性**：未读 `astrophoto/storage/lifecycle.py`，不能断言首启是否会顺手建目录；也未核对 `tests/integration/test_storage_init.py` 现在断言哪条路径。
- **可选**：(a) 只在迁移文档里标注「F1 的触发点已被开库生命周期取代」，代价≈1 段；(b) 改写 `docs/domains/storage.md` 开头明确「首建时机=首次开库」，代价≈1 段+可能影响 `docs/api/http/contracts.md` 的 `storage/init` 描述；(c) 同时补一条回归断言「未开库时数据根不存在」，代价=新增测试。
- **建议**：先做 (a)；`storage/open` 与 `storage/init` 的关系（`docs/api/http/routes.md:167-173` 两者并存）也需一句话说明。

### C-02 MCP `init` 工具与「MCP 初始化」闭环（中）

- **归档主张**【历史决策】：F1 早期 D-01 由 MCP 无参 `init` 工具 + `POST /storage/init` + 回执五组检查构成闭环，后被 D-08 取代但仍留档。`2026-11-22-01-mcp-storage-init/04_DEV_LOG.md:17-19,37-52`（`mcp/src/astrophoto_mcp/tools/init.py`、`mcp/tests/test_init.py`）。
- **代码实际行为**：`mcp/src/astrophoto_mcp/tools/` 现为 `canvas/equipment/equipment_groups/library/node_tuning/projects/schemas/status/workflow`，**无 `init.py`**；HTTP 侧 `POST /astrophoto/v1/storage/init` 仍在（`docs/api/http/routes.md:173`）。
- **影响**：F1 的 `06_TEST_REPORT`/DEV 中「MCP init」相关叙述不可作为现行契约；但 HTTP `storage/init` 仍是维护入口。
- **不确定性**：`docs/domains/storage.md:122` 仍以「`init` 核对…」叙述该维护入口，说明它没有被删，只是不再由 MCP 暴露。
- **可选**：(a) 迁移时只保留「HTTP `storage/init` = 在线核对维护入口」一句；(b) 若确需 MCP 侧核对，重新评估是否加回工具（成本高，涉及分类披露与文档生成）。
- **建议**：(a)。

### C-03 归档内的文档目标路径全部失效（低，纯路径）

- **归档引用**：`docs/local-storage.md`、`docs/mcp.md`、`docs/development.md`、`docs/architecture.md`、`docs/equipment.md`、`docs/requirements.md`（如 `2026-11-22-01-mcp-storage-init/04_DEV_LOG.md:46,67`、`2026-11-22-02-.../01_PRD.md:11-14`、`2026-11-25-04-.../07_CLOSE.md:7-8`）。
- **实际**：`ls docs/{mcp,local-storage,development,architecture,equipment,requirements}.md` 全部 "No such file"；现存为 `docs/domains/*`、`docs/integrations/*`、`docs/development/*`（`docs/` 树，F5 重组结果）。
- **影响**：22 个归档文件含死链；`docs/development/setup-and-testing.md` 的文档导航测试不会扫描归档（`tests/packaging/test_document_navigation.py` 依据 F5 `REVIEW.md:21` 已扩到活动 Feature），所以 CI 不会报错——即**静默腐化**。
- **可选**：(a) 在归档根加一份「路径对照表（旧→新）」；(b) 逐文件改链接（62 文件，成本高且违反「不改历史证据」惯例）。**建议**：(a)。

### C-04 Agent 导入提案 / 审批 / `requires_new_approval` / `skipped_assets` 已不存在（高）

- **归档主张**【历史决策，含「已确认口径」】：F2 `03_TECH.md:35,43-47,62-133`（提案有效期、elicitation、`import_failed`/`binding_failed` + `requires_new_approval`、`skipped_assets`）与 `01_PRD.md:195-211`（Q-01…Q-04 与 SPEC-001 C / Q-04 A）；F3 `01_PRD.md:139`（Agent 分组导入方向）。
- **代码实际行为**：`rg -l "agent-imports|agent_imports|elicit|requires_new_approval|skipped_assets|retry-bindings" astrophoto mcp/src frontend/src nodes extension docs` → **零命中**。
- **影响**：F2 TECH 中两处标「已确认」的口径（SPEC-001 C、Q-04 A）**不能作为现行设计引用**；测试报告里 TC-117/122 的通过结论已无对应实现。
- **不确定性**：删除动作分散在 F4（去审批）与 F6（去遗留），两处都未显式写「废除 SPEC-001/Q-04」；因此**决策链缺少一条明确的废止记录**。这是内容判断，不是产品裁决。
- **可选**：(a) 只把 F2 的这两节标「被 F4/F6 取代，实现已移除」；(b) 若产品仍想要「同源跳过 / 版本变化提示」语义，需要在新模型上重新设计（成本高）。
- **建议**：(a)，并在 `docs/domains/assets.md` 保留 EARLY-20 的推理作为未来设计约束。

### C-05 数据库 Schema 来源（高，已单向收敛）

- **归档主张**：F2 `03_TECH.md:11`（0001–0004 链）、F3 `03_TECH.md:11,99,138`（0005–0011）、F5 `DEV.md:100`（合并为 `0001_v1_baseline`）。
- **代码实际行为**：`astrophoto/database/` 下**无 `migrations/` 目录**；`manager.py:27` `SCHEMA_REVISION = 1`、`:136` `PRAGMA user_version`、`:171` `Base.metadata.create_all`、`:174` 写入 `user_version`、`:190` 结构不符 → `DEV_SCHEMA_RESET_REQUIRED`。测试反向断言退役：`tests/backend/test_storage_init.py:1147`（`"alembic_version" not in names`）、`tests/packaging/test_document_navigation.py:69`（`retired = ('alembic', ...)`）。
- **影响**：F5 的「唯一迁移」说法也过期；任何「升级旧库」的验收路径（F2 AC-12/AC-13、F3 0001/0002/0003 升级）在现行代码下都不可执行。
- **可选**：(a) 迁移文档只保留 F6 D1 的表述；(b) 若未来需要升级路径，需重新设计（成本高，且与 v1 边界冲突）。
- **建议**：(a)。

### C-06 MCP 工具数量/分类的四个版本（中）

- **归档主张**：F2 `01_PRD.md:14`（6+7 工具、两组令牌）、F3 `03_TECH.md:114`（12 个设备/组合 + 27 个素材类，DEV-086 降为 26）、F4 `01_PRD.md:115`（六类含 storage）、F7 `PRD.md:123`（前五类 39 个）；F7 `DEV_LOG.md:313`（8 类 / 66 业务工具 / 3 入口）。
- **代码实际行为**：`docs/api/mcp/README.md:16-23` 列 8 类（connection、equipment、equipment_groups、library、projects、canvas、workflow、node）；`mcp/src/astrophoto_mcp/discovery.py:22` `ENTRY_POINTS = {'list_tool_categories','list_category_tools','call_tool','connect'}`（**4 个入口，含 `connect`**，与 F4/F7 的「3 个入口」不符）；`:28-31` 前缀→分类映射（无 `storage` 分类、无 `optical_train_` 之外的例外）。
- **影响**：所有「N 个工具」的叙述都需要现算；「六类」已过时；「3 个入口」需再核实（`connect` 是否为条件注册）。
- **不确定性**：未逐个数 `@tool` 装饰器，因此「66」未复核；`connect` 是否仅在非显式地址模式注册未读。
- **可选**：(a) 迁移时删掉一切具体数字，改为「以运行时 `list_category_tools` 为准」（与 F5 的原则一致）；(b) 保留一个「数量快照 + 日期」的脚注。**建议**：(a)，并把「入口数=3 还是 4」列为待核实。

### C-07 公用节点显示名（低）

- **归档主张**【用户已确认需求】：`2026-11-25-07-.../PRD.md:38`「节点显示为『选择文件』『文件夹 / 子帧组』『整理到文件夹』，来源输出为『用于整理』，整理节点动态输入显示『来源 1』」。
- **代码实际行为**：`nodes/scientific.py:50-83`（`AstroPhotoFileSource`/`AstroPhotoFolderSource`/`AstroPhotoAggregate`，英文 display_name `Collect Files`）；`locales/zh/nodeDefs.json:2,17,32`＝「导入文件」「导入文件夹」「汇集文件」；`docs/domains/node-list.md:10-17` 同。
- **影响**：F7 PRD 的命名段已过期；若按 PRD 写文档会与界面不符。
- **不确定性**：改名发生在哪一步未记录（推断为后续本地化/节点接口改造，见 `docs/development/node-interface.md`）。
- **可选**：(a) 迁移时只保留「节点名走 `locales/*/nodeDefs.json`，以 `docs/domains/node-list.md` 为准」；(b) 追回改名决策（成本高、收益低）。**建议**：(a)。

### C-08 素材删除：从「分散语义」到「统一删除 + 影响确认」（中，方向一致但强度不同）

- **前置主张**：F3 `01_PRD.md:67`、F4 `01_PRD.md:51-56`（各入口各自规则；Storage 删除是独立工具）。
- **后续主张**【用户已确认需求】：F7 `PRD.md:111-115`——统一由素材库删除，**移除独立 MCP 物理文件删除工具**，且「删除前须说明影响并取得同意」。
- **代码实际行为**：`mcp/src/astrophoto_mcp/operations/library/deletion.py:38-130`（`deletion_impact` 返回 `confirmation` code；`remove`/`remove_subframe`/`batch_remove*` 需要 `confirmation`+`confirmed`）；F7 `DEV_LOG.md:310-316` 记录同时删除 `docs/api/mcp/storage.md`。
- **影响**：F3/F4 的删除语义仍可作为「归属决定文件去向」的依据，但「谁执行删除、是否需要确认」已被替换。
- **不确定性**：`BatchActions.vue` 等前端入口是否已全部切到统一删除未核对。
- **可选**：(a) 迁移时只保留 F7 版本 + F4 的归属判据；(b) 若发现前端仍有独立文件删除入口，需单独登记。**建议**：(a)+(b) 列为待核实。

### C-09 「原始元数据读取」的立场反复（低，但容易误引）

- **归档主张**：F3 `01_PRD.md:27,209`、`DEV.md`（DEV-029）明确「不读取 FITS 或其他文件元数据作为识别依据，Agent 依据名称与用户说明」，并称「此规则不恢复此前舍弃的后端混合导入自动分组或元数据读取方案」。
- **对照**：F2 `03_TECH.md:45`（Q-03）却写「宿主复用路径授权与文件预检，**读取 FITS 头作为候选证据**」。
- **影响**：两者时间上 F2 早、F3 晚，但 F2 是「已确认设计」，F3 是「已舍弃」。若时间线不清就会互相引用矛盾。
- **不确定性**：现行 `astrophoto/assets/fits.py` 是否仅用于科学数据校验/预览（不参与识别）未读。
- **可选**：(a) 在迁移文本中明确「F3 的『不读元数据识别』为后续决定，F2 的 FITS 头候选证据已废」；(b) 核对 `fits.py` 调用链后再下结论。**建议**：(b) 先核，再写 (a)。

### C-10 双物理盘/真实 Desktop 等「环境结论」的时效（低）

- 归档多处把「本机只有一块物理盘」「Desktop 未安装本地实例」写成结论（F3 `07_CLOSE.md:22`、F4 `06_TEST_REPORT.md:13`、F6 `TEST_REPORT.md` RUN-chat2-001）。这类是**环境事实而非设计**，迁移时应带日期并明确「可随环境改变」。证据同上。

---

## 7. 未覆盖范围与原因

1. **F2/F3 的 DEV_LOG 与 TEST_PLAN 全文**（约 1,700 + 1,000 行）：只读标题与关键段，因其信息与 PRD/TECH/TEST_REPORT 重复；若需精确复核某个 DEV-1xx 的代码改动清单，需回读。
2. **F6 `AUDIT.md` §6–§7**（约 1,700 行逐文件/逐用例表）：未读，长期价值低于其 §1.3 保留清单与 §5 冲突判定（已读）。
3. **二进制与取证附件**：F1 26 个、F2 15 个（含 2 张 PNG、9 个 pytest XML）、F3 43 个（多为截图）、F4 6 个——按任务要求只清点。
4. **F7 `TEST_PLAN.md` 全文**：未读，其用例映射已由 DEV_LOG 的 TC 引用间接覆盖。
5. **代码侧未核对项**：`astrophoto/core/config.py`（settings 字段）、`astrophoto/storage/lifecycle.py`（首启是否建目录）、`astrophoto/assets/catalog/rules.py`（温度是否真的不比较）、`astrophoto/assets/fits.py`（是否读头参与识别）、`frontend/src/features/assets/BatchActions.vue`（删除入口是否已统一）、`docs/product/memory/overview.md`（记忆是否已实现）。这些都在 §6 里被标为「待核实」，不能当作已确认。
6. **`docs/` 现状页面的逐页比对**：本报告只对 `docs/domains/storage.md`、`docs/domains/node-list.md`、`docs/api/mcp/README.md`、`docs/api/http/routes.md` 做了定点核对；`docs/domains/assets.md`、`docs/domains/equipment.md`、`docs/architecture/ownership.md`、`docs/development/*` 未比对，§4 中「待核对」即指此。
7. **测试未运行**：本任务禁止；所有【测试覆盖】均引用归档内的历史结果，不代表现行通过。

---

## 8. 下一轮建议

1. **先补代码侧五个「待核实」**（优先级从高到低）：`storage/lifecycle.py`（C-01 收尾）→ `assets/catalog/rules.py` 温度规则（EARLY-27）→ `fits.py` 元数据用途（C-09）→ `core/config.py` settings 字段（EARLY-05）→ `discovery.py` 的 `connect` 是否条件注册（C-06）。每项只需 1 个文件 + 1 条 `rg`。
2. **写一份「归档→现行」路径与术语对照**（旧 docs 路径、六类/八类、六类节点名、工具数），放在归档根或 `.agents/features/archive/README.md`；这是消除 C-03/C-06/C-07 的最省成本方式。
3. **迁移分两批**：第一批只迁 §4 中「现有页面未覆盖」的 9 条（EARLY-05/06/20/42-FastMCP/51+57/58/62/63/53），全部是短段落；第二批再处理需跨页引用的（EARLY-39/48/49/69）。
4. **明确废止记录**：在 `docs/domains/assets.md` 或迁移说明里写一句「F2 的 SPEC-001 C 与 Q-04 A 已随审批体系移除而废止」，避免未来有人把「已确认口径」当现行（C-04）。
5. **数字类内容改为「运行时为准 + 日期快照」**（C-06），与 F5 已确立的「清单以运行时 `list_category_tools` 为准」原则保持一致。
6. **不要**把 F2 的 `INCOMPLETE`、F5 的「未完成最终验收」、F7 的「无正式 TEST_REPORT」当成失败记录删除——它们是「哪些场景从未真实验证」的唯一证据来源，迁移时应在对应领域页的「验证边界」段保留一句摘要。

---

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "只读完成 7 个归档 Feature 的 62 个 Markdown（主体文件 PRD/TECH/CLOSE/索引 7/7 通读，过程日志按章节抽查），产出 8 节报告：执行摘要、覆盖统计（区分清点/通读/代码核对三层）、EARLY-01..74 逐 Feature 提取、迁移知识点表（含目标文档页）、过期/重复清单、C-01..C-10 冲突清单（双方路径行号+影响+不确定性+可选方案+建议）、未覆盖范围、下一轮建议；模型按实际环境披露为 deepseek-v4.1-flash（high），未冒充 V4.1 High。"
    }
  ],
  "changedFiles": [],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "find/cat -n/rg -n 只读检索（归档 markdown、astrophoto/、mcp/src/、frontend/src/、nodes/、docs/）",
      "result": "passed",
      "summary": "定点核查冲突与契约，未运行测试、未执行 git 写操作、未修改仓库文件"
    }
  ],
  "validationOutput": [
    "rg -l \"agent-imports|agent_imports|elicit|requires_new_approval|skipped_assets|retry-bindings\" astrophoto mcp/src frontend/src nodes extension docs → 零命中（C-04 依据）",
    "astrophoto/database/manager.py:27 SCHEMA_REVISION=1、:171 Base.metadata.create_all；astrophoto/database/ 无 migrations/；tests/backend/test_storage_init.py:1147 断言无 alembic_version（C-05 依据）",
    "astrophoto/host/extension.py:40-89 on_load 不含建目录；docs/domains/storage.md:17 为 POST /storage/open + lifecycle（C-01 依据）",
    "docs/api/mcp/README.md:16-23 列 8 个 MCP 分类；discovery.py:22 ENTRY_POINTS 含 connect 共 4 项（C-06 依据）",
    "ls docs/{mcp,local-storage,development,architecture,equipment,requirements}.md 全部缺失，22 个 F1–F4 归档文件引用这些路径（C-03 依据）"
  ],
  "residualRisks": [
    "六个代码侧待核实项未读：storage/lifecycle.py、assets/catalog/rules.py（温度规则）、assets/fits.py（元数据用途）、core/config.py（settings 字段）、discovery.py 的 connect 条件注册、BatchActions.vue 删除入口；相关结论已标为『待核实』，不可当作已确认",
    "F2/F3 的 DEV_LOG、TEST_PLAN 与 F6 AUDIT.md §6–§7 未通读，若需逐 DEV-1xx 改动清单须回读",
    "docs/domains/assets.md、docs/domains/equipment.md、docs/architecture/ownership.md、docs/development/* 未与归档逐页比对，§4 的『待核对』即指此",
    "所有【测试覆盖】均来自归档历史结果，本轮未运行任何测试，不代表现行通过",
    "报告按实际环境披露模型为 deepseek-v4.1-flash（high），与任务假设的 DeepSeek V4.1 High 不一致"
  ],
  "noStagedFiles": true,
  "diffSummary": "无仓库改动；唯一写入为运行环境指定的输出文件 context.md",
  "reviewFindings": [
    "no blockers",
    "高优先级待核实：C-01 存储初始化触发点已迁移，F1 的 AC-01 不能作为现行验收引用",
    "高优先级待核实：C-04 F2 标为『已确认』的 SPEC-001 C 与 Q-04 A 在代码中已完全移除，缺少显式废止记录"
  ],
  "manualNotes": "输出写入运行环境指定路径（subagent-artifacts/outputs/.../context.md），未写入仓库目录。报告用【用户已确认需求】【文档主张】【历史决策】【代码实际行为】【测试覆盖】【推断】标注每条结论，矛盾处标『待核实』并按『建议但不决定』给出可选方案与代价。"
}
```
