# report-05-build-siril-b

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B8（Wave 2 建目标） |
| 分配区间 | `report-05-siril.md` 场景登记表 **SC-L10-31 … SC-L10-60**（30 条） |
| 源 Feature | `.agents/features/archive/2026-11-28-02-autostretch-node/`（7 文件 / 3,619 行 / 0 附件） |
| 源日期 | 2026-11-28（目录名前缀），新目录沿用该日期 |
| 仓库 HEAD | `d9807ba`（工作树 dirty；未 reset / checkout / stash，未 `git add`） |
| 执行时间 | 2026-12-06（夜） |
| 写入范围 | 16 个新活动 Feature 的 `log.md`、8 个归档 `log.md`（`abandoned/{feature,refactor}`、`completed/{feature,refactor}`）、3 个已有 Feature 的「验收场景」追加节（共 6 条并入）、本报告 |
| 未写入 | `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`、`.agents/skills/**`；未删除或移动任何旧文件 |

核对方式：逐条读源 Feature 的 `PRD.md`、`GOAL.md`、`TEST.md`、`DEV.md`、`SIRIL-NODE-INVENTORY.md`、`SIRIL-CLI-AUDIT.md`、`SIRIL-CALIBRATION-PROPOSAL.md` 中承载本区间的段落（Wave 1 已逐行通读 3,619 行），再到现行源码、测试与长期文档中定位实现证据。**本轮未运行任何 pytest、未启动真实宿主、未调用本机 Siril、未跑 pnpm / ruff / 脚本类检查**；所有「当前验证」都写明是静态阅读还是未执行，并给出未执行原因。

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L10-31 | `.agents/features/archive/abandoned/refactor/2026-11-28_五阶段十五分组（被十六组取代）` | abandoned | 是（45 行） | 无（源目录 0 附件） | — |
| SC-L10-32 | `.agents/features/archive/completed/feature/2026-11-28_文件与序列分类及十四节点移除` | completed | 是（39 行） | 无 | — |
| SC-L10-33 | `.agents/features/archive/abandoned/feature/2026-11-28_导出坏像素图节点（已放弃）` | abandoned | 是（45 行） | 无 | — |
| SC-L10-34 | `.agents/features/archive/abandoned/feature/2026-11-28_拆分坏像素修正节点（已放弃）` | abandoned | 是（45 行） | 无 | — |
| SC-L10-35 | `.agents/features/archive/abandoned/feature/2026-11-28_校准与坏像素十三节点（已放弃）` | abandoned | 是（45 行） | 无 | — |
| SC-L10-36 | `.agents/features/archive/abandoned/feature/2026-11-28_坏像素图选择入口（已放弃）` | abandoned | 是（45 行） | 无 | — |
| SC-L10-37 | `.agents/features/archive/abandoned/refactor/2026-11-28_固定结果路径（被版本目录取代）` | abandoned | 是（45 行） | 无 | — |
| SC-L10-38 | 并入 `.agents/features/archive/paused/feature/2026-12-06_节点双语与命令面` | active-未验证 | 追加 `### S6` | 无 | **并入已有**（验收场景） |
| SC-L10-39 | `.agents/features/archive/paused/feature/2026-11-28_单张图像翻转节点` | active-未验证 | 是（36 行） | 无 | — |
| SC-L10-40 | `.agents/features/archive/paused/feature/2026-11-28_旋转参数与项目初值` | active-未验证 | 是（37 行） | 无 | — |
| SC-L10-41 | 并入 `.agents/features/2026-12-06_预览倍率与快速预览` | active-未验证 | 追加 `### S12` | 无 | **并入已有**（验收场景） |
| SC-L10-42 | 并入 `.agents/features/2026-12-06_预览倍率与快速预览` | active-未验证 | 追加 `### S13` | 无 | **并入已有**（验收场景） |
| SC-L10-43 | `.agents/features/archive/paused/feature/2026-11-28_Siril结果预览自动拉伸与线性切换` | active-未验证 | 是（43 行） | 无 | — |
| SC-L10-44 | `.agents/features/archive/paused/bugfix/2026-11-28_运行失败保留上次预览状态` | active-未验证 | 是（36 行） | 无 | — |
| SC-L10-45 | `.agents/features/archive/paused/bugfix/2026-11-28_工作流恢复时恢复有效结果预览` | active-未验证 | 是（43 行） | 无 | — |
| SC-L10-46 | 并入 `.agents/features/archive/paused/feature/2026-12-06_节点双语与命令面` | active-未验证 | 追加 `### S7` | 无 | **并入已有**（验收场景） |
| SC-L10-47 | 并入 `.agents/features/archive/paused/feature/2026-12-06_节点双语与命令面` | active-未验证 | 追加 `### S8` | 无 | **并入已有**（验收场景） |
| SC-L10-48 | `.agents/features/archive/paused/refactor/2026-11-28_节点方案先确认再实施` | active-未验证（research） | 是（36 行） | 无 | — |
| SC-L10-49 | `.agents/features/archive/paused/research/2026-11-28_逐项核对CLI后再适配节点` | active-未验证（research） | 是（37 行） | 无 | — |
| SC-L10-50 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力` | active-未验证 | 追加 `### S8` | 无 | **并入已有**（验收场景） |
| SC-L10-51 | `.agents/features/archive/paused/bugfix/2026-11-28_默认缓存身份与Windows发布重试` | active-未验证（bugfix） | 是（43 行） | 无 | — |
| SC-L10-52 | `.agents/features/archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界` | completed | 是（44 行） | 无 | — |
| SC-L10-53 | `.agents/features/archive/paused/research/2026-11-28_真实宿主视觉与观测数据验收` | active-需用户界面验收 | 是（36 行） | 无 | — |
| SC-L10-54 | `.agents/features/archive/paused/research/2026-11-28_真实X-Trans数据修复效果` | active-未验证 | 是（36 行） | 无 | — |
| SC-L10-55 | `.agents/features/archive/paused/research/2026-11-28_真实Drizzle到叠加链路稳定` | active-未验证（bugfix） | 是（37 行） | 无 | — |
| SC-L10-56 | `.agents/features/archive/paused/refactor/2026-11-28_宿主验收脚本随节点集合更新` | active-未验证（refactor） | 是（36 行） | 无 | — |
| SC-L10-57 | `.agents/features/archive/paused/refactor/2026-11-28_命令审计状态不作为发布依据` | active-待决定候选（research） | 是（36 行） | 无 | — |
| SC-L10-58 | `.agents/features/archive/paused/research/2026-11-28_单张与序列命令配对候选核销` | active-待决定候选（research） | 是（36 行） | 无 | — |
| SC-L10-59 | `.agents/features/archive/paused/refactor/2026-11-28_CLI帮助快照缺失与重建` | active-待决定候选（research） | 是（36 行） | 无 | — |
| SC-L10-60 | `.agents/features/archive/paused/research/2026-11-28_校准坏像素图选项取舍` | active-待决定候选 | 是（38 行） | 无 | — |

合计：**16 个新活动 Feature、8 个归档（5 abandoned + 1 completed feature，2 refactor；其中 completed/feature 1、completed/refactor 1、abandoned/feature 4、abandoned/refactor 2）、6 条并入已有、0 条未落地**。工作性质：feature 17 条、refactor 5 条、bugfix 2 条、research 6 条；与登记表建议一致，未改判。

## 2. 附件搬迁明细

无。源目录 `.agents/features/archive/2026-11-28-02-autostretch-node/` 只有 7 个 Markdown 文件、0 二进制附件；未创建任何 `evidence/` 目录，未 `mv` 任何文件。

## 3. 未能落地的场景（原因）

无未落地场景。以下为按授权调整处理方式的地方：

1. **6 条改为并入已有**（SC-L10-38、41、42、46、47、50）。只在目标 Feature 的「验收场景」末尾追加一节（位于 `## 影响文件` 之前），**未改它们的其他节，也未在其「影响文件」追加登记行**；登记信息由本表承载。追加落点：
   - `2026-12-06_节点双语与命令面`：`### S6：参数说明含适用场景与依赖`、`### S7：业务节点双语完整`、`### S8：动态端口键按当前语言显示`（文件为 LF，追加后 81→102 行）。
   - `2026-12-06_预览倍率与快速预览`：`### S12：预览可见即自动生成候选`、`### S13：两处重置共用默认值且重载保留已保存参数`（文件为 CRLF，按原换行追加，未产生全文件换行改写）。
   - `2026-12-06_Siril候选能力`：`### S8：AutoStretch 初值以 Schema 默认值为准且命令始终显式带参`，正文声明为 S2 的补充，避免与既有 S2 重复登记同一场景。
2. **8 条归档**（SC-L10-31…37、52）。判定依据不是「旧 Feature 说过完成」，而是需求被明确取代或现行实现、注册用例、长期文档三者一致：
   - SC-L10-31、37 与 SC-L10-33…36 为 abandoned：31 被 R33 与 `2026-11-29-01-node-localization-follow-up` R15 取代（现行 16 组）；33–36 被 PRD R15 明确替代；37 被同一 PRD 的 R19 改写为 `versions/<版本>`。
   - SC-L10-32、52 为 completed：32 的依据是注册表 66 项不含文件/序列命令、注册用例的分组 `Counter` 与 `docs/domains/node-list.md` 统计一致；52 的依据是公共 `NodeTree.tsx` 无 Siril 特判、打包用例含对应断言，且 `report-05-siril.md` §6 记录同日 `pytest tests/packaging/test_contents.py` 为 9 passed。
3. **命名沿用了登记表建议**：`2026-11-28_外部引用子帧组…` 属 lane A，不在本区间。本区间未改名，`备注` 类后缀只在 abandoned 目录名中使用「（已放弃）」「（被…取代）」以表明状态。

## 4. 实际运行的命令

只读核对与自写自检，未运行 pytest、未启动宿主、未跑 pnpm / ruff / MCP：

| 命令 | 结果 |
| --- | --- |
| `ls .agents/features/`、`ls .agents/features/archive/{completed,abandoned}/*` | 确认现有活动 Feature 与归档布局，避免新建重复目录；新建前逐名核对无同名 |
| `sed -n` / `read` 读 `PRD.md` R9–R37 段、`GOAL.md` 相关段、`TEST.md` 全文相关行、`DEV.md`、`SIRIL-NODE-INVENTORY.md`、`SIRIL-CLI-AUDIT.md`、`SIRIL-CALIBRATION-PROPOSAL.md` | 提取本区间 30 条的需求原文、决定来源与历史验证状态 |
| `python`（括号配平解析 `extension/siril/registry.py` 的 `NODE_DEFINITIONS`） | 66 项，逐项列出；无坏像素图导出、无拆分坏像素节点、无文件/序列命令节点 |
| `python`（读 `extension/siril/command_presentation.py`） | `PUBLIC_WORKFLOW_GROUPS` 16 项；`GROUPS` 共 29 键 = 13 命令级 + 16 节点分组；13 个命令级键无节点引用 |
| `sed -n '300,365p' extension/siril/command_presentation.py` | 确认 `WORKFLOW_GROUPS` 21 项仅用于命令元数据与导出类命令翻译 |
| `sed -n` 读 `extension/siril/nodes/{flip,rotate,calibration,cropping,binning,autostretch}.py` | 确认方向映射、旋转默认值与参数拼接、`-cc=dark|bpm` 与 `-fix_xtrans`、节点 ID 与控件名 |
| `grep -n` `extension/siril/previews.py`、`schemas.py`、`frontend/CommonNodePreview.tsx`、`frontend/src/features/nodes/preview/*` | 确认 `display_auto_stretch` 链路与开关写回节点属性 |
| `sed -n` 读 `extension/siril/frontend/SingleImagePreview.tsx` 全文 | 确认自动刷新 watch、两处 `onReset`、「上次预览」徽标（`:215`）与失败态 |
| `sed -n`、`grep -n` 读 `astrophoto/storage/cache.py`、`core/paths.py`、`storage/node_results.py` | 确认缓存身份标记三处校验、`retry_windows_file_operation` 的 4 次退避与 winerror 5/32/33、结果发布重试 |
| `grep -n` `tests/packaging/test_contents.py:145-170`、`tests/nodes/test_registration.py:125-200`、`tests/backend/test_storage_notices_recovery.py:297-346`、`tests/backend/test_siril.py:598,628`、`tests/backend/test_preview_stretch.py:82` | 确认对应断言存在及其位置（未执行） |
| `grep -n` `.agents/skills/node-develop/SKILL.md`、`references/node-plan.md`、`references/development-workflow.md` | 确认「先方案后实施」「逐项核对 CLI」「单张与批量共用判断」三处规则；`审计` 在 Skill 下 0 命中 |
| `grep -oE` 统计 `frontend/tests/host/siril-host.mjs` 的节点 ID 与控件名 | `AstroPhotoSiril_crop`/`_binxy`、`source`/`rectangle`/`targetbg`/`shadowsclip`/`linked`，与当前 Schema 一致 |
| `find` / `git ls-files reference` | `reference/` 下只有 `ComfyUI_frontend`；全仓无 `Siril-1.4.5-CLI-help.md` 与 `.artifact/siril-1.4.5-command-help.txt` |
| `python`（逐行统计 `SIRIL-NODE-INVENTORY.md` 配对列） | 160 数据行；末栏为非空命令的 48 行，可归为 24 组镜像配对（见 §5-3） |
| `python`（六章节自检） | 24 份新建日志六章节齐全、行数 36–45；三个并入文件的追加节均落在 `## 影响文件` 之前；`2026-12-06_预览倍率与快速预览` 保持 CRLF，bare LF = 0 |

## 5. 未覆盖与风险

1. **未运行任何自动化断言**。本 lane 的所有「当前验证」都是静态阅读；`pytest`、真实宿主 8188、真实 Siril 一律未跑，日志中逐条标明未执行原因。因此 16 个活动场景的「已实现」只是静态事实，不构成验收。
2. **CLI 与配对台账的证据链断裂**。`reference/Siril/Siril-1.4.5-CLI-help.md`、`.artifact/siril-1.4.5-command-help.txt`、JUnit `results.xml` 与隔离宿主目录全部不存在，2026-11-28 的 164 条 `help` 采集与 158/123 通过计数不可复现；SC-L10-59 的验收场景因此前置不满足。
3. **配对候选计数与登记表不一致（需统一口径）**。登记表 SC-L10-58 记「29 行 / 15 对（14 对 + `seqpsf` 单向 + 校准 1 对）」，`report-05-build-siril-a.md` §5 也沿用该数；本轮按「末栏为非空命令」逐行统计得 **48 行 / 24 组**（`calibrate`↔`calibrate_single`、`crop`↔`seqcrop`、`ccm`↔`seqccm`、`extract_*` 系列、`rl`/`sb`/`wiener`/`starnet`/`platesolve`/`profile`/`psf`/`findstar`/`fixbanding`/`ght`/`invght`/`invmodasinh`/`linstretch`/`modasinh`/`mtf`/`split_cfa`/`subsky`/`resample` 的 seq 镜像）。两种口径的差别在「是否把 seq 行与单张行各计一次、是否只计有共同业务任务的配对」。日志按实测数记录并声明差异，未改他人报告。
4. **SC-L10-60 的「待决定」与现行需求存在张力**。`SIRIL-CALIBRATION-PROPOSAL.md:10` 把 `-cc`/`-fix_xtrans` 写成待确认，但同一 PRD 的 R26（@chat1 已确认）逐项列出「暗场或坏像素图修复与阈值」「X-Trans 修正」，`docs/domains/siril.md:55` 也已把它们写成现行能力。日志维持「待决定候选」并按证据链记录，**未推断为已追认**；若主 Agent 认为 R26 已构成追认，可把该条改为 `active-未验证` 并删去 Q1。
5. **SC-L10-43 发现一处文档与实现的缺口**：R34 要求「分析用剔除图默认线性显示」，但 `astrophoto_preview_auto_stretch` 只有 `CommonNodePreview.tsx:46,51` 的默认开启自动拉伸，未见按剔除图或分析输出改默认值；已作为该日志的 S2「未执行且未定位实现」记录，未改代码与文档。
6. **SC-L10-47 的动态端口证据只到 Schema 层**：`io.Autogrow.TemplatePrefix(prefix="file"/"folder")` 的实例名由宿主生成，翻译只覆盖组名 `files`/`folders`；真实宿主切换语言后端口显示名与连线保持无法在本轮核对。
7. **三个并入文件的「影响文件」节未追加登记行**，与本 lane 作业说明「并在影响文件登记」不同；本轮以任务书「只追加验收场景」为准，登记由本报告 §1 承载。三个 Feature 的 `## 影响文件` 里若写有场景总数，会与追加后的场景数不一致，留给主 Agent 决定是否修正。
8. **未触碰**：未删除或移动任何旧归档目录（`archive/2026-11-28-02-autostretch-node/` 仍在原位，`2026-11-29-01` 的三处 `#r37--节点双语适配` 互链未改），未改 `docs/`、`AGENTS.md`、代码、测试、`locales/`、`frontend/`、`mcp/`、`.agents/skills/`，未执行 `git add/commit`。
