# report-04：素材、设备与拍摄组合 lane（阶段四）

| 项 | 值 |
| --- | --- |
| 日期 | 2026-12-06 |
| lane 范围 | `docs/domains/assets.md`、`docs/domains/equipment.md`、`docs/product/场景/素材设备预设与项目.md`；`.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/` 全量处置；本 lane 相关的阶段四已确认决定 |
| 依据 | `guide_prompt-phase-04.md`、`log.md`、`phase-04-decisions.md`、`report-02-a2-equipment-image.md`、`report-02-a3-asset-model.md`、`report-03-assets-equipment.md`、`.agents/skills/feature-lifespan/SKILL.md`、逐项回到现行源码与测试 |
| 本轮实际写入（仅 3 个路径） | ①本报告；②`.agents/features/archive/paused/feature/2026-12-06_拍摄组合与设备预设/log.md`（新建，目标目录此前不存在）；③`.agents/features/archive/paused/feature/2026-12-06_素材导入与设备表单/log.md`（新建，目标目录此前不存在） |
| 本轮未做 | 未修改 `docs/`、`AGENTS.md`、代码、前端、测试、其他 lane 文件；未删除或移动任何文件；未创建 `archive/` 归档；未执行 git 写操作；未运行 `pytest`/`ruff`/`pnpm`/真实宿主 |
| 结论口径 | 全部「已实现 / 一致」为源码与测试的静态阅读结果；未运行验证的结论均标注【码】或【测】（用例存在与断言内容），不写成已验收 |

## 1 范围与通读状态

### 1.1 目录实测口径

| 口径 | 实测 | 说明 |
| --- | --- | --- |
| 文件总数 | **53** | `find … -type f` |
| Markdown | **10 篇 / 1,581 行** | 8 篇主文档 + `assets/` 下 2 篇审查记录 |
| 附件 | **43** | 31 PNG、2 XML、4 JSON、4 TXT、2 SHA-256 |
| 目录体积 | 991 KB | — |

口径修正：`report-02-a3-asset-model.md` 记「54 文件 / 11 篇 Markdown」是第二轮归档时的实测（含 `assets/DEEPSEEK-full-astrophoto-1.md`）。该文件为 0 字节，已在第二阶段删除（`log.md`「影响文件」段 2026-12-06 删除条目），故本轮为 53 / 10。`report-01.md:79` 的「60 个附件」仍无法复现，43 为准。

### 1.2 Markdown 通读（本 lane 本轮全部通读）

| 文件 | 行数 | 读取 | 备注 |
| --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 46 | 全文 | 状态看板 + DEV 编号导航 |
| `01_PRD.md` | 213 | 全文 | FR-01～FR-06、AC-01～AC-14、D-01～D-10、Q-04～Q-15、三节交互要求 |
| `02_UXUI.md` | 17 | 全文 | 类型驱动导入 + 项目树交互 |
| `03_TECH.md` | 163 | 全文 | TECH-001～017、DEV-079/080/086/091 契约段 |
| `04_DEV_LOG.md` | 692 | 全文（两段连续读取） | DEV-001～DEV-111（含两个 DEV-003、`DEV-043A`） |
| `05_TEST_PLAN.md` | 261 | 全文 | TP-002 覆盖矩阵、TC-001～018、边界子场景、DEV 追踪 |
| `06_TEST_REPORT.md` | 64 | 全文 | TP-002 `INCOMPLETE`、RUN-001～003、QA-001～004、DEV-109/111 回归 |
| `07_CLOSE.md` | 7 | 全文 | 关闭决定 + 交付基线 `be64ef6a` |
| `assets/DEEPSEEK-2026-11-24-TC-018.md` | 82 | 全文 | 分页静态审查（历史快照，自标已被复审版取代） |
| `assets/DEEPSEEK-2026-11-24-TC-018-current.md` | 36 | 全文 | 分页复审 + 被审文件 SHA-256 基线 |

合计 **1,581 / 1,581 行通读（100%）**，与 `report-02-a3` 的 63% 部分阅读相比本轮补齐了 `04_DEV_LOG.md` 未读段（121-184、256-559）与 `05_TEST_PLAN.md` 未读段。

### 1.3 附件读取程度与唯一性判断

| 类别 | 数量 | 本轮读取 | 唯一性判断 |
| --- | --- | --- | --- |
| `RUN-001/*.png` | 31 | 打开 2 张查看内容（`Master-Frame-saves-the-same-image-result-model.png`、`Image-Result-saves-the-same-image-result-model.png`），其余 29 张仅核对名称与大小 | **部分唯一**。实测两张内容相同，都是 2026-11-23 版「导入素材 → 四个类型入口」列表页截图（Subframe Group / Video / Master Frame / Image Result），并不能证明文件名的断言（两入口共用图像结果模型），后者只由源码与 DEV-051 支撑。价值在于：①`06_TEST_REPORT.md:7` 以本目录为 RUN-001 取证物；②8 张以 `reference-import-*`／`UX-05-06-07-09`／`UX-14-20-23`／`UX-03-04-08` 命名的截图是**已移除的「仅登记（Reference）」导入交互的唯一图像记录**，而该能力的移除没有决定记录（见 §3 第 12 项）。 |
| `DEV-111/backend.xml`、`DEV-111/mcp.xml` | 2 | 读取 `testsuite` 头：`tests="107" skipped="2" failures="0"`、`tests="70" failures="0"` | **唯一**。`06_TEST_REPORT.md:56-60` 的「后端 105 通过 / MCP 70 通过」唯一机器可读凭据。 |
| `RUN-002/retest-scripts.json`、`RUN-003/{equipment-integration-script,pagination-script,retest-scripts}.json` | 4 | 全文（每份 ≤716 B） | **不可重建**。均为单条 `{Algorithm, Hash, Path}` 的「脚本 SHA-256」清单，绑定 `C:\Users\48008\…` 绝对路径与 `268d568` 基线；现工作树已无法复现同一字节。 |
| `RUN-001/{environment,head,worktree}.txt`、`RUN-002/head.txt` | 4 | 全文 | **不可重建**。环境（Win 10.0.26200 / Node 26.13.1 / pnpm 11.25.0 / Python 3.12.16）、HEAD `268d5682`、108 行工作树改动清单。 |
| `RUN-001/media-check-script.sha256`、`RUN-001/snapshot-before.sha256` | 2 | 头部读取（清单为「文件 → SHA-256」逐行） | **不可重建**。「源文件 SHA-256 全部保持」结论（`06_TEST_REPORT.md:11`）的唯一凭据。 |

## 2 逐文件台账

### 2.1 Markdown（10 篇）

列「处置」用词：**已提取**＝内容已被承接归档/现行 docs 承载；**部分覆盖**＝仍有只存在于源文件的信息；**取代**＝源结论已被后续决定或实现取代。

| 源路径（相对目录） | 行数 | 通读 | 关键内容（带行号） | 处置 | 目标 | 依据 |
| --- | --- | --- | --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 46 | 全文 | 状态看板；`:6` 归档状态；`:10` DEV-093 差异不阻止绑定 + DEV-042 温度不比较；`:30` 历史基线 3 条链接（指向已改名的 `2026-11-22-02-equipment-image-data-integration`，现为断链）；`:34` 12 个设备工具；`:40` DEV-109 项目引用修复；`:46` TC-018 审查说明 | 部分覆盖 | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`（当前状态/未完成事项）；DEV 编号导航仍只在此处 | 唯一保留「哪些 DEV 属于本轮」的索引；`:10` 的温度结论已被 2026-12-05 与第四阶段决定取代 |
| `01_PRD.md` | 213 | 全文 | `:19` FR-01；`:23` 素材四类与受管路径（含 `storage_mode`/`external_path` 旧模型，现行已删）；`:51` 项目组织规则（`:59-61` 「同一项目中不能在多个位置重复引用同一素材」＝已被取代）；`:87` FR-02 校准；`:107-109` AC-02/06/07；`:111-123` FR-03 存储位置；`:125` FR-06 统一导入；`:137-143` FR-04 Agent 导入；`:145-151` FR-05 合成数据；`:163-172` D-01～D-10（`:172` D-10 温度不比较＝已被取代）；`:176-187` Q-07～Q-15、Q-04～Q-06；`:189-213` 侧栏刷新/素材入口/紧凑导入表单/设备组合列表 | 部分覆盖 | 承接归档 log 的「当前需求 R1-R6 + 方案与决策 14 条」；`:176-183` 的 Q-08/09/11/12/14/15 与 AC 原文仍只在此处 | `report-02-a3` B/C 项；Q 项仍未答复（`report-03-assets-equipment.md` 未处理） |
| `02_UXUI.md` | 17 | 全文 | `:3-7` 类型驱动导入（四入口、导入页不选项目、绑定失败可重试）；`:9-17` 项目树及素材选择的现行交互（行内保存、右键、拖拽、子帧展开） | 已提取（部分） | 现行交互已由 `docs/architecture/frontend.md` 与组件实现承载；本文仅为 2026-11-24 时的界面快照 | 交互描述无独立长期价值，保留作历史 |
| `03_TECH.md` | 163 | 全文 | `:3-7` 可读受管路径（DEV-104，现行）；`:13-33` TECH-013～017；`:35-37` TECH-001 双导入链路（仅登记已废）；`:39-49` TECH-002/003/004 设备与组合（现行）；`:52-101` TECH-005～011 最终模型与持久化（`storage_mode`/`external_path`、0005～0011 迁移编号＝已被 v1 基线取代）；`:103-133` DEV-079/080/086/091 契约（工具数已过期）；`:134-163` 名称唯一性、MCP 名称操作、项目递归查询 | 部分覆盖 | 承接归档 log；DEV-110/111 的「资源类型路由」与 §134-163 仍在现行实现中 | TECH-014/017/可读路径仍是有效设计依据 |
| `04_DEV_LOG.md` | 692 | 全文 | `:235` DEV-036 温度容差 ±1（已被 `:273` DEV-042 撤销）；`:273` DEV-042；`:564-569` DEV-092 名称全库唯一；`:571-577` DEV-093 差异不阻止绑定；`:615-620` DEV-101 独立校准主帧项目引用失败登记；`:632-637` DEV-104 可读路径；`:663-677` DEV-108/109 分页；`:679-686` DEV-110；`:687-692` DEV-111 | 部分覆盖 | 承接归档 log 只摘决定；111 条 DEV 的局部验证数字、失败/回退过程仍只在此处 | 唯一的过程与回归数字来源 |
| `05_TEST_PLAN.md` | 261 | 全文 | `:5-19` 范围与执行条件；`:20-31` 需求覆盖矩阵；`:32-41` 夹具；`:42-66` TC-001～018；`:67-83` 边界子场景；`:84-101` 测试入口与修订记录（`:95-99` 待确认项：旧删除影响 token、目录被并发清空的语义）；`:101-261` 逐 DEV 追踪 | 部分覆盖 | 承接归档 log 的验收场景 S1-S10；TC 逐条输入/预期与 §95-99 待确认项仍只在此处 | 工具数基线（23/26/27）已过期，其余用例设计仍可复用 |
| `06_TEST_REPORT.md` | 64 | 全文 | `:3` `TP-002 · INCOMPLETE`；`:7-9` RUN-001～003；`:11` 去重后 111/74/56 通过；`:15-25` 逐 TC 覆盖边界；`:29-31` QA-001～003（QA-004 见 `:33`）；`:40-52` DEV-109 回归；`:54-64` DEV-111 回归 | 部分覆盖 | 承接归档 log「实际结果 8 条 + 未完成事项」；逐 TC 偏差与 QA 编号仍只在此处 | 唯一正式验收状态（`INCOMPLETE`）来源，不得写成通过 |
| `07_CLOSE.md` | 7 | 全文 | `:3` 2026-11-24 用户要求修复五项审查发现、回归、推送、归档；`:5` 排除真实 stdio/双物理盘/真实界面/Computer Use；`:7` 交付基线 `be64ef6a10a07724de5f6e852c53af223bcf2144` | 已提取 | 承接归档 log「当前状态」（含引用原文结论） | 关闭决定原文，删除会使归档判定失去一手依据 |
| `assets/DEEPSEEK-2026-11-24-TC-018.md` | 82 | 全文 | `:1` 自标「历史快照，请参看复审报告」；`:10` 模型/effort 披露；`:22-31` 被审文件 SHA-256 表；F1～F4 分页性能观察与建议；`:79-82` 边界说明 | 取代 | 复查版取代其结论；失败现象由 `04_DEV_LOG.md:663-669` 与 `06_TEST_REPORT.md` 承载 | 内容已被实现改动取代（现行目录查询先摘要后当页），但仍是历史审查链的一环 |
| `assets/DEEPSEEK-2026-11-24-TC-018-current.md` | 36 | 全文 | `:1-6` 基线 `268d5682` 与性质声明；`:9-22` 被审文件 SHA-256 表；`:24-30` 三项观察（逐页全量扫描、切片后逐项 view、候选比较早于过滤）；`:32-35` 假设与 TC-018 建议 | 部分覆盖 | 无现行等价载体 | 唯一把「审查结论 → 具体文件字节」绑定的 SHA-256 清单 |

### 2.2 附件（43 个，逐文件）

路径均省略前缀 `assets/test-runs/`。「通读」＝本轮实际读取程度。

| 源路径 | 大小 | 通读 | 内容 / 唯一性 | 处置 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `DEV-111/backend.xml` | 15.6 KB | 头部 + testsuite 属性 | 107 tests / 2 skipped / 0 failures；DEV-111 后端回归 | 保留（唯一） | `06_TEST_REPORT.md:58` |
| `DEV-111/mcp.xml` | 8.1 KB | 头部 + testsuite 属性 | 70 tests / 0 failures；进程内 MCP | 保留（唯一） | `06_TEST_REPORT.md:60` |
| `RUN-001/environment.txt` | 5 行 | 全文 | 时间戳、Windows NT 10.0.26200、Node 26.13.1、pnpm 11.25.0、Python 3.12.16 | 保留（不可重建） | `06_TEST_REPORT.md:5` |
| `RUN-001/head.txt` | 1 行 | 全文 | HEAD `268d5682db91d41da4dbfce477abaabae353b7b0` | 保留（不可重建） | 同上 |
| `RUN-001/worktree.txt` | 108 行 | 头部 5 行 | RUN-001 时工作树改动清单（`M astrophoto/api/assets.py` 等，路径此后多已重构） | 保留（不可重建） | 同上 |
| `RUN-001/snapshot-before.sha256` | 「文件+哈希」清单 | 头部 3 行 | RUN-001 前全仓文件基线 | 保留（不可重建） | `06_TEST_REPORT.md:11` |
| `RUN-001/media-check-script.sha256` | 1 行 | 全文 | 媒体校验脚本哈希 | 保留（不可重建） | 同上 |
| `RUN-002/head.txt` | 1 行 | 全文 | 同 `268d5682` | 保留（不可重建） | — |
| `RUN-002/retest-scripts.json` | 716 B | 全文 | 2 条脚本 SHA-256（`AssetsLibrary.test.ts` 等），含本机绝对路径 | 保留（不可重建） | `06_TEST_REPORT.md:29-31` |
| `RUN-003/equipment-integration-script.json` | 224 B | 全文 | `tests/integration/test_equipment_api.py` 脚本哈希 | 保留（不可重建） | — |
| `RUN-003/pagination-script.json` | 229 B | 全文 | `tests/integration/test_catalog_pagination.py` 脚本哈希 | 保留（不可重建） | `06_TEST_REPORT.md:9`（1,000 条分页用例） |
| `RUN-003/retest-scripts.json` | 233 B | 全文 | `AssetsLibrary.test.ts` 复测哈希 | 保留（不可重建） | — |
| `RUN-001/asset-action-menu-closes-outside-and-with-Escape.png` | 12.5 KB | 未打开 | 素材行操作菜单外部点击/Esc 关闭 | 保留（历史 UI 图证） | `06_TEST_REPORT.md:7` |
| `RUN-001/asset-edits-preserve-a-deleted-equipment-group-by-its-historical-ID.png` | 23.4 KB | 未打开 | 历史快照保留（设备组合删除后） | 保留 | 同上 |
| `RUN-001/asset-type-filter-offers-four-types-and-image-results-filter-processed-records.png` | 19.1 KB | 未打开 | 四类型筛选 + 图像结果按 `processed` 记录 | 保留 | 同上 |
| `RUN-001/asset-view-settings-use-a-keyboard-dismissible-popover-and-update-sorting.png` | 16.6 KB | 未打开 | 视图设置浮层（该入口此后已移除，`DEV-053`） | 保留（唯一：已移除交互） | `04_DEV_LOG.md:339` |
| `RUN-001/copy-previews-file-metadata--writes-on-confirmation-and-resumes-only-the-missing-original-after-reopening.png` | 15.2 KB | 未打开 | 复制模式预检/续传 | 保留 | `06_TEST_REPORT.md:7` |
| `RUN-001/detailed-library-errors-notify-the-host-and-retain-their-retry-control.png` | — | 未打开 | 详细错误通知 + 重试控件 | 保留 | 同上 |
| `RUN-001/filter-menu-offers-only-values-found-across-all-asset-pages-and-preserves-search-on-clear.png` | — | 未打开 | 筛选值来自全库实际数据 | 保留 | 同上 |
| `RUN-001/filter-popover-is-keyboard-dismissible-and-view-settings-are-removed.png` | — | 未打开 | 筛选浮层键盘关闭 + 「视图设置已移除」 | 保留（唯一：记录入口移除） | `04_DEV_LOG.md:339` |
| `RUN-001/Image-Result-saves-the-same-image-result-model.png` | 12.5 KB | **打开查看** | 实测内容为导入类型列表页，与下一行相同；**不能**证明文件名断言 | 保留（断言由源码承载） | `03_TECH.md:23`（TECH-014） |
| `RUN-001/Master-Frame-saves-the-same-image-result-model.png` | 12.5 KB | **打开查看** | 同上 | 保留（同上） | 同上 |
| `RUN-001/new-projects-create-folders-and-reference-an-imported-catalog-record.png` | — | 未打开 | 新建项目 + 文件夹 + 引用已导入记录 | 保留 | `06_TEST_REPORT.md:7` |
| `RUN-001/one-subframe-group-opens-independently-selectable-frames-from-both-storage-locations.png` | — | 未打开 | 两种存储位置的子帧独立可选 | 保留（唯一：仅登记已移除） | 同上 |
| `RUN-001/parallel-copy-is-opt-in-and-preflights-only-the-selected-online-locations.png` | — | 未打开 | 并行复制 opt-in + 仅预检所选在线位置 | 保留 | 同上 |
| `RUN-001/project-adds-selected-existing-assets-and-keeps-already-linked-items-disabled.png` | — | 未打开 | 已引用项禁用（项目级去重的历史实现） | 保留（唯一：现行按文件夹去重） | `01_PRD.md:59-61` |
| `RUN-001/project-folder-context-menu-and-drag-moves-preserve-hierarchy.png` | — | 未打开 | 右键菜单 + 拖拽保持层级 | 保留 | `06_TEST_REPORT.md:7` |
| `RUN-001/project-folders-can-be-created--nested--renamed-and-removed-inline.png` | — | 未打开 | 行内建/嵌套/改名/删除 | 保留 | 同上 |
| `RUN-001/project-roots-expand-independently-and-search-reveals-nested-matching-paths.png` | — | 未打开 | 项目根独立展开 + 搜索显示嵌套路径 | 保留 | 同上 |
| `RUN-001/reference-import-adds-the-path-returned-by-the-native-picker.png` | — | 未打开 | **仅登记**模式：原生选择器返回路径 | 保留（唯一：该模式已移除且无决定记录） | `report-02-a2` A-2 / `report-02-a3` A-3 |
| `RUN-001/reference-import-browses-server-files-and-directories-as-absolute-paths.png` | — | 未打开 | 仅登记：服务端浏览绝对路径 | 保留（唯一，同上） | 同上 |
| `RUN-001/reference-import-falls-back-to-the-browser-and-keeps-a-single-selected-file.png` | — | 未打开 | 仅登记：浏览器回退 + 单选保持 | 保留（唯一，同上） | 同上 |
| `RUN-001/reference-import-offers-four-types-and-returns-to-the-type-choices-on-cancel.png` | — | 未打开 | 仅登记：四类型 + 取消返回 | 保留（唯一，同上） | 同上 |
| `RUN-001/reference-subframe-import-appends-folders--removes-frames-and-submits-the-retained-files.png` | — | 未打开 | 仅登记：子帧多文件夹追加/逐条移除 | 保留（唯一，同上） | 同上 |
| `RUN-001/subframe-group-displays-shared-parameters-and-read-only-frame-details.png` | — | 未打开 | 组级共享参数 + 只读单帧详情 | 保留 | `06_TEST_REPORT.md:7` |
| `RUN-001/top-level-tabs-return-to-Projects-and-the-settings-list-while-the-import-shortcut-opens-Storage.png` | — | 未打开 | 顶级页签与导入快捷键落点（该交互此后改动） | 保留（唯一：已移除交互） | 同上 |
| `RUN-001/UX-01-02--preserves-the-Assets-filters-and-retains-three-host-tabs-in-a-narrow-sidebar.png` | — | 未打开 | 窄侧栏保留筛选与三个宿主页签 | 保留 | 同上 |
| `RUN-001/UX-03-04-08--selected-files-and-relative-folder-entries-stage-as-File-bodies--and-abandoned-staging-is-released.png` | — | 未打开 | 直传暂存与废弃释放（仅登记相关） | 保留（唯一：该链路已移除） | `report-02-a2` C-4 |
| `RUN-001/UX-05-06-07-09--Reference-uses-authorized-paths--requires-current-policy-and-sends-the-preflight-receipt.png` | — | 未打开 | 仅登记：路径授权 + 策略版本 + 预检回执 | 保留（唯一，同上） | 同上 |
| `RUN-001/UX-14-20-23--revision-conflict-preserves-modified-metadata--Reference-delete-keeps-only-unregister-action.png` | — | 未打开 | 版本冲突保留编辑 + 仅登记删除只注销 | 保留（唯一，同上） | 同上 |
| `RUN-001/UX-15-18--changing-a-draft-invalidates-the-original-confirmation.png` | — | 未打开 | 草稿变更使原确认失效 | 保留 | 同上 |
| `RUN-001/UX-16-17--Calibration-Library-renders-eligible-subframe-collections-in-the-persisted-virtual-folder.png` | — | 未打开 | 独立校准库页面（`DEV-084` 后已被替代） | 保留（唯一：页面已移除） | `04_DEV_LOG.md:530`（DEV-086 替代 DEV-084） |
| `RUN-001/UX-18--new-calibration-assignment-submits-one-atomic-batch-across-selected-usages.png` | — | 未打开 | 校准批量绑定原子提交 | 保留（唯一：独立校准库交互） | 同上 |

## 3 已确认决定 ↔ 现状核对

编号沿用 `phase-04-decisions.md` 的条目语义（D1…D12 为本报告编号）。

| # | 已确认决定（来源） | 代码/测试证据 | 是否已实现 | docs 写法是否准确 |
| --- | --- | --- | --- | --- |
| D1 | 独立导入的校准主帧可以加入项目供组织查看（`phase-04-decisions.md`「已确认：独立校准主帧可以加入项目」） | 【码】`astrophoto/assets/catalog/writes.py:174-180`：发布校准主帧时若无 `ImageResult` 则补建；`astrophoto/assets/imports/intake.py:45-49`：项目引用把 `calibration_master` 映射为 `image_result`；`astrophoto/database/catalog_models.py:121-122`：节点 `kind` 仅 `subframe_collection|video|image_result`。【测】`tests/integration/test_photography_library.py:557-600`（`test_calibration_master_project_reference_is_atomic`，`:568` 断言 `asset_type=master_frame`，`:571-576` 原子回滚，`:599` 原件保留） | **是**（`report-02-a3` B1 的「不能加入项目」结论不成立，`report-03-assets-equipment.md` §3 已更正） | 准确：`docs/domains/assets.md:35`「可按 `image_result` 资源引用加入项目」 |
| D2 | 同一素材可放入同一项目的多个文件夹，同一文件夹内不重复（`phase-04-decisions.md`「已确认：同一素材可引用到项目的多个文件夹」） | 【码】`astrophoto/assets/projects/service.py:108-114`（按 `(parent_id, kind, resource_id)` 去重）；`astrophoto/database/catalog_models.py:123`（`uq_project_node_resource` 含 `coalesce(parent_id,'')`）。【测】`tests/backend/test_projects.py:85`（`test_references_are_unique_per_folder_and_names_resolve_in_transaction`） | **是** | 准确：`docs/domains/assets.md:73`「同一素材可以放在同一项目的多个文件夹；同一文件夹内不重复引用同一资源」 |
| D3 | 校准温度两侧都有值时按 ±1°C 比较，缺值报告未知（`phase-04-decisions.md` 第二批第 7 项） | 【码】`astrophoto/assets/catalog/rules.py:105,120`（`abs(actual-expected) <= 1`）。【测】`tests/backend/test_calibration_rules.py:16-37`（-10 vs -9 → `match`；-10 vs -8.99 → `difference`；`None` → `unknown`） | **是** | `docs/domains/assets.md:35` 准确；**`docs/product/assets/overview.md:100` 仍写「温度保存但不参与当前比较」——与本决定相反（跨 lane 残留，`report-03-assets-equipment.md` §3 已列）** |
| D4 | 设备表单折叠高级字段：基础直显、高级可展开查看和编辑（`phase-04-decisions.md`「已确认：设备表单需要折叠高级字段」） | 【码】未实现：`frontend/src/features/equipment/pages/EquipmentForm.tsx:31-54` 为两个普通 `fieldset`（`equipment.basics` / `equipment.specs`），无折叠控件；字段分组见 `frontend/src/features/equipment/components/deviceSpecifications.ts:3-11`。**只读详情页**已可折叠：`frontend/src/features/equipment/pages/EquipmentDetails.tsx:35,40` 用 `DetailAccordion`（basics 默认展开、specs 默认收起） | **否**（仅详情页满足「可展开查看」） | `docs/domains/equipment.md:11,13` 只描述「共用名称/产品名/备注表单」「可记录类型适用的技术参数」，未主张折叠，因此**不算错**；但缺少目标状态与 Feature 入口 |
| D5 | 素材导入使用一个统一入口，在同一流程中选择单个文件、多个文件或目录（`phase-04-decisions.md`「已确认：素材使用统一导入入口」） | 【码】部分实现：`frontend/src/features/assets/ImportAssets.vue:390-400`（单一入口先选四类之一，按钮为「选择文件夹/选择文件」）；`:374-375`（`type=file multiple` 与 `multiple webkitdirectory` 两个隐藏 input）；`:246-264`（`pick()` 按是否子帧组切换目录/文件选择器）。主帧、图像结果、视频仍只接收单文件（`:374` `filePicker` + `singleFileOnly` 提示 `:400` 附近） | **部分**（单入口 ✓、单文件 ✓、多文件与目录仅子帧组） | `docs/product/场景/素材设备预设与项目.md:97` 只写「选择子帧组、视频、主帧或图像结果，导入照片和视频」；`docs/domains/assets.md:11` 只写复制行为。两处都未描述入口形态，也未声明目标 |
| D6 | 从项目文件夹移除素材只移除该处引用，素材库与其他引用保留（`phase-04-decisions.md` 第一批第 4 项） | 【码】`astrophoto/assets/projects/service.py:200-213`（删除节点只动 `project_nodes`）；`astrophoto/assets/library/deletion_impact.py:21-41`（影响含 `projects` 列表）。【测】`tests/backend/test_projects.py:40`（删除项目树不删素材） | **是** | 准确：`docs/domains/assets.md:35,85` |
| D7 | 删除素材前先解除项目引用，系统列出受影响的项目位置（`phase-04-decisions.md` 第一批第 7 项） | 【码】`astrophoto/assets/library/deletion_impact.py:10-18`（提交必须带确认）、`:27`（`affected_projects`）；`astrophoto/assets/library/managed_queries.py:54-61` 返回 `project`/`name`（节点名）/`id`/`revision` | **是** | 准确：`docs/domains/assets.md:35`「系统列出受影响的项目位置」 |
| D8 | 删除项目保留素材库素材与文件（`phase-04-decisions.md` 第一批第 9 项） | 【码】同上 `projects/service.py:200-213`；`docs/domains/assets.md:35` | **是** | 准确 |
| D9 | 拍摄组合：关联一个设备组合与一个拍摄预设，保存可复用配置；每次拍摄实际参数仍记录在素材中（`phase-04-decisions.md`「保留拍摄组合作为产品目标」） | 【码】无实现：`astrophoto/database/equipment_models.py:45-73` 只有 `camera_presets`、`optical_trains`，无组合-预设关联表；`mcp/src/astrophoto_mcp/tools/equipment.py` 只有 `equipment_*` 与 `optical_train_*` | **否（已确认为产品目标）** | 准确：`docs/product/场景/素材设备预设与项目.md:5,13,53,91` 均标「尚未实现」 |
| D10 | 拍摄组合只能选择属于该设备组合中相机的预设（`phase-04-decisions.md`「拍摄预设与设备组合相机匹配」） | 【码】无法实现（缺组合对象）；可复用原料：预设属于相机 `astrophoto/database/equipment_models.py:48`，组合含 `camera_id` `:64` | **否** | 准确：`…素材设备预设与项目.md:84` 已写为「已确认的规则」 |
| D11 | 拍摄组合跟随最新预设；被引用预设需先解绑才能删除，被使用组合需先解绑才能删除，删除前列出受影响对象（`phase-04-decisions.md`「拍摄组合跟随最新预设」、第一批第 10 项） | 【码】删除预检基础设施已存在：`astrophoto/equipment/impact.py:63-69`（预设影响回执当前 `references` 为空）；`astrophoto/equipment/impact.py:55-60`（组合影响列出素材）。无「被组合引用」检查 | **否** | **部分不准**：`…素材设备预设与项目.md:84` 前半句仍写「设备或预设修改后，已有拍摄组合和素材应如何更新或保留历史，待确认」，与同段后半句已确认的「跟随最新预设」矛盾 |
| D12 | 预览倍率、1/16 档等预览决定 | 不在本 lane | — | — |

补充核对（非决定，但与本 lane 的 archive 处置相关）：

| 事项 | 现状 | 结论 |
| --- | --- | --- |
| 「仅登记（Reference）/ 复制」双存储模式 | 【码】`storage_mode`、`external_path` 全仓零命中；`astrophoto/database/models.py:40-50` 仅 `workspace_id`+`relative_key`（`:49` 联合唯一） | 能力已移除且**无决定记录**（`report-02-a2` A-2/B-1、`report-02-a3` A-3/B-2）。`docs/domains/storage.md` 已不再描述引用模式（第二阶段 A-3 的文档残留已修） |
| 「同一项目内只能引用一次」旧规则 | 【码】现行按父文件夹去重 | 已被 D2 取代；archive `01_PRD.md:59-61` 的旧断言不再成立 |
| `docs/domains/equipment.md:5` 的版本行 | 现行文本为「适用于 AstroPhoto Extension（含内置 MCP）；设备模型和接口以当前工作树与本文所列规则为准」，**已无 `0.0.1`** | `report-03-assets-equipment.md` §3「残余项」已不成立（无需再处理，或改为删除「以当前工作树为准」这类易过期措辞） |

## 4 主帧类型转换核查（用户要求先核查，未决定）

### 4.1 接口层：允许双向转换

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 图像结果 → 主帧 | **允许** | 【码】`astrophoto/assets/library/service.py:133-156`：`update_asset` 对图像记录校验 `role ∈ {processed, master_frame}`（`:187-189`），角色变化时标记 `reclassified`，转为主帧时 `merged.setdefault("master_type","unknown")`（`:149-153`）；`astrophoto/assets/library/writes.py:32-44` 在同一事务内同时递增属性记录与被重分类图像记录的 revision。路由 `PATCH /library/assets/{id}`（`astrophoto/assets/library/routes.py:109-110`），请求体 `AssetProperties.role`（`astrophoto/assets/library/schemas.py:33`，枚举含 `raw|calibration_master|master_frame|processed`） |
| 主帧 → 图像结果 | **允许** | 同上；【测】`tests/integration/test_photography_library.py:1742-1790`（`test_copied_image_result_categories_are_separate`）：`PATCH …{"attributes":{"role":"master_frame"}}` 后 `master_type=unknown` 且 revision +1（`:1760-1768`）；再次 `role=master_frame` 幂等、revision 不变（`:1771-1774`）；`role=processed` 后 `asset_type=image_result`（`:1775-1779`）；旧 revision 编辑与非法相机引用分别返回 409 `REVISION_CONFLICT`、422 `INVALID_LIBRARY_REFERENCE`（`:1780-1787`） |
| 校准主帧（存在 `CalibrationMaster` 记录）→ 其它角色 | **拒绝** | 【码】`library/service.py:143-145`：`master is not None and merged["role"] != "master_frame"` → `INVALID_REQUEST`（必须先改用途为非校准类型，再改角色） |
| 非法角色（如 `raw`） | **拒绝 422** | 【测】`tests/integration/test_photography_library.py:1466`、`:2234-2270` |
| 分类接口的 `master_type` 补丁 | **只对 `master_frame` 生效** | 【码】`astrophoto/assets/catalog/service.py:101-110`：`_change_master_type` 先判 `queries.image_result_type(...) != "master_frame"` → `INVALID_REQUEST`；因此 `processed` 记录不能只靠 `master_type` 变成主帧 |

### 4.2 界面层：不允许角色转换

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 素材库详情编辑 | 只允许改**主帧用途**，无角色控件 | 【码】`frontend/src/features/assets/CatalogEditor.vue:55`（`isMaster = asset_type === 'master_frame'`）、`:172`（`master_type` 下拉仅 `isMaster` 时渲染，选项 `unknown/light/dark/flat/bias/dark_flat`，**不含「图像结果」或 `processed`**）、`:144`（仅当用途变化时提交 `master_type`） |
| 文件属性编辑器 | 无 `role` 字段 | 【码】`frontend/src/features/assets/AssetAttributes.vue` 无 `role` 控件；`AssetEditor.vue:73` 复用该组件 |
| 导入流程 | 角色由入口决定，不可事后改 | 【码】`frontend/src/features/assets/ImportAssets.vue:291-295`（`kind` 与 `asset_type` 由所选类型写入） |
| MCP | 不暴露角色 | 【码】`mcp/src/astrophoto_mcp/tools/schemas/library.py`、`mcp/src/astrophoto_mcp/tools/library/assets.py`、`mcp/src/astrophoto_mcp/operations/library/*.py` 均无 `role` 字段 |

### 4.3 与「主帧就是主帧」的冲突点

1. **文档把类型转换写成现行契约**：`docs/domains/assets.md:59`「将图像结果改为主帧时，缺少用途同样建立此值」、`:61`「通过素材属性接口改变图像结果的角色时，素材属性和分类记录的修订号在同一事务内更新；持有旧分类修订号的编辑会收到 `REVISION_CONFLICT`」。若用户决定「主帧就是主帧」（不允许在两类之间转换），这两句与 `library/service.py:133-156`（角色分支）、`library/schemas.py:33`（`role` 枚举）都要改，`test_copied_image_result_categories_are_separate` 也需改写。
2. **现状是「界面不能、接口能」**：素材库界面无法让用户把主帧当普通图像结果或将图像结果升为主帧，但公开 HTTP 接口（含 Agent/MCP 之外的直连调用）仍可做到。这与「类型由入口固定」的产品直觉不一致。
3. **校准主帧另有不对称**：存在校准记录的主帧不能直接转为图像结果，必须先改用途；即便转为普通主帧（`master_type=light`/`unknown`），`role` 仍是 `master_frame`。
4. **未决**：`phase-04-decisions.md` 记录第 17 题（转换后保留或清除来源与用途）尚未作答；本报告不把任何方案写成决定。

## 5 现行契约落点核对（3 篇 docs）

### 5.1 `docs/domains/assets.md`（89 行）

| 行 | 主张 | 核对 | 建议改动 |
| --- | --- | --- | --- |
| 11 | 导入把来源文件复制为受管副本 | 准【码】`astrophoto/assets/imports/service.py`（`stage_copy` + `publish_object`）；无引用模式（`storage_mode` 零命中） | 建议同段补一句入口形态：统一入口先选四类之一，子帧组可选多个文件或一个目录，其余类型收单文件（对应 D5），并链到 `2026-12-06_素材导入与设备表单` |
| 15 | 四类共用名称空间、NFC + casefold、`ASSET_NAME_CONFLICT`、删除释放 | 准【码】`astrophoto/assets/catalog/rules.py:49-50`、`astrophoto/database/catalog_models.py:100-102`、`astrophoto/assets/catalog/writes.py:64-72` | 无 |
| 35 | 主帧共用素材身份、按 `master_frame` 展示、可按 `image_result` 加入项目；视频不参与校准；温度 ±1°C；尺寸通道未知 | 准【码】`writes.py:174-180`、`intake.py:45-49`、`rules.py:66-68,105-121`；【测】`test_photography_library.py:557-600`、`test_calibration_rules.py:16-37` | 无（D1/D3 落点正确） |
| 35 | 「删除素材库中已被项目引用的素材前先解除项目引用，系统列出受影响的项目位置」 | 准【码】`deletion_impact.py:10-18,27`、`managed_queries.py:54-61` | 无 |
| 39-47 | 可绑定主帧类型矩阵 | 准【码】`rules.py:66-68` | 无 |
| 59 | 图像结果改为主帧时缺省用途写 `unknown` | 准【码】`library/service.py:151-153` | **待决定**：与「主帧就是主帧」冲突，决定前不改 |
| 61 | 改变图像结果角色时属性与分类修订号同事务，旧修订号返回 `REVISION_CONFLICT` | 准【码】`library/writes.py:32-44`；【测】`test_photography_library.py:1764-1768,1780-1782` | 同上（同一决定影响） |
| 73 | 同一素材可在同一项目多个文件夹；同一文件夹内不重复 | 准【码】`projects/service.py:108-114`、`catalog_models.py:123`；【测】`test_projects.py:85` | 无（D2 落点正确） |
| 85 | 「删除受管文件，保留外部原件」 | 行为准（删除不触碰导入来源文件：`06_TEST_REPORT` 与 `test_photography_library.py:599` 均断言原件字节不变），**措辞已过期**（「外部原件」沿用已删除的引用模式术语） | 建议改为「保留导入来源的原文件」（仅措辞，不改语义） |
| 全文 | 拍摄组合相关规则 | 不适用（属产品页与设备页） | 无 |

### 5.2 `docs/domains/equipment.md`（61 行）

| 行 | 主张 | 核对 | 建议改动 |
| --- | --- | --- | --- |
| 5 | 「适用于 AstroPhoto Extension（含内置 MCP）；设备模型和接口以当前工作树与本文所列规则为准」 | 无冲突；`report-03` §3 所指「0.0.1 版本行」已不存在 | 建议删除「以当前工作树…为准」这类会随提交过期的措辞，或整行删除 |
| 11 | 五类设备共用名称、产品名、备注表单；名称/产品名必填 | 准【码】`frontend/src/features/equipment/pages/EquipmentForm.tsx:31-42`；五类枚举 `astrophoto/database/equipment_models.py:37` | 准；但**缺**「基础字段直接显示、高级字段可展开」的目标状态（D4，未实现） |
| 13 | 我的设备提供搜索、筛选、类型选择、新增/编辑和详情；设备可记录类型适用的技术参数 | 准【码】`frontend/src/features/equipment/pages/EquipmentList.tsx`、`EquipmentDetails.tsx:35-44`（详情用 `DetailAccordion`，specs 默认收起） | 建议在此行后补一句目标与状态：「设备表单的基础字段直接显示，类型适用的技术参数可展开查看和编辑（目标，未实现，见 `.agents/features/archive/paused/feature/2026-12-06_素材导入与设备表单/`）」，并说明详情页已按折叠展示 |
| 23-27 | 相机拍摄预设：属于一台相机、无名称、按参数匹配、温差 ≤1°C、未知只与未知相等 | 准【码】`astrophoto/equipment/devices/presets.py:24-42`；表 `astrophoto/database/equipment_models.py:45-56` | 准（D3 的预设侧同样准确） |
| 26-27 | 删除预设不改素材参数；删除相机时同时删预设 | 准【码】`equipment_models.py:48`（`ondelete="CASCADE"`）、`astrophoto/equipment/impact.py:48-49,63-69` | 准；但**缺**目标规则「被拍摄组合引用的预设需先解绑才能删除」（D11，未实现）→ 建议在拍摄组合目标段落出现时一并补 |
| 36 | `asset_locations` 为 `workspace_id`+`relative_key` 联合唯一、无外部路径列 | 准【码】`astrophoto/database/models.py:40-50`（`:49` `UniqueConstraint("workspace_id","relative_key")`） | 无 |
| 38 | `camera_presets` 表结构 | 准【码】`equipment_models.py:45-56` | 无 |
| 全文 | 拍摄组合（组合 + 预设）语义 | **缺**：本文没有拍摄组合段落，产品页有 | 建议不改本文，保持「设备/组合不变量」职责边界，把拍摄组合留在产品页 + Feature |

### 5.3 `docs/product/场景/素材设备预设与项目.md`（141 行）

| 行 | 主张 | 核对 | 建议改动 |
| --- | --- | --- | --- |
| 5 | 素材/设备/组合/预设/项目已有实现，拍摄组合已确认目标未实现 | 准【码】`equipment_models.py:45-73`、`mcp/src/astrophoto_mcp/tools/equipment.py` | 无（D9 落点正确） |
| 13 | 拍摄组合关联设备组合与一个预设；每次拍摄参数仍记录在素材中 | 准（决定原文一致） | 建议补「一个拍摄组合关联一个拍摄预设」的显式单数表述（现为「一个拍摄预设」，语义已够，可不改） |
| 27-28 | 设备记录提供类型/名称/产品名称/备注/类型适用技术参数 | 准【码】同上 | 建议补折叠目标状态（与 §5.2:13 同一条，避免两处只写现状） |
| 53 | 当前组合记录设备成员，尚未记录独立拍摄组合 | 准【码】`equipment_models.py:59-70` | 无 |
| 84 | 「设备或预设修改后，已有拍摄组合和素材应如何更新或保留历史，待确认」+ 随后已确认三条规则 | **内部矛盾**：前半句的待确认已被同一段后半句（跟随最新预设、删除先解绑）与 `phase-04-decisions.md` 决定取代 | 建议改写前半句为：「拍摄组合跟随最新预设，修改预设会影响所有关联它的拍摄组合；被引用的预设与设备组合需先解除关联才能删除。仍待确认：拍摄组合是否包含设备组合之外的独立设备。」 |
| 84 | 「拍摄组合是否还需要包含设备组合之外的独立设备，也待确认」 | 与 `phase-04-decisions.md` 的待决项一致（使用方式/独立设备/界面方案未定） | 保留，并在括号内指向 `2026-12-06_拍摄组合与设备预设` |
| 91 | `optical_train_*` 管理设备成员，拍摄组合与预设关联未实现 | 准【码】`mcp/src/astrophoto_mcp/tools/equipment.py:30-54`（仅预设工具，无组合-预设关联工具） | 无 |
| 97-98 | 用户选择四类之一导入；处理结果需要加入素材库时**通过节点重新导入** | **过期**：现行有专用 `Collect Result` 节点（`nodes/collect_result.py:1-29`，`AstroPhotoCollectResult`）把本次运行的正式结果直接登记为 `processed` 素材，路由 `POST /library/assets`（`astrophoto/assets/library/routes.py:22-23,108`）配合 `astrophoto/assets/library/result_intake.py:20-29` 的受管复制链路；不是「重新导入」 | 建议改为：「处理结果由工作流中的结果收集节点登记为图像结果；也可用同一导入入口重新导入外部文件。」并补统一入口的单文件/多文件/目录选择（D5） |
| 113 | 「节点重新导入及所有入口统一遵循复制规则仍需核对」 | 已可判定：导入（直传/宿主路径）一律复制（`imports/service.py`）；结果收集同样复制（`result_intake.py`） | 建议改为「所有入口均复制为受管副本」，删除「仍需核对」 |
| 130 | 项目是否需与组合/预设/拍摄组合直接关联，待确认 | 与 `phase-04-decisions.md` 未决项一致 | 保留 |

## 6 引用扫描

命令：`rg -n "2026-11-24-03-asset-equipment-storage-integration" . --glob '!*.patch'`

命中 **7 条，全部在 `docs/product/assets/overview.md`**，全部带 `#L<n>` 行锚，全部指向同一文件 `01_PRD.md`：

| # | 位置 | 锚点 | 锚点处内容（源文件行） | 可迁移的稳定目标 |
| --- | --- | --- | --- | --- |
| 1 | `overview.md:27`（需求 1 浏览和筛选素材） | `01_PRD.md#L23` | `:23`＝`#### 素材结构（最终模型）`，其下 `:25-35` 讲四类素材、受管路径、详情与列表要求 | `docs/domains/assets.md#导入和文件所有权`（四类与列表/可用性规则），锚点改为标题稳定引用 |
| 2 | `overview.md:28`（需求 2 核对和修改拍摄信息） | `01_PRD.md#L23` | 同上段落中的详情/参数要求（`:37-45`） | `docs/domains/assets.md#项目与校准` + `docs/api/http/contracts.md#素材目录校准与项目` |
| 3 | `overview.md:30`（需求 4 登记设备组合和滤镜并保留历史） | `01_PRD.md#L19` | `:19`＝`### FR-01 数据与设备关联` 标题，`:21` 为「设备组合详情只保留当前配置模块」 | `docs/domains/equipment.md#操作入口和数据规则`（快照与不变量） |
| 4 | `overview.md:49`（导入需求 1 按素材类别选取来源） | `01_PRD.md#L125` | `:125`＝`### FR-06 统一素材导入体验`，`:127-135` 为统一入口、四类型配置、`AC-09` | `docs/domains/assets.md#导入和文件所有权`（复制语义）+ 新的 `2026-12-06_素材导入与设备表单` Feature（入口形态目标） |
| 5 | `overview.md:76`（项目 1 创建查找与行内重命名） | `01_PRD.md#L51` | `:51`＝`#### 项目组织规则`，`:53-67` 为树、行内编辑、拖拽、批量引用 | `docs/domains/assets.md#项目与校准`（`:73-83` 项目不变量） |
| 6 | `overview.md:98`（校准需求 1 登记校准用途与拍摄参数） | `01_PRD.md#L87` | `:87`＝`### FR-02 校准场与绑定`，`:89-105` 主帧独立记录、来源继承、用途编辑 | `docs/domains/assets.md#项目与校准`（`:35-47`） |
| 7 | `overview.md:100`（校准需求 3 解释参数和设备差异） | `01_PRD.md#L87` | 同上段落中的比较规则（`:107-109` `AC-06`） | `docs/domains/assets.md#项目与校准`（`:37` 比较字段）；**同一行正文「温度保存但不参与当前比较」需修正** |

补充（不在上述 rg 命中内，但同属该目录的引用面）：

- 目录**内部**相对链接 16 条已失效（脚本扫描）：6 条指向 `../equipment-image-data-integration/*`（目录已改名为 `2026-11-22-02-equipment-image-data-integration`）、3 条指向 `docs/mcp.md`、1 条指向 `docs/publishing.md`、4 条指向重构后不存在的 `astrophoto/assets/imports.py`、`astrophoto/api/catalog.py`、`mcp/src/astrophoto_mcp/tools/catalog.py`（含 `#L568/#L164/#L207/#L36/#L177` 行锚）。这些链接在归档目录内，不受文档门禁检查，但任何后续搬迁都必须一并处理。
- 除 `docs/product/assets/overview.md` 外，无其他 `docs`、`.agents`、代码或 `frontend` 文件按该路径字符串引用本目录。

## 7 可删除 / 保留结论

**总判定：本目录 53 个文件全部保留（0 可删除）**，因为无任何文件满足「内容已完整承接 + 无入链 + 证据可访问」三项。逐项阻碍如下。

| 对象 | 结论 | 阻碍 |
| --- | --- | --- |
| `00_FEATURE_INDEX.md` | 保留 | 唯一 DEV 编号导航与「哪些工作属于本轮」索引；`:30` 三条断链需先修或先声明历史位置 |
| `01_PRD.md` | 保留 | `docs/product/assets/overview.md` 7 条行锚（§6）仍在引用；`:176-183` 的 Q-08/09/11/12/14/15 与 AC 原文无等价承接 |
| `02_UXUI.md` | 保留 | 现行交互快照；`docs/architecture/frontend.md` 未覆盖同粒度交互 |
| `03_TECH.md` | 保留 | TECH-014/017、可读路径、MCP 演进段仍被归档 log 以行号引用；旧模型段是 A-3 决定链的唯一记录 |
| `04_DEV_LOG.md` | 保留 | 111 条 DEV 的局部验证数字与失败/回退过程不可从代码重建 |
| `05_TEST_PLAN.md` | 保留 | TC-001～018 逐条预期与 `:95-99` 待确认项（删除影响 token 并发语义）无其他承载 |
| `06_TEST_REPORT.md` | 保留 | 唯一正式状态 `INCOMPLETE` 与 QA-001～004；引用 `assets/test-runs/**` |
| `07_CLOSE.md` | 保留 | 关闭决定原文与交付基线；承接归档 log 只含摘要 |
| `assets/DEEPSEEK-2026-11-24-TC-018.md` | 保留 | 历史审查链一环；自标已被复审版取代，但删除会断开「为何有复审」的因果 |
| `assets/DEEPSEEK-2026-11-24-TC-018-current.md` | 保留 | 唯一「审查结论 → 文件 SHA-256」基线 |
| 附件类①`DEV-111/*.xml`（2） | 保留 | 唯一机器可读回归结果，`06_TEST_REPORT.md:58-60` 引用 |
| 附件类②`RUN-001/*.png`（31） | 保留 | 唯一历史 UI 图证；其中 8 张是已移除的「仅登记」导入交互的唯一记录，且该能力移除仍无决定；另 3 组（视图设置、独立校准库、顶级页签落点）对应已移除交互 |
| 附件类③`RUN-001/{environment,head,worktree}.txt`、`RUN-002/head.txt`（4） | 保留 | 环境与基线不可重建 |
| 附件类④`RUN-001/*.sha256`（2） | 保留 | 「源文件 SHA-256 不变」结论的唯一凭据 |
| 附件类⑤`RUN-00{2,3}/*.json`（4） | 保留 | 脚本哈希绑定本机绝对路径，不可重建 |

若要推进删除，最小可行前置顺序是：① 把 `docs/product/assets/overview.md` 7 条行锚换成稳定标题锚（§6 表）；② 把 Q-08/09/11/12/14/15 与 `05_TEST_PLAN.md:95-99` 的待确认项迁入承接归档 log 的「未完成事项」；③ 在承接 log 中逐字保留 `07_CLOSE.md:3-7` 与 `02_UXUI.md` 的交互要点；④ 明确「仅登记」相关截图的处置（是否随能力恢复决定一起保留）。上述均属主 Agent 与用户的决定范围，本 lane 不执行。

## 8 未覆盖与限制

1. **零运行验证**：未运行 `pytest`、`ruff`、`pnpm`、真实宿主或真实 Siril；§3/§4/§5 的「准/已实现」均为源码与用例静态阅读，用例断言虽已逐条核对文本，但本轮未执行。
2. 31 张 PNG 中仅 2 张打开查看内容；其余 29 张以文件名与大小判断，未逐张视觉核对（文件名即断言名，可能不足以代表图内实际状态；已实测两张存在「文件名 ≠ 图内容」的情形）。
3. 未复核 `report-02-a2` C-3（F2 归档 52 个 TC 与现行测试的逐条对应）与 C-4（REVIEW-001 F-01～F-06 现行状态），属另一目录范围。
4. 未改 `docs/`，因此 §5 的每条建议改动仍需主 Agent 落笔；`docs/product/assets/overview.md:100` 的温度表述与 `docs/domains/storage.md` 的历史残留分别属产品 lane 与存储 lane。
5. 未判定「拍摄组合」的界面方案，也未把任何候选（命名、字段、适用规则）写成决定；使用方式、独立设备归属、界面方案仍待用户澄清。
6. 主帧类型转换仅做接口/界面/文档核对，未在真实宿主上操作验证；`phase-04-decisions.md` 第 17 题（转换后保留或清除来源与用途）仍未作答。

SELFAUDIT: 源目录 53 文件全部清点；Markdown 10/10 篇、1,581/1,581 行通读；附件 43 个中 14 个读取内容（2 PNG 视觉、2 XML 头、4 JSON 全文、4 TXT 全文、2 SHA-256 头部）、29 张 PNG 仅名称与大小；逐文件台账 53 行（10 + 43）；已确认决定核对 12 项（本 lane 11 项 + 1 项不适用）；docs 落点核对 3 篇共 28 行主张；引用扫描 7 条行锚 + 16 条目录内断链；删除判定 0 可删、53 保留并给出阻碍；本轮未修改 docs/代码/测试，未删除或移动文件，未执行 git 操作，未运行测试或构建。
