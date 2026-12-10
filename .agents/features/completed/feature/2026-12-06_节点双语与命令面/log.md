# 节点双语与命令面

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动**（2026-12-06 建立）。来源是历史归档 `.agents/features/archive/2026-11-29-01-node-localization-follow-up/`（5 篇 612 行）在第四阶段调查中的未接管部分。
- 目标：承接「节点双语命名与提示」（R1–R3）与「Siril CLI 1.4.5 命令面归并结论」（R14）中**尚无长期落点**的知识，并保管该功能的未完成验收。
- 范围：47 条参数/行为取舍、126 条命令的产品归并结论、真实宿主双语验收、双语资源生成边界。
- 当前进度：2026-12-06 完成来源核对（逐文件通读、47 条与 126 条逐条取证、双语静态统计、13 条入链核查）；证据见 [report-04-node-locale.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-node-locale.md)。
- 剩余工作：见「当前需求」R1–R3 的候选事项；本 Feature **未获准开发**，未修改任何实现、docs、前端或测试。
- 待决定事项：C1–C9（落点、口径、清理与归档判定），全部标「候选、待决定」，不是实施授权。

## 当前需求

状态口径：「已实现」= 代码与资源已在且经静态核对；「候选、待决定」= 只有历史取舍与证据，落点或口径需用户选择；「已确认未实现」= 用户已确认要做但尚未实现——**本 Feature 目前没有此类条目**（用户已确认的 1/16 预览档、统一预览倍率等属预览 Feature，不并入本 Feature）。

- **R1（已实现，验收未完成）**：已公开的 71 个 AstroPhoto 节点按界面语言显示名称、描述、端口名与悬停提示，并覆盖适用节点的选项、参数说明与执行反馈。证据：【码】`locales/zh/nodeDefs.json` 71 键；【测】`tests/nodes/test_registration.py:15-18` 断言描述与每个输出的中英 tooltip；`.venv/Scripts/python.exe -m scripts.siril_locales --check` 退出码 0。**未完成**：真实宿主的 13 条「待用户确认」场景（来源 `TEST.md:54-63,67,70-72`；全文共 22 行含 R13/R10/R8/R15 与业务矩阵）。
- **R2（已实现，验收未完成）**：图像校准与坏像素修复的互斥输入提示、端口保留与后端二选一拒绝一致。证据：【码】`extension/siril/nodes/calibration.py`、`bad_pixels.py`；`docs/domains/siril.md:51,53`；【用】`TEST.md:59-60` 仍有一条「待用户确认」。
- **R3（已实现）**：单张/批量节点开发指引以坏像素修复为实例记录在 `.agents/skills/node-develop/`，规则页取代归档手写约定。
- **C1（候选、待决定）**：47 条参数/行为取舍（默认值、暴露面、拒绝规则、替代方案）是否写入长期文档，写在哪、写多长。来源：`DECISIONS.md:5-51`（逐条见报告 §3）；现状 14 条已成 docs 契约、16 条部分、17 条只由代码常量与节点 tooltip 承载。**待回答**：落点为 `docs/domains/siril.md` 参数节、独立决策页，还是只留归档并在 `docs/domains/siril.md` 回链？
- **C2（候选、待决定）**：126 条命令的产品归并结论与「暂不公开」18 条清单是否写入长期文档。来源：`COMMANDS.md:5-130`；现状 docs 只有六阶段分组（`docs/domains/siril.md:7-22`）与 66 节点视图（`docs/domains/node-list.md`），无命令→业务映射，也无「未公开命令」清单。**待回答**：是否新增命令映射段？放在 `docs/domains/siril.md` 还是 `docs/integrations/siril.md`？
- **C3（候选、待决定）**：命令表口径按历史 126 条、现行 201 条，还是两者并列。来源：`COMMANDS.md:1-3`、`TEST.md:137`、`extension/siril/commands.py`（201 条）；75 条不在归档表内，其中 21 条对应当前节点命令。**待回答**：迁移表是「历史结论」还是「现行全量口径」？
- **C4（候选、待决定）**：`-loadpsf` 核尺寸风险是否入 docs。来源 `DEV.md:153`、`TEST.md:154`、`DECISIONS.md:24`（第 20 条）；docs 中 `loadpsf` 命中 0 次。**待回答**：写入 `docs/integrations/siril.md`（与求解器限制同页）还是仅在节点说明中保留？
- **C5（候选、待决定）**：Windows 本地 Astrometry.net 的拒绝理由是否需要正文。来源 `PRD.md:91`、`DEV.md:128,132`、`TEST.md:98`；docs 只有「受限并明确报错」（`docs/product/extension/overview.md:61`），无「共享 Bash 脚本与路径展开风险」正文。**待回答**：理由写入 `docs/integrations/siril.md`，或保留现状（仅结论）？
- **C6（候选、待决定）**：CFA 非零 Bayer 偏移拒绝与奇数行/列丢弃是否补入 docs。来源 `DECISIONS.md:49`（第 45 条）、`DEV.md:3-6`；【码】`extension/siril/nodes/split_cfa.py:12-15,25`、`merge_cfa.py:33`；`docs/domains/workflow.md:30` 已写身份协议但未提这两条。**待回答**：放在 `docs/domains/workflow.md:30` 同段，还是 `docs/domains/siril.md` 新增 CFA 段？
- **C7（候选、待决定）**：25 个废弃分类键（`locales/{zh,en}/main.json` 各 25 个既不由当前 `GROUPS` 产出、也不被公用节点使用，含无引用的 `examples`）是否清理。来源：报告 §5.3 G1；【码】`scripts/siril_locales.py:37-38` 只硬编码移除 3 个旧键。**待回答**：本轮是否改生成器清理，还是留待专门的前端/资源清理任务？
- **C8（候选、待决定）**：公用节点中文资源的人工维护是否需要校验。来源：报告 §5.3 G2、G3；【码】`scripts/siril_locales.py:22` 原样保留非 `AstroPhotoSiril*` 键；【测】`tests/nodes/test_registration.py:15-18,172` 不校验输入名与输入 tooltip。**待回答**：是否加输入侧双语断言，或以文档说明「公用节点手工维护」？
- **C9（候选、待决定）**：来源目录的归档判定与 docs 13 条行锚的处理。来源：`docs/product/extension/overview.md:51-62`；报告 §7 给出 13/13 可迁移目标。**待回答**：整体判 `completed` 还是 `paused`；13 条链接重指 docs 后，「依据」列是否改指实现与测试（这会改变该表语义，属内容决定）？

## 方案与决策

- 本 Feature 只承接**知识落点与验收**，不重做节点或命令实现：R1–R3 的行为已在 `extension/siril/` 与 `locales/` 中，取舍依据在归档。
- 来源归档文件**保留原样**：13 条 docs 行锚未处理、`DECISIONS.md`/`COMMANDS.md` 无替代载体、`TEST.md` 是唯一验收证据，因此不删、不移、不建 archive 归档。
- 状态区分：C1–C9 一律「候选、待决定」。归档里「A 采用 / B 替代」的写法是**当时的选择记录**，不自动成为现行设计；与代码冲突时以代码与现行 docs 为准，冲突处已在报告 §3 标出「部分」。
- 已验证与未验证分开记录：`scripts.siril_locales --check` 已执行（退出码 0）；`tests/packaging/test_document_navigation.py` 已运行（3 passed / 1 failed，失败项指向其他 lane 的并发报告，不是本 Feature 文件）；`tests/nodes`、`ruff`、`pnpm`、真实宿主 8188 均**未执行**。
- 待确定：C1–C9 的取舍需要用户回答；未回答前不修改 docs、代码、前端、测试或归档。

## 验收场景

### S1：参数取舍可追溯（关联 R1、C1）
- 前置条件：47 条取舍已逐条给出代码承载位置。
- 操作与输入：从任一取舍（如紫边初值 0.14）出发，按记录定位到代码常量与用户可见说明。
- 预期结果：能给出唯一确定的位置（`extension/siril/nodes/purple_reduction.py:14` 与中文 tooltip `:28`），并明确指出 docs 是否承载。
- 当前验证：**未执行**（本轮只做了静态核对；没有在真实节点界面确认 tooltip 显示）。

### S2：命令归并可核对（关联 R2、C2、C3）
- 前置条件：126 条命令清单与现行命令表可读。
- 操作与输入：抽查任一命令（如 `seqrl`、`bgnoise`、`find_cosme_cfa`），在命令表、节点注册表和 docs 三处查证。
- 预期结果：命令存在于 `commands.py` 的 201 条表、能归到唯一节点、docs 侧有或明确没有对应行；口径差异（126 vs 201）被如实说明。
- 当前验证：**未执行**（脚本比对已做，但未运行 `pytest`，也未在真实宿主核对节点目录）。

### S3：双语资源一致（关联 R1）
- 前置条件：本地 `.venv` 可用。
- 操作与输入：执行 `.venv/Scripts/python.exe -m scripts.siril_locales --check`。
- 预期结果：退出码 0；如资源与注册表不一致则失败并提示刷新命令。
- 当前验证：**未执行测试套件**。该检查命令本身已运行且退出码 0（2026-12-06），但 `pytest tests/nodes tests/packaging` 未运行。

### S4：真实宿主双语（关联 R1、R2，来源 `TEST.md:54-63,67,70-72`）
- 前置条件：本地宿主运行在 8188，节点目录可加载。
- 操作与输入：切换中英文，检查目录描述、端口名、输出悬停、动态汇集端口、禁用控件提示、执行失败通知、裁剪画布与大图。
- 预期结果：每处显示当前语言且换行正常；连线与实际提交值保持不变。
- 当前验证：**未执行**（需用户界面确认；Agent 未打开真实宿主）。

### S5：来源目录引用的可迁移性（关联 C9）
- 前置条件：`docs/product/extension/overview.md:51-62` 可读。
- 操作与输入：按报告 §7 的映射把 13 条 `#L<n>` 分别替换为 docs heading 锚。
- 预期结果：13 条全部可指向已存在的 docs 段；`tests/packaging/test_document_navigation.py` 通过。
- 当前验证：**部分执行**。13/13 映射已静态复算；`tests/packaging/test_document_navigation.py` 已运行，本 lane 两个文件链接错误 0；未修改任何文件，因此迁移本身未验证。

### S6：参数说明含适用场景与依赖（关联 R1、R3）
- 前置条件：节点已注册，能看到参数悬停说明。
- 操作与输入：悬停自动拉伸的阴影裁剪、目标背景、RGB 联动，以及旋转的角度、插画布、插值、范围限制等参数。
- 预期结果：中英文提示都说明适用场景、参数变化的典型影响，以及与其他选项的依赖关系（例如范围限制仅对部分插值有效、联动仅在 RGB 图像有意义）；不新增独立帮助面板。
- 当前验证：**未执行**（本轮未启动宿主、未运行前端测试）。静态依据：`extension/siril/nodes/autostretch.py:11-13,18-20` 的提示写了「暗弱细节丢失时减小数值」等影响句与「单色图像忽略此开关」依赖句；`extension/siril/nodes/rotate.py:48-58` 的插值与范围限制提示写了相互依赖；`tests/nodes/test_registration.py` 断言双语资源与 Schema 一致，但不断言提示语义。
- 未覆盖：真实宿主中悬停换行与禁用态提示；提示语义是否覆盖全部 66 个节点的参数。

### S7：业务节点双语完整（关联 R1）
- 前置条件：宿主已加载扩展，界面可切换中英文。
- 操作与输入：切换中英文，查看描述、端口提示、选项显示、参数说明与执行反馈。
- 预期结果：上述五类文案都随语言切换且语义一致；端口键与实际提交值不变。
- 当前验证：**未执行**（本轮未启动宿主）。静态依据：`scripts/siril_locales.py` 生成 `locales/zh/nodeDefs.json`，`tests/nodes/test_registration.py:136-146,168-176` 断言 `sync(check=True)` 成立、翻译键集合与注册节点一致、输入输出键与 Schema 对齐；`locales/zh/nodeDefs.json` 现为 133,902 字节。
- 未覆盖：执行反馈文案（失败通知）是否每个节点都有双语；真实宿主的显示效果（另见本 Feature 的 S4）。

### S8：动态端口键按当前语言显示（关联 R1）
- 前置条件：汇集节点已展开自动增长端口，或恢复含动态端口的工作流。
- 操作与输入：新增若干端口、保存重开、切换语言，观察端口显示名与悬停。
- 预期结果：端口显示名随语言变化；端口键（`file`/`folder` 前缀加序号）与提交值保持稳定，不因语言变化重排或断开连线。
- 当前验证：**未执行**（本轮未启动宿主）。静态依据：`nodes/scientific.py:77-80` 使用 `io.Autogrow.TemplatePrefix` 的 `prefix="file"`/`"folder"` 与模板显示名；`locales/zh/nodeDefs.json` 只翻译组名 `files`/`folders`；`tests/nodes/test_registration.py` 断言翻译键是 Schema 输入键的子集，因此动态实例名不依赖翻译键。
- 未覆盖：真实宿主动态实例的显示名来源与切换语言后的连线保持。

### S9：L11 场景登记并入（SC-L11-01…20）

本节并入第五阶段 L11 场景登记的 20 条，逐条给出前置、操作、预期与当前验证；S1–S8 的既有判定不变，实测数字凡来自第五阶段 L11 调查记录的均注明来源、本轮未重跑。

- S9-1 中文节点资源与注册表一致（SC-L11-01）：前置 `locales/zh/nodeDefs.json` 与节点注册表可读；操作运行 `python -m scripts.siril_locales --check`；预期退出码 0，键集为 66 个 Siril 节点加 5 个公用节点并与注册表逐键相等；当前验证未重跑，静态依据 `scripts/siril_locales.py:12-45`（`expected = {**other, **nodes}`），第五阶段记录该命令退出码 0。
- S9-2 分类标签资源与分组一致（SC-L11-02）：前置 `locales/{en,zh}/main.json` 与 `GROUPS` 可读；操作用同一 `--check` 比对分类标签；预期 37 个分组键的中英标签与 `GROUPS` 逐一相等；当前验证未重跑，静态依据 `scripts/siril_locales.py:18-45`（按 `GROUPS` 生成 `nodeCategories` 并比对）。
- S9-3 描述与输出悬停双语（SC-L11-03）：前置 71 个节点已注册；操作运行 `pytest tests/nodes/test_registration.py`；预期每个业务节点的英文描述非空且中文描述非空，每个输出两端 tooltip 都非空；当前验证未重跑，静态依据 `tests/nodes/test_registration.py:8-19`。
- S9-4 输入端口名与悬停覆盖（SC-L11-04）：前置 66 个业务节点的 Schema 与 `nodeDefs.json` 可读；操作比对全部输入条目；预期每个可显示输入都有中文名，中文悬停缺口与英文侧一致；当前验证无输入侧断言可跑，第五阶段 L11 统计为 381 个可显示输入有中文名、372 个有中文悬停、9 个缺口，本轮未复核该计数。
- S9-5 真实宿主切中英文目录（SC-L11-05）：前置 8188 宿主运行并加载扩展；操作切换界面语言查看节点目录；预期目录描述、静态端口名与输出悬停显示当前语言，连线与实际提交值不变；当前验证未执行（本 Feature 未启动真实宿主），静态依据 `locales/zh/nodeDefs.json` 与 `locales/en/main.json`。
- S9-6 汇集文件动态端口中英（SC-L11-06）：前置 工作流含汇集、提取或收集结果节点；操作新增端口或重开工作流；预期新端口显示名与悬停为当前语言，已有连线保留；当前验证未执行（需真实宿主），静态依据 `frontend/src/host/fitsSource.tsx` 与 `frontend/src/i18n/nodeDefinitions.ts:18-27`。
- S9-7 画布与大图选项中英（SC-L11-07）：前置 节点预览或大图已打开；操作切换语言查看选项、参数说明与禁用控件提示；预期两处文案同语言，禁用原因可读；当前验证未执行（需真实宿主），静态依据 `extension/siril/frontend/` 与 `frontend/src/features/nodes/preview/Inspector.tsx`。
- S9-8 多行参数提示换行（SC-L11-08）：前置 堆叠、翻转、旋转、像素合并、配准与自动拉伸节点已加载；操作悬停多行参数说明；预期文本完整换行、不截断、不溢出；当前验证未执行（需真实宿主悬停），静态依据各节点 `tooltip` 中的多行字符串（如 `extension/siril/nodes/rotate.py`）。
- S9-9 执行失败通知当前语言（SC-L11-09）：前置 节点执行失败；操作触发失败并观察宿主通知；预期失败通知与简短摘要为当前语言，原始日志不进入首屏；当前验证未执行（需真实宿主），静态依据 `docs/domains/siril.md` 的执行反馈条目与 `extension/siril/processing.py` 的失败分类。
- S9-10 六阶段分类真实显示（SC-L11-10）：前置 8188 宿主节点目录可浏览；操作展开 AstroPhoto/Siril 六阶段；预期 29 组分类按阶段与数字前缀显示，中英切换一致；当前验证仅分类计数断言有记录，真实显示未执行；静态依据 `extension/siril/command_presentation.py` 与 `tests/nodes/test_registration.py:191`。
- S9-11 废弃分类键清理（SC-L11-12）：前置 两个 `main.json` 各含 63 个 `nodeCategories` 键；操作清理既不由 `GROUPS` 产出也不被公用节点使用的 25 键；预期只保留 37 个分组键加 `Common Nodes`；当前验证未执行（无门禁），静态依据 `scripts/siril_locales.py:22`（原样保留非 Siril 键）与 `:37-38`（只移除 3 个旧键）；是否本轮清理仍待决定。
- S9-12 公用节点中文门禁（SC-L11-13）：前置 5 个公用节点条目人工维护；操作新增或改名公用节点；预期漏配中文时门禁失败而不是静默回退英文；当前验证未执行（无该断言），静态依据 `scripts/siril_locales.py:22` 与 `locales/zh/nodeDefs.json`；是否加门禁仍待决定。
- S9-13 未公开命令清单可查（SC-L11-14）：前置 18 条「暂不公开/不公开」命令；操作在长期位置查其去留与理由；预期每条有理由、状态与后续入口；当前验证未执行，静态依据 `docs/domains/siril.md` 只列 7 条候选，`histo`、`setcompress`、`catsearch`、`conesearch`、`trixel` 在仓库内无载体；落点仍待决定。
- S9-14 命令到节点映射口径（SC-L11-15）：前置 现行 `COMMANDS` 201 条、注册节点 66 个；操作抽查任一命令归到唯一节点；预期映射可查，历史 126 条与现行 201 条的口径差异有说明；当前验证未执行映射查询，静态依据 `extension/siril/commands.py`、`extension/siril/registry.py`；映射落在哪一页仍待决定。
- S9-15 会话诊断命令不暴露（SC-L11-16）：前置 66 节点注册表与 16 条会话/诊断命令；操作核对注册表节点集合；预期节点集合恰为业务节点，不含会话与诊断命令；当前验证未重跑，静态依据 `tests/nodes/test_registration.py` 的精确集合断言与 `extension/siril/session.py`。
- S9-16 受控脚本命令边界（SC-L11-17）：前置 `pyscript` 只允许白名单绝对路径；操作传入清单外或相对路径；预期报 `SIRIL_SCRIPT_NOT_CONFIGURED` 且不执行任意脚本；当前验证未执行（`grep SIRIL_SCRIPT_NOT_CONFIGURED tests` 无命中），静态依据 `extension/siril/session.py` 与 `docs/integrations/siril.md`。
- S9-17 互斥输入端口中英状态（SC-L11-18）：前置 校准或坏像素修复节点已连线；操作只连文件或只连文件夹；预期另一组输入与输出标为不可用、提示为当前语言、端口与连线保留；当前验证未执行（需真实宿主），静态依据 `extension/siril/nodes/calibration.py:74-76` 的「二选一」提示与 `bad_pixels.py` 的同款端口定义。
- S9-18 后端拒绝双输入或无输入（SC-L11-19）：前置 坏像素修复或校准节点已注册；操作执行时两个来源都不连或都连；预期抛「Connect exactly one」类参数错误，不执行也不发布；当前验证未重跑，静态依据 `extension/siril/nodes/bad_pixels.py:132`、`calibration.py:177` 与 `tests/nodes/test_registration.py:21` 的路由用例。
- S9-19 单张批量开发指引（SC-L11-20）：前置 `.agents/skills/node-develop/` 可读；操作按指引设计双输入节点；预期能定位坏像素修复实例、互斥规则与双语核对清单；当前验证未重跑文档导航用例，静态依据 `.agents/skills/node-develop/` 下的规则页与参考页。
- S9-20 命令分类实现一致（SC-L11-33）：前置 66 个业务命令与 `GROUPS` 可读；操作生成节点分类并比对计数；预期各阶段分组命令数与 `command_presentation.py` 一致；当前验证未重跑，静态依据 `extension/siril/command_presentation.py` 与 `tests/nodes/test_registration.py:191` 的 Counter 断言。

## 影响文件

- 2026-12-06｜移动｜`archive/2026-11-29-01-node-localization-follow-up/COMMANDS.md`、`DECISIONS.md` → `evidence/`｜126 条命令归类与 47 条取舍的唯一载体，本 Feature 为其所有者（主 Agent 执行）。

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-12-06_节点双语与命令面/log.md`｜按 feature-lifespan 六章节建立活动 Feature，承接未接管事项与验收场景。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-node-locale.md`｜本 lane 的调查报告（来源台账、47 条与 126 条归类、双语统计、docs 落点、13 条链接映射、删除结论）。
- 未改动：`docs/**`、`AGENTS.md`、`astrophoto/**`、`extension/**`、`nodes/**`、`locales/**`、`frontend/**`、`tests/**`、`.agents/features/archive/**` 及其他 lane 文件；未删除或移动任何文件；未执行 git 操作。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：按第四阶段调查结果建立本 Feature。来源归档 `.agents/features/archive/2026-11-29-01-node-localization-follow-up/`（5 篇 612 行）——R1–R3 已实现但真实宿主验收未完成，R14 的 47 条取舍与 126 条命令结论缺乏长期落点。
- 2026-12-06：复核更正第二轮的「47 条无一进入 docs」：现有 14 条已成 docs 现行契约、16 条部分、17 条只由代码常量与节点 tooltip 承载；取值检索结论（docs 无 `0.14`/`0.92`/`0.0003`/`loadpsf`）仍成立。
- 2026-12-06：双语静态统计——Siril 66 节点、381 个可显示输入（中文名 381、中文 tooltip 372）、115 个输出（中文名与 tooltip 各 115）、公用节点 7 输入/6 输出全部有中文；缺口是 25 个废弃分类键与生成器只覆盖 Siril 注册表。
- 2026-12-06：确认 13 条入链全部指向 `PRD.md` 标题行锚，均有已存在的 docs 稳定目标（13/13），但「依据」列语义需要用户决定是否改指实现与测试。
- 2026-12-06：**未获准开发**。C1–C9 均为「候选、待决定」；本轮没有修改 docs、代码、前端、测试或归档。验证实跑：`scripts.siril_locales --check` 退出码 0；`tests/packaging/test_document_navigation.py` 3 passed / 1 failed（失败项在其他 lane 的 `report-04-closeout-equipment-arch.md`，未修他人文件）；`tests/nodes`、`ruff`、`pnpm` 与真实宿主验收未执行。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-12-06_节点双语与命令面` → `completed/feature/2026-12-06_节点双语与命令面`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：来源是历史归档 `.agents/features/archive/2026-11-29-01-node-localization-follow-up/` 在第四阶段调查中的未接管部分。
- 已完成与证据：本文件记录逐文件通读、47 条与 126 条逐条取证、双语静态统计与 13 条入链核查。
- 未完成与遗留：命令面与候选预览的统一未接管部分仍未实施
- 未执行验证：未运行前端测试与宿主
- 承接：与 `paused` 收口的 `2026-12-06_节点声明接入统一翻译生成与候选预览` 同方向
