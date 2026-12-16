# 历史归档与项目文档重建调研

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：第一至第七阶段已执行，第七阶段为部分完成。第七阶段开工 266 活动、133 completed、26 abandoned、1 paused；结束时 307 / 126 / 27 / 1（461 份日志）。剩余：活动多场景日志仍有 82 份（另 35 completed、13 abandoned）未按严格一场景一 Feature 拆分；旧文件清单因 4 组承接未确认而保留；真实界面、MCP 客户端和 Manager 未验收。
- 目标：梳理历史 Feature 归档及项目文档，提取值得保留的内容，识别过期内容、文档之间及与代码之间的差异，为后续文档重建提供证据和方案。
- 范围：`.agents/features/archive/` 和 `docs/` 的全部内容；按需查阅现行需求、代码、测试及其他相关记录。
- 当前进度：第一轮 23 个归档 Feature / 248 文件 / 154 篇 / 21,214 行全量清点；第二轮 16 条功能线 → 16 份子报告 + 9 个 completed 归档，删除 10 个旧文件；第三阶段 11 条 lane（15 次派发）迁移 32 篇 `docs`、修正门禁测试、删除 1 篇旧记录；第四阶段 15 条 lane（19 次派发，含 4 次 429 重试 + 1 条独立复核）新建 12 个活动 Feature、处理 79 条行锚（L14 实收 77 条：72 改写 / 5 删除）、删除 3 文件 + 1 空目录，报告见 [report-04.md](report-04.md)（14 份 lane 子报告 + 1 份独立复核）；第五阶段 25 条 lane（6 条 Wave 1 调查 + 19 条 Wave 2 建档）、34 次派发（9 次 429 失败重试）按验收场景重拆全部旧记录与混合 completed，报告见 [report-05.md](report-05.md)（25 份 lane 报告）。
- 剩余工作：继续拆分剩余 82 份活动多场景日志（含 31 份主题候选台账），并复核 35 completed / 13 abandoned 的多场景日志；对保留的旧清单 4 组未承接内容选择「恢复载体」或「接受仅 Git 历史」；补 `fits.emptyFolder`、`test_registration.py:220` 恒真断言、16 条 `describe()` 的 `KeyError`、Siril 特殊校准消息不一致等代码/测试缺口；真实界面、MCP 客户端和 Manager 验收仍待用户。已确认但尚未实现的业务能力与已发现缺陷留在相关活动 Feature 或报告，不在本阶段修复。
- 待决定事项：第七阶段范围、节点先保留、场景粒度、离线 MCP 目标、素材类型固定及旧清单处理已明确；具体未确认的节点参数或后续新发现的产品冲突仍按各 Feature 记录，需用户选择时不得由 Agent 代定。
- 第六阶段数字已核实：恢复文件为 11 份（13 不成立，其自身分解为 4+4+1+2=11，另 2 份是搬迁件）；`packaging` 实测 31 passed / 1 failed（`fits.emptyFolder`，HEAD 既有）；`_note` 从未写入 JSON。更正见 [report-07-inventory.md](report-07-inventory.md) §11 与本日志第七阶段条目。
- 已知事实修正：第一轮 2 条子报告结论不成立（节点分类、版本窗口，继续有效）；第二轮又修正第一轮 5 条（开库 9 状态而非 7、F3 附件 43 而非 60、标准化目录可经 HEAD 恢复、温度参与 1°C 比较、`asset_locations` 紧凑列），详见 [report-02.md](report-02.md#10-对第一轮结论的更正不得直接采信旧结论)。

- 第四阶段：文档精简与 Feature 迁移已执行，详见 [report-04.md](report-04.md)。

- 第五阶段：用户要求旧格式 Feature 归零，并要求对 completed 内混合功能重新拆分，依据实际验收逐功能归类。**已执行**（2026-12-07）。

- 第六阶段：补验与文档精简已执行，详见 [report-06.md](report-06.md) 和 [文档报告](report-06-docs.md)；其未完成项进入第七阶段。

- 第七阶段：[独立收尾指南](guide_prompt-phase-07.md)已执行（部分完成）。报告 [report-07.md](report-07.md) 及 12 份 lane 报告；结果与未完成项见 S12 与关键变化。

## 当前需求
- R1（已确认）：创建本 Feature，记录每轮探查提示词、报告位置、结论及后续工作。
- R2（已确认）：调查历史 Feature 归档与 `docs/`，识别可提取保留的内容、历史遗留及文档与代码的冲突，并保留可追溯证据。
- R3（已确认）：第一轮由用户将提示词交给 Pi Agent，使用 DeepSeek V4.1 High 探查；报告写入本 Feature。主 Agent 阅读后再提出并记录下一轮提示词。
- R5（已确认）：鼓励 Pi 大量使用子 Agent 按模块并行调查；子 Agent 可以在本 Feature 内写入各自报告，主 Agent 负责汇总。
- R6（已确认）：披露文档与实现等冲突及其证据和可选处理方式；主 Agent 阅读报告后，将需要判断的问题交由用户选择。
- R7（已确认）：按实际功能拆分混杂历史记录；明确完成或放弃的先按 skill 归档，提取完整并核对链接后移除已被替代的旧文件。
- R8（已确认）：第二轮鼓励 10 个以上子 Agent 并行，按工具能力和并发限制执行，报告实际覆盖。
- R9（已确认）：第三阶段按功能迁移已确认内容并更新 docs、AGENTS.md 和关联测试；完成承接与链接核对后移除旧格式记录，未决内容保留并交由用户选择。
- R10（已确认）：docs 保留已实现功能的长期规则及未实现功能的简短状态入口；详细工作记录、验收与候选需求按实际功能整理到 Feature，候选标明待决定。
- R11（已确认）：按功能完整迁移旧格式记录及本 Feature 自身的阶段记录；核对承接和引用后移除已被取代文件，本 Feature 在工作完成前保持活动状态。
- R12（已确认）：第五阶段消除旧格式 Feature；对所有旧记录及 completed 中混合记录按每个验收场景独立拆分，数量不限；未完成或缺少当前验收证据的场景进入活动目录，附件按场景归属。
- R13（已确认）：第六阶段补验后精简 `docs/`，主要服务开发 Agent。按模块整合完整业务规则、异常边界和开发入口，项目级保留一份架构总览和一份开发指南，完整 API 参考按需生成。
- R14（已确认）：第七阶段只做文档、Feature、证据与验收收尾；节点相关内容先保留，旧清单在承接核对完整后精简为摘要；不修改业务实现、用户可见前端或翻译。
- R4（已确认）：重建方案基于调查结果继续规划，历史记录不自动成为现行设计；现行用户决定、需求、实际代码及测试证据应分别标识。

## 方案与决策

- 2026-12-07：用户确认第七阶段范围为文档与验收收尾。对已确认但尚未实现的业务目标、代码缺陷和未通过测试，记录现状及承接，不在本阶段修改业务实现。
- 2026-12-07：用户确认高斯模糊与图像反相保留，并要求其他现存或待定节点相关内容先保留；具体参数、未实现部分与各层验收分别记录。
- 2026-12-07：用户确认旧文件清单须先核对有价值内容及承接，完整后记录数量和原清单 SHA-256，再移除逐条路径，不在其他交付物整体复制 237 条路径；若无法确认完整，保留并报告阻碍。
- 2026-12-07：延续既定的每独立验收场景一个 Feature、浏览器离线时无需 MCP 独立提交，以及素材入库后类型固定等决定；不将既定规则重新列为待决定。

- 2026-12-07：用户确认第六阶段同时交付补验和文档精简。`AGENTS.md` 负责项目开发规则，`docs/` 负责长期契约和按任务导航，Feature 负责详细需求、决策与验收记录。接口清单和必要的手写契约在仓库中可用。

- 2026-12-06：用户确认主帧与图像结果入库后类型固定，不允许互相转换；类型选择错误时重新导入。当前接口与决定的差异交第五阶段逐场景记录并核验。

- 2026-12-06：用户明确放弃「仅登记」导入（只登记原文件路径），继续采用复制导入。第五阶段把该模式的旧需求、场景和有保留价值的证据按场景迁至放弃归档。
- 第一轮为只读调查；主 Agent 和子 Agent 可在本 Feature 内分别写入调查报告，由 Pi 主 Agent 汇总并更新日志，不修改项目文档、历史归档或代码。
- 不预设某一证据自动覆盖其他证据；对目标需求与现状不同、信息过期或依据不足的情况，分别记录并提出待确认问题。
- 报告文件：`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01.md`。
- 第二轮获准按实际功能整理已确认归档，完整提取与链接核对后移除旧文件；文档长期契约重建及未决行为不在本轮直接实施。

## 验收场景
### S1：记录与交接（关联 R1、R3）
- 前置条件：本 Feature 已建立，用户将第一轮提示词提供给 Pi Agent。
- 操作与输入：Pi 完成探查并写入指定报告，在日志追加报告入口、覆盖范围和未完成事项。
- 预期结果：主 Agent 能从日志定位提示词、报告和下一步；报告缺项或未完成范围明确标记。
- 当前验证：**第一轮已通过（文档核对，非自动化测试）**。`report-01.md` 与本日志均已存在并被本日志引用；报告含 §10 未覆盖范围（10 项）与 §11 下一轮建议；6 份子报告全部落盘且路径已记录。后续状态：第二阶段任务已写入独立指南，具体冲突仍待复核。

### S2：归档与文档证据清单（关联 R2、R4）
- 前置条件：仓库中的归档和文档可读取。
- 操作与输入：逐文件盘点两个范围，针对重要内容按需核对需求、实现和测试。
- 预期结果：报告列出覆盖与缺失、可保留内容、具体冲突、证据路径及建议；对不确定和未核实的内容单独标注，不把历史或代码自动等同于现行设计。
- 当前验证：**L0–L2 已执行，L3 未执行**。L0 清点 210 篇 Markdown 全覆盖；L1 通读 191 篇（归档 148/154、docs 43/48）；L2 约 150 处代码核对并附行号。未覆盖：归档 34 篇过程记录逐字读、94 个附件内容、生成页正文语义、`inventory.json` 约束值、真实宿主与真实 Siril。所有「已实现」结论为静态阅读，未运行测试。

### S3：后续计划与边界（关联 R3、R4）
- 前置条件：第一轮报告可读取。
- 操作与输入：主 Agent 审阅报告，在独立阶段指南中记录下一轮任务或说明需要用户决定的问题。
- 预期结果：后续工作可追溯至报告，未确认重建方案前，原有归档、项目文档和代码保持未修改。
- 当前验证：**部分执行**。未修改归档、`docs`、代码、测试与配置（`git status` 相对基线的改动仅为他人既有改动 + 本 Feature 新增文件）；`report-01.md` §9 已整理 12 项待用户决定事项，§11 给出第二轮候选主题与优先级。第二轮已建立独立阶段指南；DEC 组将先复核，再判断哪些需要用户选择。

### S4：并行调查与冲突决策（关联 R5、R6）
- 前置条件：Pi 可使用子 Agent；不可用时记录原因及替代覆盖情况。
- 操作与输入：按模块分工，子 Agent 分别写入报告，Pi 汇总覆盖、证据、冲突及可选方案；主 Agent 审阅后向用户提出需要判断的问题。
- 预期结果：各报告可追溯，未覆盖范围明确；并发写入不互相覆盖；涉及产品判断的冲突由用户选择后才视为已决定。
- 当前验证：**已执行（含 1 次失败与重试）**。6 个 scout 子 Agent 并行：EARLY 首轮因 `429 rate_limit_error` 失败且无产出，重新派发后完成；其余 5 个一次成功。子 Agent 产物被运行器定向到 `subagent-artifacts/`，由主 Agent 以不覆盖方式复制入本目录（`ls` 确认无同名文件，未启用 `report-01b-*`）。冲突统一编号后并入 `report-01.md` §6，产品判断项列入 §9 待用户选择；主 Agent 复核推翻了 2 条子报告结论（§7 SUP-01/SUP-02）。

### S5：第二轮归档整理（关联 R7、R8）
- 前置条件：已读取第一轮报告及用户确认的第二轮任务。
- 操作与输入：复核统计和最新决定，按功能分工与分类；对已确认内容建立归档并核对来源、内容与链接后清理旧文件。
- 预期结果：每个新归档可追溯；未决或未处理内容及原文件保留；已删除文件和验证结果逐项记录；子 Agent 实际覆盖明确。
- 当前验证：**已执行**（2026-12-06）。实际派发 16 条功能线（a1…a16），共 30 次子 Agent 运行：首轮 16 并行中 10 条遇 `429 rate_limit_error` 失败，改 3 条一批重试补齐；2 次脚本在 30 分钟上限被截断，剩余 4 条单独追跑。16 份报告均落盘（13 份子 Agent 直写 + 3 份主 Agent 从运行器产物回收；另有 6 条仅回复未落盘，已如实计入）。归档判定：9 个功能建 `completed/{feature,refactor}` 归档（6 章节齐备、0 断链）；a6/a9/a10/a12/a14/a16 因仍有未完成项或未决事项**保留原样**、只写报告。删除：10 个文件（6 篇合并串逐字复核 + 1 个 0 字节 + 2 篇被现行 docs/inventory 取代 + 1 篇自述草案），删前 Markdown 入链均为 0；其余 228 个归档文件因 docs 行锚引用、唯一台账、未通读附件而保留。链接核对：静态复现文档门禁 99 篇 **0 错误**；**未运行 pytest/ruff/pnpm/真实宿主**。

### S6：第三阶段迁移与清理（关联 R9）
- 前置条件：第三阶段指南和现有报告可读，功能的最新决定与来源可核对。
- 操作与输入：分功能迁移已确认内容，更新权威文档、链接及相关测试，核对完整承接后清理旧格式文件；保留未决内容。
- 预期结果：源到目标映射完整、相关链接和文档导航测试通过；无法处理的内容与用户决策项有明确清单。
- 当前验证：**已执行**（2026-12-06）。11 条 lane 中 7 条一次成功，4 条首批因 `429 rate_limit_error` 重跑后成功；2 份报告（清理候选、独立复核）由主 Agent 从运行器产物回收。成果：32 篇 `docs` 迁移（+179/−128），含存储 9 状态表、素材校准与去重、MCP 单包与 77/73/4 口径、架构所有权与镜像前缀、API 数量口径与 `relocate` 标题、开发与发行叙事、产品 6 页与 12 组用户决定落文；`docs/README.md:16` 标签修正；删除 `archive/2026-11-25-05-docs-reorganization/CLOSE.md`（已先提取到新归档 log 的 S6）。测试：`pytest tests/packaging/test_document_navigation.py` **4 passed**；`pytest tests/packaging` **31 passed / 1 failed**（`test_frontend_translation_keys.py` 缺 `fits.emptyFolder`，HEAD 既有，本轮未碰 `locales/`、`frontend/`）。**未运行** `ruff`、`pnpm`、真实宿主、真实 Siril、MCP 客户端与 Manager 装/卸验收。

### S7：第四阶段文档精简与 Feature 迁移（关联 R10、R11）
- 前置条件：第四阶段指南、历史归档、现行 docs 及本 Feature 记录可读取。
- 操作与输入：按功能分离长期规则与 Feature 需求、过程和验收；初始化活动及归档记录，更新入口与引用，逐文件核对后清理旧格式。
- 预期结果：每项未实现需求有准确状态和 Feature 入口；长期规则留 docs；旧文件删除有完整来源映射及链接验证，未读/未决内容保留并列明；本 Feature 仍保持活动。
- 当前验证：**已执行（2026-12-06，文档与文件核对 + 门禁测试，非真实宿主）**。12 个活动 Feature 六章节齐备；`docs`+`AGENTS.md` 对旧归档（非 `completed/`）的 Markdown 链接实测 **0 条**（脚本逐文件解析）；`pytest tests/packaging/test_document_navigation.py` **4 passed**（多次）；`tests/packaging` **31 passed / 1 failed**（`fits.emptyFolder`，HEAD 既有）。删除仅 3 文件 + 1 空目录，每个都有等价载体与 0 入链证据；21 个旧目录全部保留并逐目录列明阻碍（[report-04.md §7](report-04.md#7-逐目录迁移台账21-个)）。**未覆盖**：真实宿主、`pnpm`、`ruff`、Siril/MCP 验收，以及 12 处旧记录只做了部分通读（`migration-00` 23%、`GOAL.md` ASCII 草图）。

### S8：第五阶段重拆与旧格式归零（关联 R12）
- 前置条件：第五阶段指南、旧归档、已建 completed 记录和已有用户决定可读取。
- 操作与输入：按每个验收场景独立拆分旧记录及混合 completed，运行可自动执行的相关测试，逐场景核对当前需求、实现、验收、附件与引用并按规则归类。
- 预期结果：每个 Feature 范围清晰、验收状态真实、必要附件归属明确；archive 根部只包含状态目录，不存在旧式混合 Feature；全部引用有效，未完成项进入活动目录。
- 当前验证：**已执行（2026-12-07，文档与文件核对 + 门禁测试，非真实宿主）**。25 条 lane、34 次派发（P1 的 8 条全部 `429 rate_limit_error`、P2 的 L13 失败，缩批重发后完成）。结果：`archive/` 根部旧格式目录 21 → **0**，9 篇混合 completed 全部拆分后删除，209 篇归档日志六章节齐全；217 活动 / 182 completed / 26 abandoned / 1 paused；32 个 `evidence/` 目录、119 个证据文件按场景归属；`pytest tests/packaging/test_document_navigation.py` **4 passed**（含最终态）；`tests/packaging` **31 passed / 1 failed**（`fits.emptyFolder`，HEAD 既有）。`docs`/`AGENTS`/skills/活动 Feature 指向旧目录的链接 0 条，指向已删除归档文件的链接 0 条。**未覆盖**：`pnpm` 系列、真实宿主 8188、真实 Siril 界面轮、MCP 客户端、Manager 装/卸、跨卷搬迁。详见 [report-05.md](report-05.md)。

### S9：Agent 从任务入口找到文档并按需查询接口（关联 R13）
- 前置条件：第六阶段完成原有补验并明确证据去向，使用没有预生成参考页的工作树。
- 操作与输入：从 `docs/README.md` 选择素材导入等开发任务，查业务规则、代码与测试入口。按接口指南将参考页生成到临时目录，运行文档导航和接口检查。
- 预期结果：任务可直达负责模块和对应 Feature，架构与开发各有一份入口，旧文档内容及有效引用均有承接。生成后的路由、Schema 和示例通过一致性验证。
- 当前验证：**已执行（2026-12-07，文档与脚本核对）**。`docs/` 精简为 17 篇 2,753 行；`uv run pytest tests/packaging/test_document_navigation.py` **4 passed**；`test_api_inventory.py` **7 passed**（临时目录生成）；`tests/packaging` **30 passed / 1 failed**（`fits.emptyFolder`，HEAD 既有）。从 `docs/README.md` 试走素材、存储、工作流、MCP/HTTP、发行五条路径，均到规则、代码与测试入口。生成命令：`uv run python scripts/render_api_reference.py --output .artifact/api-check`。真实宿主、`pnpm`、真实 Siril 与 MCP 客户端未执行。

### S10：第五阶段迁移的补验与状态修正（关联 R2、R12）
- 前置条件：第五阶段完成旧格式归零与按场景拆分，报告与证据可读。
- 操作与输入：建立固定旧来源基线，逐份检查 426 份日志的结构、场景数、证据与引用；复核点名的 completed、Siril 49 条与文档/决定差异。
- 预期结果：completed 只在目标已确认且有当前实跑证据时保留；不满足的场景移回活动并记录原因；证据与引用可定位；历史报告不被覆盖，更正单独登记。
- 当前验证：**已执行（2026-12-07）**。台账：六章节 0 缺失、0 零场景、0 日志内失效链接、119 证据文件。状态：49 个 Siril 场景由 completed 移回活动（需求无用户追认，19 份日志的真实 Siril 表述与替身证据不符），完成数 182 → 133。引用：固定 23 个旧来源 / 248 文件，指向旧来源的链接 0、失效链接 0、无效锚点 0。证据：从 HEAD 恢复 13 份唯一载体到所属 Feature。更正：23 条清单出处由 siril-a 改为 siril-c；127 场景分布 60/44/6/17；`step` 在 waiting 状态保留最后步骤；`/storage` 可返回 `degraded`。未执行：真实宿主与真实 Siril 界面。

### S11：文档精简与按需生成（关联 R13）
- 前置条件：S10 完成，`docs/` 的源页与承接判断可读。
- 操作与输入：按模块合并领域、产品、架构、开发与集成页面；生成页退出检入；更新 `AGENTS.md`、根 README、Skill 与 Feature 入口链接；调整文档与接口门禁。
- 预期结果：每个模块有规则、状态与代码/测试入口；未实现项链接活动 Feature；架构与开发各一份入口；生成页可在任意本地目录重建；所有链接与锚点有效。
- 当前验证：**已执行（2026-12-07）**。48 → 17 篇、10,629 → 2,753 行；9 篇生成页删除并由 `--output` 生成；`test_document_navigation` 4 passed、`test_api_inventory` 7 passed；18 个文件的入口链接改写。未执行：真实宿主与用户预览。

### S12：第七阶段文档、证据与验收收尾（关联 R14）
- 前置条件：第七阶段指南与第六阶段八份报告可读取，工作树基线与用户决定可核对。
- 操作与输入：按指南逐份复核 completed 与各状态场景，整理证据和历史清单，独立复核 docs，运行安全且直接相关的检查。
- 预期结果：场景状态、真实验证、承接位置和长期规则一致；旧清单按已确认条件处置；缺失证据、用户界面验收和业务实现缺口均据实记录。
- 当前验证：**部分执行（2026-12-07）**。7 条 completed lane 覆盖 133 份：126 保留、7 移回活动、1 个场景改归档 abandoned；C1/C2 的 429 失败由主 Agent 接管，C3/C5 重试成功。Siril 23+26 条逐条证据分层完成。旧清单保留并记录 4 组阻碍。docs 修正 6 处，引用检查 0 失效链接、维护面待复查 0。结果：[report-07.md](report-07.md)。未完成：活动多场景日志仍有 82 份未全拆（另 35 completed、13 abandoned 多场景）；真实界面与外部客户端未验收。
- 未覆盖：活动日志逐条拆分判断、真实宿主、用户界面、MCP 客户端、Manager 装/卸、跨卷搬迁；旧清单未删除。

## 影响文件

- 2026-12-07｜新增｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/phase-07-lane-brief.md｜第七阶段子 Agent 统一约束、写权、场景粒度与 completed 判定规则。
- 2026-12-07｜新增｜同目录 report-07.md、report-07-storage.md、report-07-assets-import.md、report-07-assets-catalog.md、report-07-equipment.md、report-07-http-mcp.md、report-07-docs-ui.md、report-07-nodes.md、report-07-siril-c.md、report-07-siril-d.md、report-07-inventory.md、report-07-splits-a.md、report-07-splits-b.md｜第七阶段汇总与 12 份 lane 报告。
- 2026-12-07｜修改｜AGENTS.md、.agents/skills/http-develop/SKILL.md、docs/README.md、docs/modules/storage.md、docs/modules/workflow.md、docs/modules/diagnostics.md、docs/modules/siril.md、docs/modules/nodes.md｜节点入口改为现行 skill、离线 MCP 改为已放弃、`step`/`lifecycle_status` 口径、真实 Siril 部分执行、gauss/neg 保留决定。
- 2026-12-07｜修改｜.agents/features/2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-path-conflict-说明.md、2026-12-06_Siril候选能力/log.md、2026-12-06_V1遗留收尾/log.md、2026-12-06_节点接口单轨迁移/log.md、2026-12-06_错误码与契约一致性/log.md、2026-12-06_预览倍率与快速预览/log.md、2026-12-06_契约治理索引/evidence/architecture-investigations/{document-architecture-agent-context-investigation-2026-11-27,ownership-contracts-governance-2026-11-27}.md｜8 处维护面旧路径与 2 处恢复证据目录树改为历史标识+现存承接。
- 2026-12-07｜修改｜开工 133 份 completed 中的 98 份日志（复核行/证据分层/更正）、7 份移回活动的日志、splits-a 14 份、splits-b 12 份、节点与 Siril 拆分相关日志｜逐份路径与判定见 [report-07.md](report-07.md) §3 及各 lane 报告。
- 2026-12-07｜新增｜`.agents/features/` 下 32 个活动单场景目录、1 个 abandoned 目录（移除高斯模糊与反相节点）、1 个宿主排序与搜索活动目录｜路径清单见 report-07.md §2/§3、[report-07-nodes.md](report-07-nodes.md) §3.2、[report-07-splits-a.md](report-07-splits-a.md)、[report-07-splits-b.md](report-07-splits-b.md)。
- 2026-12-07｜移动｜7 个 completed 场景移回 `.agents/features/`｜2 个校准断言缺口、2 个节点边界、3 个界面/宿主验证缺口；均保留原历史并登记移动行。

- 2026-12-07｜新增｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-07.md｜记录已确认的第七阶段目标、边界、逐项规则、验收与交接。
- 2026-12-07｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md｜记录第七阶段决定、指南入口、S12 及未执行状态。

- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/phase-06-lane-brief.md`、`phase-06-docs-plan.md`、`check-06-inventory.py`、`check-06-references.py`、`report-06.md`、`report-06-inventory.md`、`report-06-completed-core.md`、`report-06-siril.md`、`report-06-references.md`、`report-06-evidence.md`、`report-06-decisions.md`、`report-06-docs.md`｜第六阶段约束、台账、引用检查与七份报告。
- 2026-12-07｜新增｜`docs/architecture.md`、`docs/development.md`、`docs/modules/{assets,equipment,storage,workflow,nodes,siril,frontend,diagnostics,mcp}.md`｜由 48 篇旧页合并的模块文档与两份项目级入口。
- 2026-12-07｜修改｜`docs/README.md`、`docs/api/README.md`、`docs/api/http/{contracts,examples}.md`、`docs/api/mcp/{contracts,examples}.md`｜任务索引、按需生成、数量口径与手写契约；修正指向已删页面的链接。
- 2026-12-07｜删除｜`docs/architecture/{overview,ownership,diagram}.md`、`docs/architecture/{frontend,diagnostics}.md`、`docs/development/{setup-and-testing,testing,publishing,standardization,node-interface}.md`、`docs/integrations/{comfyui,mcp,siril}.md`、`docs/domains/{assets,equipment,storage,workflow,siril,node-list}.md`、`docs/product/**`（8 篇）、`docs/api/http/README.md`、`docs/api/mcp/README.md`、`docs/api/http/routes.md`、`docs/api/mcp/{canvas,connection,equipment,equipment_groups,library,node,projects,workflow}.md`｜内容迁入新页或改由生成器输出；无无承接删除。
- 2026-12-07｜修改｜`scripts/render_api_reference.py`｜新增 `--output`，生成页链接按输出目录计算；删除对 `docs/api` 的写死路径。
- 2026-12-07｜修改｜`tests/packaging/test_api_inventory.py`｜生成页改为临时目录生成核对，新增「生成页不检入」断言。
- 2026-12-07｜修改｜`tests/packaging/test_document_navigation.py`｜权威入口改为新页；新增旧页面不得复活的断言。
- 2026-12-07｜修改｜`AGENTS.md`、`README.md`、`mcp/README.md`、`benchmark/README.md`、`.agents/skills/{comfy-frontend,http-develop,mcp-develop}/**.md`、6 个 Feature 记录｜入口路径与链接改写为 `architecture.md`、`development.md`、`modules/*`；`node-develop` 缺失链接改为 `comfyui` 参考或纯文字。
- 2026-12-07｜移动｜49 个 `.agents/features/archive/completed/feature/2026-11-28_*/` → `.agents/features/2026-11-28_*/`｜需求无用户追认（其中 19 份日志的真实 Siril 表述与替身证据不符），补验改判为候选、待决定。
- 2026-12-07｜修改｜上述 49 份 `log.md`｜更新「当前状态」、补「影响文件」移动行与「关键变化」更正说明；原文保留。
- 2026-12-07｜修改｜`archive/completed/feature/2026-12-05_开库生命周期九状态与五步骤对外一致/log.md`、`.agents/features/completed/feature/2026-12-06_预览倍率与快速预览/log.md`｜更正 `step` 在 waiting 状态的语义与 S11 刷新按钮措辞。
- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-06_契约治理索引/evidence/architecture-investigations/`（4 份调查 Markdown + 4 张截图）、同 Feature `evidence/agent-knowledge-software/{TECH,CLOSE}.md`、`.agents/features/paused/feature/2026-12-06_素材导入与设备表单/evidence/TEST_PLAN-2026-11-24.md`｜从 Git HEAD 恢复第五阶段未搬迁的唯一载体。
- 2026-12-07｜修改｜`report-04-file-inventory.json`｜顶部加 `_note`，声明为历史清单、路径均已失效。

- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-06.md`、`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-06-docs.md`｜同步子 Agent 并发要求。

- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-06-docs.md`｜记录第六阶段文档精简方案、迁移顺序和验收要求。
- 2026-12-07｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md`｜记录已确认的文档组织、补充指南入口和第六阶段待验证场景。

- 2026-12-07｜新增｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-06.md｜记录第五阶段补验、逐场景复核及追溯任务；等待用户明确要求执行。
- 2026-12-07｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md｜登记第六阶段指南及第五阶段复核缺口。



- 2026-12-06｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-05.md｜通读第四阶段 16 份 Markdown 后补充逐报告核销、证据迁移和删前复核。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md`｜记录需求、探查入口及进展。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt.md`｜保存第一轮探查详细任务。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-02.md`｜保存第二阶段独立任务。
- 2026-12-06｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt.md`｜将第二轮任务拆出，保留第一轮内容。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01.md`｜第一轮汇总报告：执行摘要、基线与方法、覆盖统计、23 个归档 Feature 提取清单、docs 清单、CON-01…CON-33 冲突、SUP-01…SUP-05 交叉核对、断链与结构问题、DEC-01…DEC-12 待决定、未覆盖范围、下一轮建议。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-archive-early.md`｜子报告：7 个早期 Feature（2026-11-22 ~ 11-25）通读与代码核对。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-archive-mid.md`｜子报告：6 个中期 Feature（2026-11-27 ~ 11-29）通读与代码核对。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-archive-late.md`｜子报告：10 个后期 Feature（2026-12-01 ~ 12-05）通读、归档设计到现行 docs 映射表与取代链。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-docs-api.md`｜子报告：`docs/api/**` 与 149 条 HTTP 路由、73 个 MCP 工具的逐项核对。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-docs-arch-dev.md`｜子报告：`docs/architecture`、`development`、`integrations` 14 篇与实现的核对。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-docs-domains-product.md`｜子报告：`docs/domains`、`docs/product`（含场景页）与实现、节点清单的核对。
- 2026-12-06｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md`｜追加第一轮状态、验收场景实际结果、报告入口与关键变化。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02.md`｜第二轮汇总：执行记录、统计复核、A/B/C/D 汇总、9 个归档清单、源→目标映射、删除清单、链接核对、第一轮更正、未覆盖、18 项待决、后续建议。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a1-storage.md`、`report-02-a2-equipment-image.md`、`report-02-a3-asset-model.md`、`report-02-a4-agent-assets.md`、`report-02-a5-docs-system.md`、`report-02-a6-v1-cleanup.md`、`report-02-a7-contract-governance.md`、`report-02-a8-frontend.md`、`report-02-a9-siril-nodes.md`、`report-02-a10-node-locale.md`、`report-02-a11-library-http.md`、`report-02-a12-preview.md`、`report-02-a13-arch-backend.md`、`report-02-a14-standardization.md`、`report-02-a15-mcp-lifecycle.md`、`report-02-a16-library-modular.md`｜每条功能线的源→功能点→处置映射、A/B/C/D 分类、归档摘要、逐文件删除候选与未覆盖项。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-22_数据根与开库生命周期/log.md`｜合并 `2026-11-22-01-mcp-storage-init` 与 `2026-12-05-01-data-directory-optimization`。
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-22_设备与图像数据接入/log.md`｜来源 `2026-11-22-02-equipment-image-data-integration`。
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-24_素材设备与存储整合/log.md`｜来源 `2026-11-24-03-asset-equipment-storage-integration`。
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md`｜合并 `2026-11-25-04-agent-asset-management` 与 `2026-11-25-07-agent-knowledge-software`。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-25_文档体系重组/log.md`｜合并 `2026-11-25-05-docs-reorganization` 与 `2026-11-28-01-document-contract-governance`。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md`｜合并 `2026-11-27-02-frontend-host-alignment` 与 `2026-12-05-06-frontend-architecture`。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`｜来源 `2026-12-01-01-library-equipment-http`。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`｜合并 `2026-12-04-01-architecture-redesign` 与 `2026-12-05-05-backend-architecture`。
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-05_MCP内置生命周期/log.md`｜来源 `2026-12-05-02-mcp-lifecycle`。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-28-01-document-contract-governance/`（`PRD.md`、`DEV.md`、`TEST.md`，目录随之退出）｜内容逐字存在于 `2026-11-28-02-autostretch-node/` 的「合并来源」段，Markdown 入链 0。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-28-03-asset-node-simplification/`（`PRD.md`、`DEV.md`、`TEST.md`，目录随之退出）｜同上。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/assets/DEEPSEEK-full-astrophoto-1.md`｜0 字节空文件。
- 2026-12-06｜删除｜`.agents/features/archive/2026-12-05-03-library-integration/docs/three-tier-design.md`、`.agents/features/archive/2026-12-05-03-library-integration/docs/full-implementation-plan.md`｜三端职责与工具面已由 `docs/architecture/ownership.md:22`、`docs/integrations/mcp.md`、`docs/api/inventory.json` 完整承接，入链 0。
- 2026-12-06｜删除｜`.agents/features/archive/2026-12-05-04-modular-node-interface/DESIGN.md`｜`DEV.md:28` 已声明其为不代表确认方案的草案。
- 2026-12-06｜修改｜`docs/architecture/frontend.md:109`｜将指向已搬迁 `UI.md` 的断链改为 `../../.agents/features/archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情`（归档搬迁所必需的链接更新，未改正文语义）。
- 2026-12-06｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a5-docs-system.md`、`report-02-a14-standardization.md`、`report-02-a15-mcp-lifecycle.md`｜将 4 处引用 `docs` 内相对链接语法的原文改为纯文本，避免活动 Feature 报告触发文档门禁断链。
- 2026-12-06｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md`｜追加第二轮状态、S5 实际结果、归档/删除/链接核对记录与关键变化。
- 未改动：`.agents/features/archive/` 其余 228 个文件、`docs/` 其他页面、`astrophoto/**`、`nodes/**`、`extension/**`、`mcp/**`、`frontend/**`、`tests/**` 及配置；未提交、未推送。
- 2026-12-06｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-docs-arch-dev.md`、`report-01-docs-domains-product.md`｜将 2 处引用 `docs` 内相对链接语法的原文改为纯文本引用，避免文档门禁在子报告中报断链（内容与结论未变）。
- 未改动：`.agents/features/archive/**`、`docs/**`、`astrophoto/**`、`nodes/**`、`extension/**`、`mcp/**`、`frontend/**`、`tests/**` 及全部配置；本轮为只读调查。

- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-03.md`｜第三阶段独立交接指南。

- 2026-12-06｜修改｜`README.md`｜删除只为已放弃的绘图板示例保留的 Vue 示例致谢句（保留 GPL 声明）。
- 2026-12-06｜修改｜`docs/README.md`｜知识所有者表「双包发布」改为「发行与安装」，与单包叙事一致。
- 2026-12-06｜修改｜`docs/api/README.md`、`docs/api/http/README.md`、`docs/api/http/examples.md`、`docs/api/http/routes.md`、`docs/api/mcp/contracts.md`｜新增数量口径表（149/134/77/73/4）、镜像前缀段、`StorageError` 与错误封装写法、`relocate` 分组标题改为「宿主路径导入」、`version` 语义与 `/library/catalog-import/{id}` 参数、删除幽灵码 `FRAME_TYPE_REQUIRED`。
- 2026-12-06｜修改｜`docs/architecture/diagnostics.md`、`docs/architecture/frontend.md`、`docs/architecture/overview.md`、`docs/architecture/ownership.md`｜诊断枚举补 `host`/`mcp.log`/`rejected`；`StorageError.message` 改为「仅异常文本」；私有实例前缀写入生命周期第 5 步；storage 分层与 `groups/` 边界按实现重写。
- 2026-12-06｜修改｜`docs/development/node-interface.md`、`docs/development/publishing.md`、`docs/development/setup-and-testing.md`、`docs/development/standardization.md`、`docs/development/testing.md`｜删绘图板步骤与双包残句；发布流程按 `scripts/release.py` 写实；测试与门禁改为 feature-lifespan 现行做法；`node_definition.py` 双轨现状。
- 2026-12-06｜修改｜`docs/domains/assets.md`、`docs/domains/equipment.md`、`docs/domains/node-list.md`、`docs/domains/siril.md`、`docs/domains/storage.md`、`docs/domains/workflow.md`｜温度 ±1°C、可绑定矩阵、子帧组三值、名称唯一、单列 `relative_key`、项目多文件夹引用；存储 9 状态表与登记文件表；预览倍率随工作流与 1/16 目标；节点 71=5+66。
- 2026-12-06｜修改｜`docs/integrations/mcp.md`、`docs/integrations/siril.md`｜单包内置与 8765、四层边界、77=73+4、`SERVER_STOPPED`、更新卸载重启生效与状态分离；Siril 白名单与半开版本窗口。
- 2026-12-06｜修改｜`docs/product/requirements.md`、`docs/product/assets/overview.md`、`docs/product/extension/overview.md`、`docs/product/system/overview.md`、`docs/product/workflow/overview.md`｜诊断导出已实现、单包现状与未验收清单、证据锚点修正、兼容性三态、预览档位 1/8 与 1/16 目标。
- 2026-12-06｜修改｜`docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/场景/AstroPhoto 数据目录 生命周期.md`、`docs/product/场景/素材设备预设与项目.md`、`docs/product/场景/项目初期.md`｜开库触发点、搬迁已实现与部分素材迁移无入口、拍摄预设已实现、拍摄组合保留为目标并补三条已确认规则。
- 2026-12-06｜修改｜`scripts/render_api_reference.py`｜仅改 `assets` 分组标签常量（文档渲染器，经主 Agent 批准，非产品实现）。
- 2026-12-06｜修改｜`tests/packaging/test_document_navigation.py`｜将 `test_feature_pipeline_entrypoints_available` 换成 `test_feature_lifespan_skill_and_archive_logs_available`（skill 六章节 + 归档日志逐篇六章节）。
- 2026-12-06｜修改｜`.agents/features/completed/refactor/2026-11-25_文档体系重组/log.md`｜将原 `CLOSE.md` 的三条知识候选与用户「不写入」决定提取进 S6，并注明原文件行号引用为历史位置。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-25-05-docs-reorganization/CLOSE.md`｜内容已提取入新归档 log，删除前 Markdown 入链为 0。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-03.md`｜第三阶段汇总：分工与派发记录、迁移结果、用户决定落档、验证、清理与映射、复核处理、待决、未覆盖。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-03-{storage,assets-equipment,mcp-siril,architecture,product,product-assets-nodes,product-system,api,development,cleanup-map,review}.md`（11 份）｜各 lane 的迁移条目表、锚点校验、保留项、验证与未覆盖；其中清理候选与独立复核两���由主 Agent 从运行器产物回收。

- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/guide_prompt-phase-04.md`｜第四阶段独立迁移与清理指南。

- 2026-12-06｜新增｜`.agents/features/2026-12-06_{预览倍率与快速预览,Siril候选能力,节点双语与命令面,节点接口单轨迁移,契约治理索引,拍摄组合与设备预设,素材导入与设备表单,错误码与契约一致性,知识检索,用户记忆与个性化,工作流历史版本,V1遗留收尾}/log.md`（12 个活动 Feature，均六章节）｜把只存在于归档的已确认未实现需求与候选迁出，标明「已确认未实现」「候选、待决定」，验收场景全部标「未执行」。
- 2026-12-06｜修改｜`docs/product/extension/overview.md`、`docs/product/assets/overview.md`、`docs/product/workflow/overview.md`、`docs/product/skills/overview.md`、`docs/product/knowledge/overview.md`、`docs/product/memory/overview.md`、`docs/architecture/frontend.md`｜D18 行锚迁移：72 条链接改写为现行 docs 标题锚/活动 Feature/completed 日志章节，5 条删除（无等价承接）。由 L14 执行，主 Agent 授权。
- 2026-12-06｜修改｜`docs/domains/workflow.md`、`docs/domains/siril.md`、`docs/domains/assets.md`、`docs/domains/equipment.md`、`docs/product/requirements.md`、`docs/product/场景/AstroPhoto 数据目录 生命周期.md`、`docs/product/场景/素材设备预设与项目.md`、`docs/api/http/contracts.md`、`docs/architecture/diagnostics.md`、`docs/development/node-interface.md`｜按各 lane 核对结果修正断言（预览倍率范围与 1/16、单节点正式处理、`input_factor` 含 8、±1°C 两处、拍摄组合已确认/待确认拆分、收集结果节点、主帧转换「接口允许/界面不提供」、Siril 裁剪序列与分类名、七命令候选入口、`outcome=ready`、`source_input`、双轨目标）。
- 2026-12-06｜修改｜`AGENTS.md`｜Commands 补 4 条实际门禁（`tests/packaging`、`pnpm test`、`check:build`、`check:proxy`）。
- 2026-12-06｜修改｜`.agents/features/completed/refactor/2026-11-22_数据根与开库生命周期/log.md`、`.agents/features/completed/feature/2026-11-22_设备与图像数据接入/log.md`｜归档说明改为记录本阶段实际删除的 3 个文件，不再声称「全部保留未删除」。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-002/host-acceptance.py`、同目录 `host-child.py`｜与 RUN-001 同名文件 SHA-256 完全相同（`f34cc3ba…`、`60eb32ee…`），无信息损失；`RUN-002/` 变空后 `rmdir`。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/host-restart.md`｜90 B，内容被同目录 `04_DEV_LOG.md:456`（DEV-123）吸收，删除前全仓 0 入链。
- 2026-12-06｜删除｜`.agents/features/archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-002/`（空目录）｜随两个重复脚本删除后变空。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04.md` 与 14 份 `report-04-*.md`｜第四阶段汇总与逐 lane 子报告（预览、Siril、节点双语、节点接口、契约治理、标准化、V1、素材设备、4 份收尾、行锚迁移、独立复核）。

- 2026-12-06｜修改｜`docs/README.md`｜新增「活动 Feature」表，给 12 个新建 Feature 统一入口（独立复核 S3）。
- 2026-12-06｜修改｜`docs/integrations/mcp.md`｜本机边界表述按 `astrophoto/api/security.py` 收紧：Host 主机名须为回环、同源 `Origin` 接受、跨源与转发头拒绝（独立复核 S2）。
- 2026-12-06｜修改｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a5-docs-system.md`、同目录 `report-04-v1-legacy.md`｜把两处链接语法字面量改成文字表述，消除跨平台断链风险（独立复核 S1）。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-review.md`｜独立复核：18 条断言抽查、删除合规、报告与磁盘一致性、提交前必办事项。

- 2026-12-06：用户要求创建 Feature，通过 Pi Agent 分轮探查历史归档与项目文档，并在审阅报告后继续制定提示词。
- 2026-12-06：将详细探查提示词移至 guide_prompt.md，日志保留入口；报告按轮次单独保存。
- 2026-12-06：增加并行子 Agent 分工、独立报告和冲突交由用户决定的要求。
- 2026-12-06：执行第一轮探查。模型披露：实际运行 `opencode-go/deepseek-v4.1-flash` + `high`，**不是**提示词假定的非 flash「DeepSeek V4.1 High」，6 份子报告与汇总报告均已如实标注。
- 2026-12-06：EARLY 子 Agent 首轮因 `429 rate_limit_error` 中断且无产出，未覆盖文件；重新派发同范围任务后完成。期间未修改他人文件、未覆盖既有产物。
- 2026-12-06：6 个子报告产物被运行器写入 `subagent-artifacts/`（含 1 份子 Agent 双写），主 Agent 逐一复制进本目录并核对无同名覆盖；`report-01-docs-domains-product.md` 由子 Agent 直接写入仓库。
- 2026-12-06：主 Agent 交叉核对推翻 2 条子报告结论——`docs/domains/node-list.md` 的 16 个分组与 `PUBLIC_WORKFLOW_GROUPS` 逐条一致（DOM 报告的「分类不一致」不成立，真实问题是遗留 `WORKFLOW_GROUPS` 与旧翻译键残留）；`compatibility.py` 为半开区间，`0.46.1` 判 `unsupported`（ARCH 报告的「实现更宽」不成立）。同时更正 `docs` 行数口径为 10,557。
- 2026-12-06：第一轮共形成 71 条条目，其中冲突 33 条、待用户决定 12 项。影响面集中在 `docs/product/场景/` 与 `docs/product/requirements.md`（用户决定未回填）、7 篇手写 API 契约页、1 条文档断链（`docs/architecture/frontend.md:109` → 已搬入 `archive/` 的 `UI.md`）。
- 2026-12-06：第一轮结论未当作已决定事项；重建方案、历史知识落点（DEC-11）与预览倍率等 12 项等待用户选择，选前不修改 `docs`、归档与代码。
- 2026-12-06：以只读方式模拟 `tests/packaging/test_document_navigation.py` 的检查范围（`docs/**`、`.agents/skills/**`、活动 Feature、4 个入口文件，共 82 篇）跑一遍链接与锚点判定：除 `docs/architecture/frontend.md:109` 这条因归档搬迁产生的断链外，其余全部通过；期间修正了 2 篇子报告内误用的 `docs` 内相对链接语法。**未运行 pytest**，该结论为脚本模拟。

- 2026-12-06：用户确认按实际功能拆分并优先归档已完成或已放弃内容；完整提取和核对后可移除旧文件，并鼓励 10 个以上子 Agent 并行。第二轮尚未执行。

- 2026-12-06：用户要求按阶段保留独立指南；第二轮任务移入 guide_prompt-phase-02.md，保留第一轮指南。
- 2026-12-06：执行第二轮。模型披露：主 Agent 与 16 个子 Agent 均为 `opencode-go/deepseek-v4.1-flash` + `high`，**不是**任务假定的非 flash「DeepSeek V4.1 High」；13 份子报告自行披露，其余由汇总报告统一披露。
- 2026-12-06：并行实施碰到两项环境限制：`429 rate_limit_error` 使首轮 16 并行中的 10 条失败；脚本运行时有约 30 分钟上限，2 次被截断。通过缩小批量（3 条一批）与追加追跑补齐，16 条功能线最终全部完成，未虚报并行成功率。
- 2026-12-06：6 条已完成的功能线只在回复中输出报告而未按指令落盘，主 Agent 从运行器产物回收为仓库内 `report-02-*.md`，未覆盖任何既有文件。
- 2026-12-06：按实际功能而非旧文件重组：1 个旧文件可拆到多个功能，多个旧文件可合成 1 个功能；最终从 23 个遗留目录得到 9 个功能归档（`archive/completed/{feature,refactor}/`）。
- 2026-12-06：保守执行删除：实测 10 个候选的 Markdown 入链为 0、内容有等价载体且均在 Git 索引内才删除；其余因 `docs` 的 78 条行锚引用（77 条为 `#L<n>`）、单一台账与未通读附件而保留，不以「已归档」推定无用。
- 2026-12-06：5 个功能因仍有未完成项或未决事项而**未归档**（V1 遗留清理、Siril 节点、节点双语、标准化、模块化节点/预览优化），按指南留在 B/C，不将部分完成标为 completed。
- 2026-12-06：静态复现文档门禁（99 篇）从 5 条错误降到 0；同时记录结构性风险：`docs` 中 78 条链接指向归档文件，归档再搬迁或行号变化即会集体失效。
- 2026-12-06：第一轮 5 条结论被更正（开库 9 状态、F3 附件 43、标准化目录可经 HEAD 恢复、温度参与 1°C 比较、`asset_locations` 紧凑列），已在 report-02.md §10 逐条记录；仍未运行任何测试，未将静态核对标为验收通过。

- 2026-12-06：用户确认第三阶段允许修改 docs 和 AGENTS.md，按功能先迁移已确认内容并在核对后移除旧格式记录；主 Agent 实测文档导航测试 3 通过、1 失败，失败为旧 feature-pipeline 断言。

- 2026-12-06：执行第三阶段。模型披露：主 Agent 与全部子 Agent 均为 `opencode-go/deepseek-v4.1-flash` + `high`，**不是**任务假定的非 flash「DeepSeek V4.1 High」。
- 2026-12-06：旧 `test_feature_pipeline_entrypoints_available` 因 skill 与模板已移除而失败；改为现行 feature-lifespan 校验（skill 六章节 + 归档日志六章节），`tests/packaging` 从 3 passed/1 failed 变为 31 passed/1 failed（剩余失败为既有 `fits.emptyFolder` 词条缺口）。
- 2026-12-06：第二批 4 条 lane 全部 `429 rate_limit_error`，改 1–2 条并发重跑后均成功；两份只读报告（清理候选、独立复核）由主 Agent 从运行器产物回收入库。
- 2026-12-06：发现 `phase-04-decisions.md` 已记录 38 项用户决定，与部分并行 lane 写入的「待确认」冲突；主 Agent 按其改写预览倍率、拍摄组合、校准主帧、多文件夹引用、项目引用规则、MCP 更新卸载与状态分离、绘图板放弃、版本字符串等 12 组内容。
- 2026-12-06：独立复核查出 P0×1（移除存储位置会迁移文件被写成不会搬迁）、P1×2（链接依赖未跟踪归档目录；拍摄组合与已确认决定相反），均已修；P2 已修 5 项，其余列待办。
- 2026-12-06：清理仅删 1 篇（`2026-11-25-05/CLOSE.md`），先提取再删；13 个被 `docs` 行锚引用的归档文件、4 条入链的 `25-04/07_CLOSE.md`、94 个附件与 7 个未收口目录保留。**风险**：本轮删除的原为 tracked 文件，内容现只存于未跟踪的新归档 log，提交时必须一并纳入。
- 2026-12-06：未运行 `ruff`、`pnpm`、真实宿主、真实 Siril、MCP 客户端与 Manager 装/卸验收；未提交、未推送。

- 2026-12-06：用户确认 docs 精简与按实际功能初始化 Feature，候选标待决定，并要求将本 Feature 自身的记录纳入迁移范围。第四阶段指南已创建，尚未执行。

- 2026-12-06：第四阶段执行。模型披露：主 Agent 与全部子 Agent 均为 `opencode-go/deepseek-v4.1-flash` + `high`，**不是**任务假定的「DeepSeek V4.1 High」。
- 2026-12-06：15 条 lane、19 次派发；L2/L3/L4/L5 首轮 `429 rate_limit_error` 未启动，缩批重发后完成；无 lane 被虚报完成。
- 2026-12-06：D18 行锚迁移完成——79 条中 72 条改写、5 条删除、0 失败；`docs`/`AGENTS.md`/skills 指向非 `completed` 归档的链接实测归零，这是 21 个目录将来能退出的前提条件之一。
- 2026-12-06：发现并纠正一条被埋没的用户决定——「全部节点迁移到公共声明、不保留长期双轨」只存在于归档 `2026-12-05-04/PRD.md:30-34`，`docs/development/node-interface.md` 一直只描述双轨现状；已补目标陈述并建 Feature 承接。实测双轨 64 个文件 / 2 个声明。
- 2026-12-06：新建 12 个活动 Feature；`2026-11-25-07`（1,107 行）此前从未被提取，其已实现 FRs（统一素材删除、侧栏状态、MCP 工具简化、Siril 面板）仍缺完成归档，已列为 P1。
- 2026-12-06：删除仅 3 文件 + 1 空目录。21 个旧目录全部保留：`docs` 链接已归零，阻碍是 completed 日志的约 200 处 `源:行号` 引用与附件唯一证据（11-22-01 的 24 个附件、11-24-03 的 2 份 JUnit、12-01-01 的 60 条三元组等）。
- 2026-12-06：核对发现 `07_CLOSE.md:35` 称归档时 44 份文件，现存 35 份，差额原因无法定位（无 git 历史）；`RUN-003/baseline.json` 的 69 条 SHA 是仓库文件而非归档文件，两者不可混用。
- 2026-12-06：`rg` 默认跳过隐藏目录导致此前多处「0 入链」判断失真；本阶段全部改判为逐文件路径字符串/链接解析，并据此更正 `report-03-cleanup-map.md` 的口径。
- 2026-12-06：门禁实测 `pytest tests/packaging/test_document_navigation.py` 4 passed；`tests/packaging` 31 passed / 1 failed（`fits.emptyFolder`，HEAD 既有）。未运行真实宿主、`pnpm`、`ruff`、Siril/MCP 验收；未提交、未推送。

- 2026-12-06：独立复核（L15，只读、无 shell）结论「OK with notes」：18 条事实抽查 17 条准确（94%），1 条不准确为 `docs/integrations/mcp.md` 的本机边界表述（已按 `security.py:23-38` 改正）；3 个删除均合规；阻断项为「门禁与 docs 依赖未跟踪目录」「标准化归档唯一载体未跟踪」「验收数字 79/77 与 150/142 不自洽」，均已修正或写入提交前必办。
- 2026-12-06：数字口径复核后更正：旧目录 Markdown 起始 **143** 篇（非 150）、结束 **142** 篇；行锚基线 **79** 条 = HEAD 上 78 条指向 `archive/2026-1*` + 1 条当时仍在活动目录的标准化 `UI.md`，L14 实收 77 条（72 改写 / 5 删除）。

### 第五阶段（2026-12-07）

- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/phase-05-lane-brief.md`｜Wave 1/Wave 2 统一作业说明（判定规则、表格列定义、写入白名单、粒度、六章节要求、附件规则）。
- 2026-12-07｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/check-05-references.py`｜旧目录、门禁链接、归档日志章节的自检脚本。
- 2026-12-07｜新增｜`report-05.md`、`report-05-storage-init.md`、`report-05-equipment-image.md`、`report-05-frontend.md`、`report-05-siril.md`、`report-05-node-locale.md`、`report-05-library-http.md`、`report-05-build-{storage-a,storage-b,equipment-a,equipment-b,frontend-a,frontend-b,siril-a,siril-b,siril-c,siril-d,node-locale,library-http-a,library-http-b,asset-storage,agent,docs-v1,contract,architecture,misc}.md`｜第五阶段汇总与 19 份 lane 报告。
- 2026-12-07｜新增｜`.agents/features/2026-1*_*/log.md`（204 个活动 Feature）、`archive/completed|abandoned|paused/**`（182/26/1 篇）、32 个 `evidence/` 目录（119 个文件）｜按验收场景拆分后的单场景记录与证据；完整清单见 [report-05.md](report-05.md) §3 与 §5。
- 2026-12-07｜删除｜`.agents/features/archive/` 根部 21 个旧格式目录（`2026-11-22-01`…`2026-12-05-06`，含 234 文件 142 篇 Markdown）｜内容已按场景迁出并核对入链为 0，逐来源映射见 [report-05.md](report-05.md) §5。
- 2026-12-07｜删除｜`archive/completed/refactor/2026-11-22_数据根与开库生命周期`、`archive/completed/feature/2026-11-22_设备与图像数据接入`、`archive/completed/feature/2026-11-24_素材设备与存储整合`、`archive/completed/feature/2026-11-25_Agent素材管理与分类披露`、`archive/completed/refactor/2026-11-25_文档体系重组`、`archive/completed/refactor/2026-11-27_前端宿主对齐与分层`、`archive/completed/refactor/2026-12-01_素材设备HTTP分层`、`archive/completed/refactor/2026-12-04_架构重设计与后端分层`、`archive/completed/feature/2026-12-05_MCP内置生命周期`（9 篇混合日志）｜二次/三次拆分后由单场景 Feature 取代，拆分明细见 [report-05.md](report-05.md) §5。
- 2026-12-07｜移动｜`archive/2026-11-28-02-autostretch-node/{GOAL,SIRIL-CLI-AUDIT,SIRIL-NODE-INVENTORY,SIRIL-CALIBRATION-PROPOSAL}.md`、`archive/2026-11-29-01-node-localization-follow-up/{COMMANDS,DECISIONS}.md`、`archive/2026-11-25-06-v1-legacy-remediation/AUDIT.md`、`archive/2026-11-27-02-frontend-host-alignment/assets/DESIGN_SYSTEM.md`、`archive/2026-11-24-03-…/assets/test-runs/**` 等 → 对应 Feature 的 `evidence/`｜唯一载体与共享证据按场景归属，所有者见 [report-05.md](report-05.md) §6.1。
- 2026-12-07｜修改｜`docs/README.md`｜「活动 Feature」表头改为「主题入口」，说明自第五阶段起一个 Feature 只覆盖一个验收场景、完整清单以目录为准。
- 2026-12-07｜修改｜`docs/product/assets/overview.md`、`docs/product/skills/overview.md`、`.agents/features/paused/feature/2026-12-06_拍摄组合与设备预设/log.md`｜27 条指向已拆分 completed 日志的行锚改为文字说明「历史验收记录，已按场景拆分为独立 Feature」。
- 2026-12-07｜修改｜`2026-11-22_空数据根首建四个目录与两份配置`、`2026-11-22_新增存储位置拒绝卷根与重叠路径`、`2026-11-28_节点方案先确认再实施`、`2026-11-28_CLI帮助快照缺失与重建`、`2026-11-28_逐项核对CLI后再适配节点`、`2026-11-28_校准批量专用选项取舍`、`2026-12-06_节点双语与命令面` 的 `log.md`｜登记主 Agent 代为执行的证据搬迁。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 第一轮详细提示词：[guide_prompt.md](guide_prompt.md#第一轮-pi-agent-探查提示词)；报告：[report-01.md](report-01.md)（含 6 份子报告链接）。
- 第二轮：[任务](guide_prompt-phase-02.md#第二轮-pi-agent-任务)；[报告](report-02.md)（含 16 份子报告链接）。
- 当前任务：[第三阶段指南](guide_prompt-phase-03.md)（已执行）；报告：[report-03.md](report-03.md)（含 11 份子报告）。
- 第四阶段：[任务](guide_prompt-phase-04.md)（已执行）；报告：[report-04.md](report-04.md)（14 份 lane 子报告 + [独立复核](report-04-review.md)）。
- 当前任务：[第五阶段指南](guide_prompt-phase-05.md)；完成后写 report-05.md。
- 2026-12-06｜模型更正：第五阶段指定 `opencode-go/deepseek-v4.1-flash`，推理等级 `high`；保留此前各阶段实际模型披露。
- 2026-12-06：对照第四阶段汇总、14 份分工报告及独立复核更新第五阶段指南。逐一登记历史证据、阅读缺口、冲突和迁移前置。S8 仍待第五阶段执行与验证。
- 2026-12-06：第五阶段指南补充最终目录树、各状态归类、日志及附件要求和归零交付条件；目录名称为示例，实际结果以逐场景核验为准。

- 2026-12-07：第五阶段执行完毕。19 条 lane、34 次派发；P1 的 8 条与 P2 的 L13 共 9 次 `429 rate_limit_error` 失败，缩批重发后全部完成，实际并发只能到 2–4（未虚报 10+ 并行）。
- 2026-12-07：**旧格式 Feature 归零**。`archive/` 根部旧目录 21 → 0，9 篇混合 completed 拆分后删除；结束时 217 活动 / 182 completed / 26 abandoned / 1 paused。
- 2026-12-07：确认「已实现但没有当前测试或界面验收」一律留在活动目录；`completed` 只承接已确认目标 + 当前版本对应实跑通过 + 适用验收齐备的场景。B5 的 23 条「跑通即归档」与 41 个 Siril 活动场景列入后续复核。
- 2026-12-07：证据按场景归属：32 个 `evidence/` 目录 / 119 个文件；45+39 张历史截图确认丢失只留名称记录；含本机账户路径的截图按脱敏约定只保留文字记录。
- 2026-12-07：门禁 `pytest tests/packaging/test_document_navigation.py` 4 passed（含最终态），`tests/packaging` 31 passed / 1 failed（`fits.emptyFolder`，HEAD 既有）。未运行 pnpm、真实宿主、真实 Siril 界面轮、MCP 客户端与 Manager 装/卸。
- 2026-12-07：本阶段新增内容全部未跟踪，提交时必须与删除项一并纳入，否则干净检出会断链并丢失唯一载体。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

- 2026-12-07：第五阶段报告复核发现部分 completed 验收不足、部分日志仍含多个独立场景、旧路径脚本的名称集合在旧目录删除后为空，且部分文档追溯入口与已确认决定未同步。已制定第六阶段补验指南；未执行补验。
- 2026-12-07：确认 Agent 优先、按模块整合、一份架构总览和开发指南、API 参考按需生成。文档精简纳入第六阶段补验之后，已保存独立补充指南。
- 2026-12-07：用户更新第六阶段并发要求：除收尾阶段外，主 Agent 尽量保持至少 3 个子 Agent 同时运行，最多同时运行 10 个；受任务数量、限流或工具限制时记录实际情况。两份第六阶段指南已同步。

### 第六阶段（2026-12-07）

- 2026-12-07：补验执行完毕。台账 426 份日志六章节齐全、0 零场景、0 日志内失效链接、119 证据文件；49 个 Siril 场景由 completed 移回活动，活动 217 → 266、completed 182 → 133。
- 2026-12-07：更正第五阶段三处口径——23 条清单位于 `report-05-build-siril-c.md:111`（不是 siril-a）；127 场景实际为 60 completed / 44 活动 / 6 abandoned / 17 并入（不是 76/41/10）；「41 个 Siril 活动场景」不成立（44 个专用目录 + 17 并入节）。历史报告不覆盖，更正登记在 [report-06.md](report-06.md)。
- 2026-12-07：19 份 siril-d 日志声称真实 Siril 执行，实测为 monkeypatch 替身；21 份 siril-c 日志的 `Q1` 引用悬空。两处均随移回在状态行与关键变化说明，原文保留待逐句改写。
- 2026-12-07：恢复第五阶段未搬迁的唯一载体 13 份（契约调查 4 份 + 截图 4 张 + 测试计划 1 份 + `TECH.md`/`CLOSE.md` + 旧清单标注）；契约调查原文实际随旧目录删除，旧报告「保留原位」的表述不成立。
- 2026-12-07：引用检查器重写为固定 23 个旧来源基线；857 条相对链接 0 失效、0 无效锚点、0 指向旧来源；维护面 8 处未标记旧路径与 1 份 237 条失效路径的机器清单登记为待修/待决定。
- 2026-12-07：`docs/` 由 48 篇 10,629 行精简为 17 篇 2,753 行；9 篇生成页退出检入，改为 `render_api_reference.py --output <dir>` 按需生成；`tests/packaging` 30 passed / 1 failed（`fits.emptyFolder`，HEAD 既有）。
- 2026-12-07：素材类型固定按「已确认目标 / 当前实现」拆写；离线 MCP 提交保持待核对；预览 S11/S12 刷新措辞按实现更正；数量口径 149/134/77/73/4、版本半开区间与节点双轨复核一致。
- 2026-12-07：子 Agent 实际并发 2–3：V1/V5/V6 与 V2 首轮共 5 次 `429 rate_limit_error` 失败，V1/V5/V6 由主 Agent 直接完成；V2/V3/V4 交付报告。未达到 3–10 常驻要求，已在本报告披露。
- 2026-12-07：未提交、未推送。第五、六阶段的新增与删除必须一并纳入提交，否则干净检出断链并丢失唯一载体。

### 第七阶段准备（2026-12-07）

- 用户确认第七阶段只做文档与验收收尾；高斯模糊、图像反相及其他节点相关内容先保留，参数与验收仍须分别核实。
- 用户确认第四阶段文件清单在核对承接完整后精简为数量与原清单哈希摘要；若承接不完整则保留并报告。制定指南时清单未被 Git 跟踪，未发现第六阶段声称添加的 _note 或逐项哈希。
- 复核发现此前决定已覆盖场景粒度、离线 MCP 独立提交与素材类型固定，不再重复列为待决定；49 条 Siril 场景的真实 CLI、替身和统一状态措辞须逐份核实。
- 已创建 [guide_prompt-phase-07.md](guide_prompt-phase-07.md)；第七阶段尚未执行，本次未修改业务代码、提交或推送。

### 第七阶段执行（2026-12-07）

- 状态清点：开工 266 活动 / 133 completed / 26 abandoned / 1 paused（426 份日志）；结束 307 / 126 / 27 / 1（461 份）。completed −7 = C6 −3、C7 −2、C3 −2；abandoned +1 为「移除高斯模糊与反相节点」被用户 2026-12-07 保留决定取代；活动 +41 = C6 +3、C7 +4、C3 +2、splits-a +21、splits-b +11。
- completed 复核：7 条 lane 覆盖全部 133 份。C1 29、C2 21、C4 15、C5 21 全部维持；C3 18 维持 / 2 移回；C6 10 维持 / 3 移回；C7 12 场景维持、2 移回、1 abandoned、1 新活动。7 份移回原因均为缺当前断言或真实宿主/界面验收。报告 [report-07.md](report-07.md)。
- Siril：真实 CLI 1.4.5 本轮跑 57 个 `test_siril*.py` 文件 299 passed / 1 failed；`test_siril.py` 107 passed / 1 failed。失败 `test_real_cli_special_calibration_operations` 是 `fix_xtrans` 实际退出成功但日志含 "No information available in preferences"、适配器抛通用 `SIRIL_RUN_FAILED`、测试却匹配该文本，属消息/期望不一致。23+26 条逐条分为真实/混合/替身/间接，19 条夸大与 21 处 Q1 悬空引用已更正；gauss/neg 记为「已确认保留，参数与界面未确认」。
- 场景拆分：`splits-a` 14 份 42 场景 → 39 场景 / 35 目录（新增 21 个活动目录，3 处合并）；`splits-b` 12 份 → 11 个新活动目录，1 份主题记录保留；completed 侧另拆出 2 个活动节点场景、1 个 abandoned。结束时仍有 130 份日志含 2 个以上 `###`（82 活动、35 completed、13 abandoned），未达到严格一场景一 Feature。
- 历史清单：`report-04-file-inventory.json` 为 237 项数组，无 `_note`、无逐项哈希；SHA-256 `bbf62e3d5939ee759599c9f95daa1a33c58cffd93ff12f902c29e1a6ef2ab3a8`（49,698 B / 1,423 行）。237 条均可从 `d9807ba` 读取；21/237 与 23/248 的差额为两个来源 6 文件 + 5 个已删文件。A 106 / B 12 / C 14 / D 105。因 `2026-12-04-01`（9 条仅 Git、5 篇无任何承接）、`2026-12-05-03`（11 条依赖合并链）、`2026-11-22-01` 44/35 条数无法核对、2 条附件无载体，**保留清单**并记录阻碍，未宣称清理完成。
- 更正第六阶段三处：恢复文件为 11 份不是 13；`tests/packaging` 为 31 passed / 1 failed 不是 30/1；JSON 的 `_note` 从未写入。15 份具名载体的正确口径为 9 相同 / 6 仅改路径或说明，11/4 不可复现。
- docs 复核修正：AGENTS 的 `node-develop` 死入口改为 comfyui/mcp-develop/http-develop；`docs/modules/storage.md` 的 `step` 与 `lifecycle_status` 口径；`docs/modules/workflow.md` 与 `docs/README.md` 的离线 MCP 改为已放弃；`docs/modules/diagnostics.md` 与 `docs/modules/siril.md` 改为真实 Siril 部分执行；`docs/modules/nodes.md` 登记 gauss/neg 保留。
- 验证：`tests/backend tests/integration tests/nodes` 1057 passed / 1 failed / 59 skipped；`tests/packaging` 31 passed / 1 failed（`fits.emptyFolder`）；文档导航 + API 清单 11 passed；节点注册 6 passed；MCP 384 passed；`check-06-inventory` 0 缺章节 / 0 零场景 / 0 断链；`check-06-references` 1465 条相对链接 0 失效 / 0 无效锚点 / 维护面待复查 0，`--selftest` 9/9。
- 未修代码/测试缺口：`fits.emptyFolder`；`test_registration.py:220` 恒真；16 条非公开命令 `describe()` 抛 `KeyError`；`test_real_cli_special_calibration_operations` 消息不匹配；`tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes` 超时失败。
- 并行与限流：最多同时 10 个子 Agent；C1、C2、C3、C5 首轮与 C2 重试共 5 次 `429 rate_limit_error`，C1/C2 无产出由主 Agent 接管，C3/C5 重试成功。实际模型 `opencode-go/deepseek-v4.1-flash`，会话推理等级 `max`。
- 未完成：82 份活动多场景日志（另 35 completed、13 abandoned）未全拆；旧清单保留；真实宿主、真实 Siril 界面、MCP 客户端、Manager 装/卸、跨卷搬迁未验收。未提交、未推送。
- 清单处置标记：`report-04-file-inventory.json` **未删除**；其中的 237 条路径在当前工作树均不存在，仅可从 `d9807ba` 读取，报告中的行号是不可作为现行位置的历史标识。摘要只能还原来源/文件数/SHA-256，不能还原逐条 `path/bytes/lines`；逐条数据仅能经上述 Git 对象重算。
