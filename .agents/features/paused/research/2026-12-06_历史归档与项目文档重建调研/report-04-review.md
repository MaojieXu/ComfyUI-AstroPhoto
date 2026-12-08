复核完成。以下为报告全文（目标路径 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-review.md`；本复核子 Agent 无写入工具，请由运行时落盘）。

---

# report-04-review：第四阶段（docs 精简、Feature 初始化与旧记录清理）独立复核

| 项 | 值 |
| --- | --- |
| 复核对象 | 第四阶段交付物：`report-04.md` 与 14 份 `report-04-*.md`、12 个活动 Feature、`docs/` + `AGENTS.md` 改动、3 个文件 + 1 个空目录删除 |
| 复核基线 | 工作树针对 `d9807ba` 的未提交改动（`watchdog_diff` 读取，未涉及已提交范围） |
| 复核方式 | 只读静态核对：逐条读源码/测试/文档；`find`/`grep` 清点磁盘；未执行任何 shell 或 git 写操作 |
| 纪律声明 | 本复核**未运行** `pytest`、`ruff`、`pnpm`、真实宿主（无 shell 工具）。第 6 节区分为「本复核实测（静态复算）」与「需 Supervisor 实跑」两类 |
| 代理可见风险 | 任务书中的 `git ls-files`、`git log --oneline -1 -- <path>`、`git stash list`、`git diff --stat --` 均无可用工具；跟踪状态改用 `watchdog_diff` 的 tracked 删除条目与 untracked 清单，可恢复性改为推断并明确标注 |

## 1 结论摘要

**总体**：本阶段的 docs 事实密度高，抽查 18 条断言 17 条与源码逐项对得上（94%），没有发现把「未实现」写成「已实现」的方向性错误；删除的 3 个文件均有等价载体、0 入链且在索引内。但**验收数字自相矛盾**（79 与 72+5=77；Markdown 149/150 与磁盘 142/143），且**门禁与 docs 链接依赖四组未跟踪文件**，直接提交会在干净检出上产生断链和红灯。

- **阻断项（P1）3 项**：R1 门禁/docs 依赖未跟踪文件；R2 标准化归档唯一载体未跟踪而旧路径已删；R3 阶段验收数量不可复算（79 vs 77、149 vs 142）。
- **建议项（P2）5 项**：S1 两处 `](.)` 链接字面量靠 Windows 路径规范化才不红；S2 `docs/integrations/mcp.md` 的 Host/Origin 表述严于实现；S3 12 个新 Feature 中 6 个无 docs 入口；S4 `report-04-*.md` 计数与「独立复核」重复计入；S5 `report-04.md` §7「合计」行混合文件项与目录两种单位。
- **合并结论**：`OK with notes`——docs 内容可以合并，但提交前必须处理 R1–R3。

## 2 链接与结构核对

### 2.1 指向非 `completed/` 旧归档的链接（任务项 1）

结论：`docs/`、`AGENTS.md`、`.agents/skills/` 中已归零。

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| `docs/**` 含 `archive/2026-1…` 链接 | **0** | 全目录正则 `archive/2026-1` 无命中 |
| `.agents/skills/**` 含 `archive/2026-1…` 链接 | **0** | 同上无命中 |
| `docs` 现存归档链接全部指向 `archive/completed/` | 是（22 行含该串，含多链接单元格） | `docs/product/assets/overview.md:19,27,28,30,32,34,49,50,52,54,55,66,76,77,88,98,100,103,122,124,133`；`docs/product/skills/overview.md:9,10,14` |
| 复核报告的删除对象无 docs 入链 | 是 | `docs` 与 `.agents/skills` 对 `host-restart`、`host-acceptance`、`host-child`、`docs-reorganization/CLOSE` 均 0 命中 |

### 2.2 改写后目标锚抽查（任务项 1）

`tests/packaging/test_document_navigation.py:19-21` 的 slug 规则（去 `<…>`/反引号、小写、非 `\w-` 剥离、每个空白→`-`）逐条复算，抽查 9 个锚全部成立：

| 链接目标锚 | 目标标题（真实行） | 判定 |
| --- | --- | --- |
| `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | 同文件 `:24` `## 当前需求` | 成立 |
| `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#验收场景` | 同文件 `:51` `## 验收场景` | 成立 |
| `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md#方案与决策` | 该目录 log 六章节齐备 | 成立 |
| `docs/domains/siril.md#用户流程` | `docs/domains/siril.md:43` `## 用户流程` | 成立 |
| `docs/domains/siril.md#软件http-与存储` | `docs/domains/siril.md:96` `## 软件、HTTP 与存储` | 成立 |
| `docs/architecture/diagnostics.md#诊断导出` | `docs/architecture/diagnostics.md:47` `## 诊断导出` | 成立 |
| `docs/domains/node-list.md#01-预处理01-校准与坏像素` | `docs/domains/node-list.md:19` `### 01 预处理/01 校准与坏像素` | 成立 |
| `docs/domains/node-list.md#01-预处理03-cfa-信号与通道` | 同文件 `:35` `### 01 预处理/03 CFA 信号与通道` | 成立 |
| `docs/api/mcp/contracts.md#工作流与执行`、`#在线画布` | 命中该页/`node.md` 同名节 | 成立 |

### 2.3 12 个新活动 Feature 的六章节（任务项 1）

全部齐备，且**无占位内容**：13 份 `2026-12-06_*/log.md`（12 新 Feature + 本 Feature）均含 `## 当前状态`/`## 当前需求`/`## 方案与决策`/`## 验收场景`/`## 影响文件`/`## 关键变化`；`TODO|TBD|待补|待填|占位` 在这些文件中无命中（唯一近例是 `2026-12-06_Siril候选能力/log.md:25` 的「文档说明待补」，属真实待办描述，非占位）。

验收场景的诚实性：全部标注「未执行」或「部分执行」，例如 `2026-12-06_节点接口单轨迁移/log.md:38,44,50`、`2026-12-06_拍摄组合与设备预设/log.md:57-99`、`2026-12-06_知识检索/log.md:32,39`。没有把静态核对写成通过。

### 2.4 结构性问题

- **S1（P2）**：两份被门禁扫描的 Feature 报告含 `](.)` 形式的「链接字面量」：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a5-docs-system.md:182`、同目录 `report-04-v1-legacy.md:53`。`test_document_navigation.py:29` 的正则 `\]\(([^)]+)\)` 会命中并把 `...` 当路径；该路径在 Windows 上因尾点规范化落到父目录而 `exists()` 为真，故当前不报错，在 Linux/macOS 上会直接红。报告 §6（`report-04.md:94`）只修了 `report-04-closeout-equipment-arch.md` 的同类两处，未覆盖这两处。
- **S3（P2）**：12 个新 Feature 中只有 6 个有 docs 入口（`docs/domains/siril.md:24`、`docs/development/node-interface.md:3`、`docs/product/requirements.md:70`、`docs/product/workflow/overview.md:27,58`、`docs/product/memory/overview.md:15`、`docs/product/knowledge/overview.md:13-17`）；`拍摄组合与设备预设`、`素材导入与设备表单`、`错误码与契约一致性`、`V1遗留收尾`、`节点双语与命令面`、`契约治理索引` 无任何 docs 链接。`docs/product/场景/素材设备预设与项目.md:5,76-91,136` 写明了拍摄组合状态，但未链到承接 Feature，与指南「未实现功能在 docs 保留状态入口和活动 Feature 链接」（`guide_prompt-phase-04.md:31` 一带的要求）有差距。

## 3 事实抽查表（18 条）

图例：【码】读源码/测试；【档】读文档；结论「准确」= 断言与源码逐项一致。

| # | 断言（位置） | 结论 | 证据 |
| ---: | --- | --- | --- |
| 1 | 「原图/1/2/1/4，文件与文件夹来源、汇集、提取、收集结果节点另提供 1/8」（`docs/domains/siril.md:108`） | 准确 | `extension/siril/frontend/SirilNodes.tsx:1201-1203` 仅这 5 个 `AstroPhotoFileSource/FolderSource/Aggregate/ExtractFiles/CollectResult` 挂 `mountCommonNodePreview`；`extension/siril/frontend/CommonNodePreview.tsx:244` 传 `allowEighth`；`frontend/src/features/nodes/preview/NodePreview.tsx:88-93` 只在 `allowEighth` 时加 8 选项【码】 |
| 2 | 「1/16 档位与统一倍率设置是已确认目标，尚未实现」（`docs/domains/siril.md:108`、`docs/domains/workflow.md:10`） | 准确 | `astrophoto/core/config.py:15` `PREVIEW_INPUT_FACTORS = (1, 2, 4, 8)`；`extension/siril/frontend/previewFactor.ts:4` `1 \| 2 \| 4 \| 8`；`frontend/src/features/nodes/preview/settings.ts:12` 词条只有 1/2/4/8；`frontend/src/i18n/locales/zh/sidebar.json` 无 1/16 词条【码】 |
| 3 | 「`input_factor` 允许 1/2/4/8」（任务书表述，代码侧） | 准确 | `astrophoto/core/config.py:75-78` 用 `PREVIEW_INPUT_FACTORS` 校验，非法值报 `INVALID_PREVIEW_RESOLUTION`；`extension/siril/schemas.py:11` 复用该校验【码】 |
| 4 | 「71 个节点 = 5 个公用节点 + 16 组的 66 个 Siril 节点，命令表 201 条」（`docs/domains/node-list.md:3`） | 准确 | `tests/nodes/test_registration.py:191-208` 的 16 组计数合计 66；`extension/siril/registry.py:79-88` `NODE_DEFINITIONS` 66 项；公用节点 `nodes/scientific.py:50,68,70,103` + `nodes/collect_result.py:11` = 5；`extension/siril/command_table.py:11-211` = 201 行【码】 |
| 5 | 「错误码含 `HOST_NOT_LOCAL/DEPENDENCY_MISSING/CODE_MISSING/PORT_IN_USE/START_FAILED/SERVER_STOPPED`」（`docs/integrations/mcp.md:11`） | 准确 | `astrophoto/host/mcp_runtime.py:82,111,113-115,135,137`【码】 |
| 6 | 「`outcome` 枚举含 `ready`」（`docs/architecture/diagnostics.md:39`） | 准确 | 生产点确有 `outcome="ready"`：`astrophoto/storage/lifecycle.py:359,509,743`【码】 |
| 7 | 「MCP 注册 77 个工具 = 73 业务 + 4 入口」（`docs/api/README.md:20-22`、`docs/integrations/mcp.md:22`） | 准确 | 入口 `mcp/src/astrophoto_mcp/discovery.py:22` 的 `ENTRY_POINTS` 恰 4 个；8 个分类页 `## \`tool\`` 合计 73（workflow 12、projects 10、node 2、library 20、equipment_groups 7、equipment 11、canvas 9、connection 2）【码】 |
| 8 | 「路由 149 = 134 + Siril 15」（`docs/api/README.md:18-19`） | 准确 | `docs/api/inventory.json` 共 149 条 `"handler"` 记录；`extension/siril/{routes,preview_routes}.py` 组 15 条（`inventory.json:1703-1855`）；`tests/packaging/test_api_inventory.py:28-42` 断言清单与实际注册一致【码】 |
| 9 | 「生命周期 9 个状态（含 `ready`）+ 5 个 `step`」（`docs/domains/storage.md:19-33`） | 准确 | `astrophoto/storage/lifecycle.py:29-31` 的 `StoragePhase`/`StorageStep` 字面量与文档逐字相同【码】 |
| 10 | 「`waiting_user` 对应 5 个错误码」「`resetting`→423 `STORAGE_BUSY`、`closing/closed`→503 `STORAGE_UNAVAILABLE`」（`docs/domains/storage.md:24,26,27`） | 准确 | `lifecycle.py:119-120` `USER_ERRORS`；`lifecycle.py:243-246`【码】 |
| 11 | 「搬迁 `relocation.step` 取 `preparing/copying/verifying/switching`，失败为 `failed`」（`docs/domains/storage.md:141`） | 准确 | `lifecycle.py:269`（preparing）、`:305`（copying）、`:310`（verifying）、`:316`（switching）、`:353`（failed）【码】 |
| 12 | 「温度两侧都有值时按 ±1°C 容差，任一侧缺失报未知；尺寸与通道报未知」（`docs/domains/assets.md:35`、`docs/product/assets/overview.md:100`） | 准确 | `astrophoto/assets/catalog/rules.py:105-121`：`abs(diff) <= 1` 为 match，`dimensions/channels = (None, None)`【码】 |
| 13 | 「可绑定矩阵 Light→Dark/Bias/Flat、Flat→Bias/Dark Flat、Dark/Dark Flat→Bias、Bias/未知→无，否则 `INVALID_CALIBRATION_MASTER`」（`docs/domains/assets.md:39-47`） | 准确 | `rules.py:66-68` `binding_types`、`rules.py:83` 抛码【码】 |
| 14 | 「四类共用名称空间、NFC+大小写折叠、`ASSET_NAME_CONFLICT`、删除释名。子帧导入按日期+首文件名建组，占用时追加 ` (2)`、` (3)`，≤120 字符」（`docs/domains/assets.md:15`） | 准确 | `astrophoto/assets/catalog/queries.py:34-37`、`astrophoto/core/error_catalog.py:22`、`astrophoto/assets/catalog/schemas.py:22`（max 120）、`astrophoto/assets/catalog/service.py:322-331`（`base[:120]` + ` (2)` 递增）【码】 |
| 15 | 「接口允许主帧↔图像结果双向转换（`attributes.role`），界面只提供主帧用途下拉」（`docs/domains/assets.md:61`） | 准确 | `astrophoto/assets/catalog/service.py:103-112`（改造/撤销 master 角色）；`rules.py:145-152` 用 `role` 决定 `asset_type`；`frontend/src/features/assets/CatalogEditor.vue:51,55,171-173` 仅对 `master_frame` 显示用途下拉，无角色控件【码】 |
| 16 | 「裁剪的文件夹输入（含仅 1 个 FITS）一律走 `seqcrop` 序列路径」（`docs/domains/siril.md:26`） | 准确 | `extension/siril/nodes/cropping.py:46-52`：`if folder_path:` 直接 `process_batch(... "seqcrop source_ …")`，无单成员特例；`tests/backend/test_siril_crop.py:36` 断言序列命令【码】 |
| 17 | 「`ffill/findstar/profile/catquery/pm/log/seqtilt` 七个候选命令当前不公开、无节点」（`docs/domains/siril.md:24`） | 准确 | 命令表存在：`extension/siril/command_table.py:23,51,59,91,110,111,169`；`extension/siril/registry.py:79-88` 的 `NODE_DEFINITIONS` 不含这 7 个名字【码】 |
| 18 | 「Siril 只有 AutoStretch 与 Asinh 用公共声明，其余 64 个按 `extension/siril/node_definition.py` 声明」（`docs/development/node-interface.md:3`） | 准确 | `extension/siril/registry.py:87-88`：2 个 `_registered_declaration(...)` + 64 个 `DEFINITION`；`extension/siril/registry.py:79-86` 用 `NodeDefinition` 统一适配【码】 |

**补充抽查（不计入分母，均已对上）**：「画布预览尺寸是服务端设置且界面无编辑入口」（`docs/domains/siril.md:110`）——`frontend/src/features/nodes/preview/settings.ts:12-17` 只读，写入在 `astrophoto/storage/runtime.py:305`；「`AstroPhoto/Common Nodes` 界面显示为「公用节点」」（`docs/domains/siril.md:53`）——`locales/zh/main.json:46`；「`AGENTS.md` 新增 4 条门禁命令」——`frontend/package.json:25,33,34` 的 `test`/`check:build`/`check:proxy` 均存在。

**1 条不准确**：
- **S2（P2）** `docs/integrations/mcp.md:13`：「`Host` 必须恰为 `127.0.0.1:8765`，带 `Origin`、`Forwarded`、`X-Forwarded-*` 或 `Sec-Fetch-Site` 的请求被拒绝」。实现是 `astrophoto/api/security.py:23-38`：只要求 Host 主机名为回环（`localhost`/任一 `127.x`/`::1` 均可，端口不限），且 **同源 `Origin` 被接受**（`origin is None or origin == f"{request.scheme}://{request.host}"`），只拒异源。最小修法：改为「Host 主机名必须为回环地址；跨源 `Origin`、`Forwarded`/`X-Forwarded-*`、非 `same-origin` 的 `Sec-Fetch-Site` 被拒绝」，或直接指向 `astrophoto/api/security.py#L23-L38`。

## 4 删除合规核对（任务项 3）

三个删除的共性判据（内容有等价载体 + 0 入链 + 在 git 索引内）逐项成立。

| 删除对象 | tracked（索引内） | 可恢复性 | 等价载体 | 0 入链 | 判定 |
| --- | --- | --- | --- | --- | --- |
| `archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-002/host-acceptance.py` | 是：`watchdog_diff` 显示 `deleted file mode 100644`，blob `2fde94b`（tracked 文件的未暂存删除） | 可经 `git show HEAD:<path>` 恢复（推断，未实跑） | 与 `RUN-001/host-acceptance.py` 同内容；`report-04-closeout-storage.md:66` 记 SHA-256 相同，本复核未复算摘要值 | 是：仓库内无任何 Markdown 链接指向该文件；唯一同名文本出现在 `report-04-closeout-storage.md:64-66,137`（说明性代码块）与 `report-04-file-inventory.json:177` | 合规 |
| 同目录 `host-child.py` | 是：`deleted file mode 100644`，blob `8d210e6` | 同上 | 与 `RUN-001/host-child.py` **逐字一致**（本复核比对 36 行全文，内容完全相同，仅摘要值未计算） | 是：`grep` 在仓库内无链接引用；`RUN-001/host-acceptance.py:29` 引用的是 RUN-001 自己的副本，不受影响 | 合规 |
| `archive/2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/host-restart.md` | 是：`deleted file mode 100644`，blob `aea1a44`（90 B，1 行） | 可经 `git show HEAD:` 恢复 | `04_DEV_LOG.md:456` 起的 DEV-123「宿主环境」段（`:462`）写明「8188 原进程加载的是 DEV-118 之前的后端代码（启动于 08:24）。确认 `/queue` 为空后停止」，与原句三项事实一一对应 | 是：全仓无 `host-restart` 链接；`07_CLOSE.md:30/32` 的「宿主重启记录」为泛称，不按文件名引用 | 合规 |

补充：`RUN-002/` 变空后 `rmdir`，该目录内不存在指向自身的链接（`06_TEST_REPORT.md:20` 只是表格文字「RUN-002 已准备脚本，未执行」），因此空目录退出不产生断链。两份 completed 日志的归档说明已同步（`archive/completed/feature/2026-11-22_设备与图像数据接入/log.md:3`、`archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md:3`），不再声称「全部保留未删除」。

## 5 报告与磁盘一致性（任务项 4）

### 5.1 对得上的部分

| 指标 | 报告值 | 磁盘实测 | 判定 |
| --- | --- | --- | --- |
| 平铺旧目录数（排除 `completed/`） | 21（`report-04.md:11-12`） | 21 | 一致 |
| 文件数（结束） | 234（`report-04.md:12`） | 234（`find` 21 个目录合计） | 一致 |
| 起始文件数 | 237（`report-04.md:11`） | 234 + 3 已删 = 237 | 一致 |
| §7 每行「文件/MD」 | `report-04.md:104-124` | 逐目录实测全部一致（如 11-22-01 33/9、11-22-02 25/10、11-24-03 53/10、12-05-04 3/3） | 一致 |
| `report-04-*.md` 份数（lane 报告） | 14 | 14（anchors、assets、siril、preview、node-locale、standardization、v1-legacy、closeout-{agent,arch-http,contract,docs-frontend,equipment-arch,node-interface,storage}） | 一致 |

### 5.2 对不上的部分（并入 R3 / S5）

| # | 问题 | 证据 | 影响 |
| ---: | --- | --- | --- |
| R3-a（P1） | 「79 条链接——72 改写 / 5 删除」不可加总：79 ≠ 72 + 5 = 77 | `report-04.md:11`（79 条基线）、`report-04.md:20`（72/5）、`report-04-anchors.md:19-20,41`（实测 **77**、72、5、合计 77） | 阶段验收的链接分母自相矛盾 2 条，复核方无法判定 79 是「基线含已处理」还是笔误 |
| R3-b（P1） | Markdown 篇数「起始 150 / 结束 149」高于磁盘：磁盘结束态 **142** 篇、起始态 143 篇（142 + 已删 1 篇 `host-restart.md`）；其自身 §7 的 MD 列合计亦为 **142**（`report-04.md:104-124` 逐行相加） | 磁盘 `find 2026-*/**/*.md` = 142；`report-04-file-inventory.json` 含已删文件共 143 条 `"path": …md` | 报告核心分母偏大 7 篇；「删 1 篇 Markdown、234 文件」的口径无法与 149 自洽 |
| S5（P2） | §7「合计」行混合单位：「有前置可删 17 项」+「无前置可删 2 项（已执行）」+「0 可删 9 个目录」= 28，超过 21 个目录，且前两项按文件计、第三项按目录计 | `report-04.md:125` | 台账无法自洽核算「剩余 21 个目录的阻碍分布」，建议分别标「文件项 / 目录」 |
| S4（P2） | `log.md` 把「独立复核」算进「14 份 `report-04-*.md`」，而复核报告在写入前并不存在；落地后目录内实为 15 份 | `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md:140,192` | 计数口径需要改为「14 份 lane 报告 + 1 份复核」 |

### 5.3 抽取的一处准确样本（说明子报告计数可靠）

`report-04.md:118` 记 `2026-12-01-02-preview-optimization` 为「3/3 篇 75 行」，对应 `report-04-preview.md:20-22` 的 19 + 41 + 15 = 75，与磁盘一致。

## 6 测试结果（任务项 5）

**本复核未执行 pytest**：本子 Agent 只有只读工具（`read`/`grep`/`find`/`ls`/`watchdog_diff`），没有 shell，因此不能运行 `python -m pytest`。以下区分「本复核静态复算」与「需 Supervisor 实跑」。

### 6.1 需 Supervisor 实跑（本复核无法替代）

```
.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m pytest tests/packaging -q -p no:cacheprovider
```

预期与风险点：
1. `test_maintained_markdown_links_resolve`：按 `test_document_navigation.py:16-44` 的规则静态复算，`docs/**`、`.agents/skills/**`、12 个活动 Feature 与 4 个入口文件中，**只有** S1 的两处 `](.)` 是可疑项（`report-02-a5-docs-system.md:182`、`report-04-v1-legacy.md:53`）。在 Windows 上大概率仍通过（尾点被规范化成父目录），**在 Linux/macOS 上应报 2 条断链**。这是本轮唯一可能导致该用例转红的具体点。
2. `test_feature_lifespan_skill_and_archive_logs_available`：依赖 `.agents/skills/feature-lifespan/SKILL.md` 与 `archive/{completed,abandoned,paused}/**/log.md`（`test_document_navigation.py:47-64`）。两者当前均为**未跟踪文件**（见 R1），干净检出必红。
3. `tests/packaging` 全量：`fits.emptyFolder` 失败与本轮无关，可确证——本轮工作树对 `locales/` 与 `frontend/` **零改动**（`watchdog_diff` 对两目录均返回 "No working-tree changes against reviewer-launch HEAD d9807baf"），而缺口本身在 HEAD：`frontend/src/features/nodes/sources/fitsSource.tsx:269` 使用 `t('fits.emptyFolder')`，`locales/zh/main.json` 与 `frontend/src/i18n/locales/zh/sidebar.json` 均无该词条。

### 6.2 本复核可确认的等效结论

- 活动 Feature 报告中的「`docs` 指向旧归档链接 0 条」：**已复核成立**（第 2.1 节）。
- 12 个新 Feature 六章节齐备：**已复核成立**（第 2.3 节）。
- 抽查锚点全部可解析：**已复核成立**（第 2.2 节 9 条）。
- 报告声称的「4 passed（多次）」在当前工作树上**无法由本复核实证**；结合 S1 与 R1，建议以 Supervisor 实跑结果为准，并在报告里区分「Windows 本机通过」与「跨平台可解析」。

## 7 提交前必办事项

**阻断（P1，必须处理）**

1. **R1｜门禁与 docs 链接依赖未跟踪文件**。`.agents/skills/feature-lifespan/SKILL.md`、`archive/completed/**`（9 篇 log）、12 个 `2026-12-06_*/log.md` 全为 `??`；而 `docs` 有 22 行链接指向 completed 日志，门禁用例要求 skill 文件存在。证据：`watchdog_diff` 的 untracked 清单 + `tests/packaging/test_document_navigation.py:47-64`。最小动作：提交时把四组文件纳入同一提交（`report-04.md:132` 的 P0 已识别，但 `report-04.md` §8.5 仍只写「未提交」，未把「门禁依赖它们」写成阻断）。
2. **R2｜`archive/2026-12-05-01-standardization/` 是唯一载体却未跟踪**。旧路径 `.agents/features/2026-12-05-01-standardization/{PRD,DEV,TEST,UI,NODE-ERRORS,PI-REVIEW}.md` 6 个 tracked 文件在工作树中已是 `D`（`watchdog_diff`），而 `archive/` 副本为 `??`；`2026-12-06_错误码与契约一致性/log.md:13,29,61` 与 `report-04-standardization.md:153` 都依赖它。最小动作：先把该目录纳入索引，再提交删除。
3. **R3｜阶段验收数字修正**。把 `report-04.md:11`、`:20` 的 79 改为与 `report-04-anchors.md:19-20,41` 一致的 77（或说明 79 中含 2 条由前序 lane 处理），并把 `report-04.md:11-12` 的 Markdown 篇数改为起始 143 / 结束 142（文件 237/234 保持）。同一处顺手修 `report-04.md:125`（S5）与 `log.md:140,192`（S4）。

**建议（P2，可随同一提交修）**

4. **S1｜消除两处 `](.)`**：`report-02-a5-docs-system.md:182`、`report-04-v1-legacy.md:53` 改为「解析 Markdown 链接语法」等文字表述，去掉跨平台不稳定因素。
5. **S2｜`docs/integrations/mcp.md:13` 的 Host/Origin 描述**按 `astrophoto/api/security.py:23-38` 收紧措辞（或改为指向实现行）。
6. **S3｜为 6 个无入口 Feature 补一条 docs 链接**：最省事的是在 `docs/product/场景/素材设备预设与项目.md:5`、`docs/domains/assets.md`（导入段）、`docs/development/standardization.md`（错误码段）各加一处链接；`V1遗留收尾`/`节点双语与命令面`/`契约治理索引` 可由对应完成归档或治理页带出。

## 8 未覆盖

1. **未运行任何测试/构建/宿主**：`pytest`（含本任务指定的两条命令）、`ruff`、`pnpm typecheck/lint/test/check:*`、8188 真实宿主、真实 Siril、MCP 客户端全部未执行；第 6 节的链接结论为**按测试源码静态复算**，非运行结果。
2. **未执行 git 写/读命令**：`git ls-files`、`git log --oneline -1 --`、`git stash list`、`git diff --stat` 均无工具可用。跟踪状态取自 `watchdog_diff` 的 `deleted file mode 100644`（tracked 未暂存删除）与 untracked 清单；「可由 `git show HEAD:` 恢复」据此推断，未实跑；`host-acceptance.py`/`host-child.py` 的 SHA-256 值未复算（只做逐字内容比对）。
3. **`21,214` / `20,881` 行等总行数未核**：逐文件 `lines` 相加成本过高，只抽核了 `report-04.md:104-124` 每行的「文件/MD」列与 `12-01-02` 的 75 行。
4. **`report-04-*.md` 的 14 份子报告只读了 4 份全文**（`anchors`、`closeout-equipment-arch` 局部、`preview`、`siril` 局部）与其余的关键段；各 lane 的「通读 X/Y 篇」自评未逐项复核。
5. **`docs` 改动只逐行读了 8 个文件**（`domains/{assets,equipment,node-list,siril,storage,workflow}.md`、`product/{requirements,extension/overview}.md`、`integrations/mcp.md`），其余 30 个改动文件只看了 stat 与关键串；场景页 4 篇仅检索式核对。
6. **未判定产品选择**：`phase-04-decisions.md:142` 的「主帧就是主帧」是否允许转换、1/16 与统一倍率的实施顺序、治理 4 条偏差，均属用户决定，本复核只核对「文档现状与代码一致」，不表态。
7. **未验证真实前端行为**：预览倍率是否在真实画布按预期持久化、设备表单折叠空缺、统一导入入口形态，均只读代码，未开宿主界面。

---

### 交付回复（给主 Agent）

- **阻断项 3**（R1 门禁/docs 依赖未跟踪文件与 skill；R2 标准化归档唯一载体未跟踪而旧路径已删；R3 验收数字 79≠72+5、MD 149/150 与磁盘 142/143 冲突）。
- **建议项 5**（S1 两处 `](.)` 跨平台不稳定；S2 `docs/integrations/mcp.md:13` Host/Origin 表述严于实现；S3 6 个新 Feature 无 docs 入口；S4 `report-04-*.md` 计数含未落地的复核；S5 §7 合计行单位混用）。
- **事实抽查准确率**：18 条中 17 条准确（94%），1 条不准确（S2），0 条「无法核实」（另列 3 条属数值核对，见 §5）。
- **测试结果**：本复核无法运行 pytest（无 shell）；静态复算显示文档链接除 S1 外全部可解析、12 个 Feature 六章节齐备、9 个锚点成立；`fits.emptyFolder` 已确证与本轮无关（`locales/`、`frontend/` 零改动）。需 Supervisor 实跑两条命令确认。
- **最严重的 3 个问题**：①`archive/completed/**`、`.agents/skills/feature-lifespan/SKILL.md`、12 个新 Feature 日志均未跟踪，而 docs 链接与门禁都依赖它们——直接提交会在干净检出上断链并让 `test_feature_lifespan_skill_and_archive_logs_available` 失败；②`archive/2026-12-05-01-standardization/` 为唯一载体却未跟踪、旧路径 6 个 tracked 文件已删，提交顺序稍错即丢内容；③阶段验收数量不可复算（79 与 72+5=77、Markdown 149 与磁盘 142），使本阶段的自评数字无法被独立验证。