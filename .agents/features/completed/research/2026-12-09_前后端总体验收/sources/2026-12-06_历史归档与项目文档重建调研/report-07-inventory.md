# 第七阶段 V7 lane 报告：旧文件清单（237 条）承接核对与处置建议

## 0. 元信息与写权

| 项 | 值 |
| --- | --- |
| 任务入口 | [guide_prompt-phase-07.md](guide_prompt-phase-07.md) 工作四、已确认决定 5；[phase-07-lane-brief.md](phase-07-lane-brief.md) |
| 交付物 | 本报告（唯一写入文件） |
| 只读对象 | [report-04-file-inventory.json](report-04-file-inventory.json)、[report-06-references.md](report-06-references.md)、[report-06-evidence.md](report-06-evidence.md)、[report-05.md](report-05.md)、[report-04.md](report-04.md)、[report-06.md](report-06.md)、[report-06-inventory.md](report-06-inventory.md)、[log.md](log.md)、`check-06-references.py`、`.agents/features/**`、`docs/**`、`tests/packaging/**` |
| 未做 | 未删除、未改名、未改写清单或任何日志、docs、代码、测试；未 `git add`/`commit`/`reset`/`clean`；临时核验脚本只写入 `%TEMP%`，未入库 |
| Git 基线 | HEAD `d9807baf1a09e4c316ec3960fd224b04959b9551`（`main`）；开工 `git status --porcelain` 计 586 项（280 `??` / 294 `D` / 19 `M`），结束 593 项（280 `??` / 294 `D` / 19 `M`，按状态行计） |
| 路径约定 | 本报告出现的 `archive/2026-…`、`2026-11-22-01`～`2026-12-05-06`、`standardization/…` 均为历史标识：原目录已按验收场景拆分后退出，不是可访问路径，原文只经 `git show HEAD:<路径>` 读取 |

## 1. 完整阅读清单

| 文件 | 读取方式 |
| --- | --- |
| `guide_prompt-phase-07.md` | 全文（82 行） |
| `phase-07-lane-brief.md` | 全文（49 行） |
| `report-06-references.md` | 全文（326 行）：§2 方法、§3 固定基线、§5 问题、§6 载体比较、§8 逐来源映射、§9 未覆盖 |
| `report-06-evidence.md` | 全文（79 行）：§3 恢复清单、§3.4 完整性口径、§4 明确声称已给清单加 `_note` |
| `report-05.md` | 全文（221 行，含 §5 源→目标映射、§6 附件处置、§7 验证） |
| `report-04.md` | 全文（146 行，含 §0 分母与 §7 逐目录台账） |
| `report-06.md`、`report-06-inventory.md` | 全文：状态台账、证据文件 119 → 130、测试数字 |
| `log.md` | 全文（330 行）：S9/S10 的测试与恢复数字、第六阶段关键变化、清单相关影响文件行 |
| `report-04-file-inventory.json` | 解析全量（237 条；逐条读 `path`/`bytes`/`lines`/`dir`） |
| `check-06-references.py` | 读 `check_manifest` 与汇总输出段，确认清单只被"按名称计数"，无功能依赖 |

按本 lane 任务只做清单侧核对；未通读 143 篇旧 Markdown 正文（见 §12）。

## 2. 方法与命令（含退出码）

### 2.1 清单自身核对

```sh
python -c "import hashlib,json
p='.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-file-inventory.json'
b=open(p,'rb').read()
print(len(b), b.count(b'\n'), hashlib.sha256(b).hexdigest(), hashlib.sha1(b).hexdigest(), hashlib.md5(b).hexdigest())
d=json.loads(b.decode('utf-8')); print(type(d).__name__, len(d), sorted({k for x in d for k in x}))
print('_note' in b.decode('utf-8'))"
# 以下为当时的 Git 核对命令和结果，保留历史路径。
git ls-files --error-unmatch ".agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-file-inventory.json"   # 退出码 1
git status --porcelain ".agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-file-inventory.json"          # 退出码 0，输出 "?? …"
```

### 2.2 固定基线与可读取性

```sh
git rev-parse HEAD                                                                    # 0
git ls-tree -d --name-only HEAD '.agents/features/archive/'                           # 0，22 个目录
for d in <22 个目录>; do git ls-tree -r --name-only HEAD -- ".agents/features/archive/$d" | wc -l; done   # 0，合计 242
git ls-tree -r --name-only HEAD -- '.agents/features/2026-12-05-01-standardization'   # 0，6 个文件
git ls-tree -r -l HEAD -- <每个旧目录>                                                # 0，取 blob SHA 与字节数
git cat-file -p <blob>                                                                # 0，取原文
git show HEAD:<旧路径>                                                                 # 0
```

### 2.3 逐项承接与引用核对（临时脚本，`%TEMP%`，未入库）

- **可读取性**：把 237 条 `path` 与 `git ls-tree -r HEAD` 的 248 条路径比对；不一致的 6 条按 `.agents/features/2026-12-05-01-standardization/<name>.md` 重新解析（别名映射）。
- **字节一致副本**：遍历工作树（排除 `.git`、`node_modules`、`.venv`、`reference`、`js`、`dist`、`.codegraph`、`__pycache__`、`.artifact`、`build`，并排除 22 个旧目录与标准化目录本身，共扫描 1 612 个文件），对每个文件计算 git blob SHA-1（`sha1("blob <len>\0" + bytes)`）与「换行归一后 SHA-1」（`\r\n`/`\r` → `\n`，按扩展名分组），与每条旧文件的 HEAD blob 比对。
- **区分度引用**：在 506 篇 Markdown（排除本 Feature 与 `reference/`）中检索 `<来源目录>/<文件名>`；命中记为 B。
- **唯一名引用**：仅在文件名在 237 条中唯一（`Counter(basename)==1`）时，检索裸文件名；命中记为 C。其余记为 D。
- **来源级引用**：检索 23 个来源目录全名与 `YYYY-MM-DD-NN` 短号（全文用 `grep -rn`，无命中时 `grep` 退出码 1）。

### 2.4 载体比较（9/6 与 11/4 复算）

比较规则：`git show HEAD:<旧路径>` 原文与现文件都做换行归一（`\r\n`、`\r` → `\n`），再用 `difflib.unified_diff(..., n=0)` 逐行比较，并另算归一行级 SHA-1；同时记录原始字节数与换行归一后的行数。另用 4 种归一方案复算一致性上界：① 仅换行归一；② 换行归一 + 拼接相对路径深度归一（`(?:\.\./)+` → `../`）；③ 换行归一 + 全部 `../` 去除；④ 换行归一 + 去除「历史证据」说明行 + 去除 `../`。

### 2.5 复跑现有检查

| 命令 | 退出码 | 结果 |
| --- | ---: | --- |
| `check-06-references.py`（03:24 前） | **0** | 599 篇：失效链接 0、无效锚点 0、维护面待复查 0、`legacy manifests: 1` |
| `check-06-references.py`（03:31） | **1** | 605 篇：失效链接 **1**、无效锚点 0、维护面待复查 0、`legacy manifests: 1` |
| `pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`（03:31） | **1** | 1 failed / 3 passed |
| `pytest tests/packaging --collect-only -q` | **0** | 32 tests collected |
| `pytest tests/packaging -q -p no:cacheprovider` | **1** | 1 failed / 31 passed（`test_frontend_translation_keys.py::…public_dictionaries_only`，`fits.emptyFolder`） |
| `check-06-references.py`（03:39，写入本报告后） | **0** | 610 篇：失效链接 0、无效锚点 0、维护面待复查 0、`legacy manifests: 1` |
| `pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`（03:39） | **0** | 4 passed |

03:31 的第 1 条失效链接是**并行 lane 的在建文件**，与本 lane 和清单无关：

```text
.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-07-storage.md: report-07.md
```

`report-07-storage.md`（并行 lane，03:2x 写入）当时链接到尚未存在的主报告 `report-07.md`。主 Agent 在 03:38 写入 `report-07.md` 后，同一门禁在 03:39 回到 **4 passed（退出码 0）**，`check-06-references.py` 同时回到失效链接 0。本 lane 全程未写该文件、未改该链接；此处记录的是同一工作树的瞬时并发状态，不能归因于清单，也不能把 03:31 的失败当作“清单删除会断链”的证据。

## 3. 清单现状核对

| 项 | 实测 | 结论 |
| --- | --- | --- |
| 路径 | `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-file-inventory.json` | — |
| 字节数 | **49 698** | — |
| 行数（LF 计数） | 1 423 | — |
| SHA-256 | `bbf62e3d5939ee759599c9f95daa1a33c58cffd93ff12f902c29e1a6ef2ab3a8` | 本轮唯一权威摘要 |
| SHA-1 | `65b3b58135876221763411bff82a41be76c2330c` | 备查 |
| MD5 | `8db0b8a09aa23501032d4698b68f24dd` | 备查 |
| 顶层结构 | JSON 数组，**237** 元素，`path` 去重后仍 237 | 无外层对象，因此**不可能**存在"顶部 `_note`" |
| 每项键 | 恰为 `{path, bytes, lines, dir}` | 无 `sha`/`hash`/`md5` 等逐项哈希字段 |
| `lines` 空值 | 94 条为 `null`（全部是非 Markdown 附件），143 条为整数 | `lines` 只对 Markdown 有意义 |
| `dir` 取值 | 21 个 | 与 23 来源基线的差额见 §4 |
| 合计 | 字节 4 286 515、行 20 881 | 与 `report-04.md` §0「起始分母 21 目录 / 237 文件 / 143 篇 Markdown / 20 881 行」逐项一致，可确认清单是**第四阶段开工快照** |
| Git 状态 | `??`（未跟踪，`git ls-files` 退出码 1） | 删除后不可经 Git 恢复 |
| mtime | **2026-12-06 22:00:24**（本地） | 晚于第六阶段全部报告（12-07 02:23）与本次会话（12-07 03:2x）之前 → 文件自 12-06 22:00 起**未被写入** |

结论（三处与历史报告不一致）：

1. **不存在 `_note`**。`log.md:145`「修改｜`report-04-file-inventory.json`｜顶部加 `_note`」和 `report-06-evidence.md` §4「已在 JSON 顶部加 `_note`」均不成立：文件是数组，`_note` 字符串全文件 0 命中，mtime 也早于该声称的编辑时间。
2. **不存在逐项哈希**，与指南描述一致。
3. 条数 237、键集合与指南一致。

## 4. 分母对账：23 来源 / 248 文件 vs 21 来源 / 237 条

### 4.1 248 的构成（全部来自 `HEAD`，不依赖现存目录）

22 个 `archive/` 旧目录 242 文件 + `.agents/features/2026-12-05-01-standardization/` 6 文件 = **248**；去重 blob **232**（7 组重复，最大一组 7 个同内容文件）。现存旧目录 **0**（工作树全部为未提交删除，`git status` 为 `D`）。

### 4.2 差 11 的两部分组成

| 差额来源 | 文件数 | 精确清单 | 原因 |
| --- | ---: | --- | --- |
| JSON 未收录整个来源 | **6** | `2026-11-28-01-document-contract-governance/{PRD,DEV,TEST}.md`（3）<br>`2026-11-28-03-asset-node-simplification/{PRD,DEV,TEST}.md`（3） | 两个目录在第二阶段（2026-12-06）已删除，第四阶段生成清单时它们不在工作树；`report-04.md` §7 与 `report-05.md` §5 的 21 来源同样漏列 |
| JSON 未收录单个文件 | **5** | `2026-11-24-03-…/assets/DEEPSEEK-full-astrophoto-1.md`（0 B）<br>`2026-11-25-05-docs-reorganization/CLOSE.md`<br>`2026-12-05-03-library-integration/docs/full-implementation-plan.md`<br>`2026-12-05-03-library-integration/docs/three-tier-design.md`<br>`2026-12-05-04-modular-node-interface/DESIGN.md` | 均在前序阶段已删除（0 字节空文件、被替代文档、自述草案），故第四阶段开工快照不再含它们 |
| **合计** | **11** | — | 248 − 11 = 237 |

反向差 6 条：JSON 里 6 条标准化记录写成 `.agents/features/archive/2026-12-05-01-standardization/*`，该路径**在 HEAD 中不存在**（HEAD 在 `.agents/features/2026-12-05-01-standardization/*`，`git ls-tree -r HEAD -- '.agents/features/archive/2026-12-05-01-standardization'` 返回 0 条）。6 条内容与 HEAD 对应文件**换行归一后逐行相同**（`difflib` 0 差异），但字节数不同：

| 文件 | JSON bytes | HEAD bytes | 差 |
| --- | ---: | ---: | ---: |
| `PRD.md` | 6 457 | 6 397 | +60 |
| `DEV.md` | 14 989 | 14 985 | +4 |
| `TEST.md` | 8 786 | 8 707 | +79 |
| `PI-REVIEW.md` | 1 954 | 1 938 | +16 |
| `UI.md` | 14 558 | 14 333 | +225 |
| `NODE-ERRORS.md` | 4 509 | 4 509 | 0 |

即 JSON 量的是当时**未跟踪的工作副本**（CRLF 版本，合计 +384 B），不是 HEAD blob。这解释了两个口径为何不同，也界定了清单里唯一不可从 `d9807ba` 还原的数据（§10）。

### 4.3 逐来源对账表

`基线` 取自 `git ls-tree`，`JSON` 取自清单，`Δ` = 基线 − JSON；`A/B/C/D` 见 §6；`cite` 为 506 篇非本 Feature Markdown 中提及该来源全名的文件数，`短号` 为仅用 `YYYY-MM-DD-NN` 短号提及的文件数。

| 旧来源 | 基线 | JSON | Δ | A | B | C | D | cite | 短号 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-11-22-01-mcp-storage-init` | 35 | 35 | 0 | 28 | 0 | 0 | 7 | 18 | 0 |
| `2026-11-22-02-equipment-image-data-integration` | 26 | 26 | 0 | 14 | 0 | 1 | 11 | 19 | 0 |
| `2026-11-24-03-asset-equipment-storage-integration` | 54 | 53 | 1 | 45 | 0 | 0 | 8 | 15 | 0 |
| `2026-11-25-04-agent-asset-management` | 14 | 14 | 0 | 6 | 0 | 0 | 8 | 6 | 0 |
| `2026-11-25-05-docs-reorganization` | 8 | 7 | 1 | 0 | 1 | 0 | 6 | 15 | 0 |
| `2026-11-25-06-v1-legacy-remediation` | 8 | 8 | 0 | 1 | 1 | 0 | 6 | 15 | 0 |
| `2026-11-25-07-agent-knowledge-software` | 7 | 7 | 0 | 0 | 0 | 1 | 6 | 19 | 3 |
| `2026-11-27-01-contract-governance` | 11 | 11 | 0 | 4 | 0 | 3 | 4 | 12 | 0 |
| `2026-11-27-02-frontend-host-alignment` | 4 | 4 | 0 | 0 | 0 | 1 | 3 | 6 | 0 |
| `2026-11-28-01-document-contract-governance` | 3 | **0** | 3 | — | — | — | — | 1 | 0 |
| `2026-11-28-02-autostretch-node` | 7 | 7 | 0 | 3 | 1 | 0 | 3 | 115 | 0 |
| `2026-11-28-03-asset-node-simplification` | 3 | **0** | 3 | — | — | — | — | 0 | 1 |
| `2026-11-29-01-node-localization-follow-up` | 5 | 5 | 0 | 0 | 1 | 1 | 3 | 3 | 2 |
| `2026-12-01-01-library-equipment-http` | 4 | 4 | 0 | 1 | 1 | 0 | 2 | 5 | 0 |
| `2026-12-01-02-preview-optimization` | 3 | 3 | 0 | 0 | 2 | 0 | 1 | 1 | 0 |
| `2026-12-04-01-architecture-redesign` | 13 | 13 | 0 | 0 | 0 | 4 | 9 | **1** | 0 |
| `2026-12-05-01-data-directory-optimization` | 7 | 7 | 0 | 0 | 0 | 0 | 7 | 24 | 15 |
| `2026-12-05-01-standardization` | 6 | 6 | 0 | 4 | 1 | 1 | 0 | 15 | 24 |
| `2026-12-05-02-mcp-lifecycle` | 4 | 4 | 0 | 0 | 0 | 1 | 3 | 4 | 0 |
| `2026-12-05-03-library-integration` | 15 | 13 | 2 | 0 | 1 | 1 | 11 | 9 | 0 |
| `2026-12-05-04-modular-node-interface` | 4 | 3 | 1 | 0 | 2 | 0 | 1 | 3 | 0 |
| `2026-12-05-05-backend-architecture` | 3 | 3 | 0 | 0 | 1 | 0 | 2 | 5 | 0 |
| `2026-12-05-06-frontend-architecture` | 4 | 4 | 0 | 0 | 0 | 0 | 4 | 21 | 0 |
| **合计** | **248** | **237** | **11** | **106** | **12** | **14** | **105** | — | — |

## 5. 逐来源承接表（结论，非"报告声称"）

`承接方式` 是逐条核对得到的三种可复算事实之一，不引用阶段报告结论：

- **证据副本**：工作树内有字节相同（或换行归一后相同）的副本，`A` 列的来源位置就是证据所有者。
- **日志引用**：现活动/归档日志以「来源目录/文件名」或唯一文件名指认该文件。
- **仅 Git**：除 `git show HEAD:<路径>` 外无仓库内载体。

| 旧来源 | 证据所有者（实测样本） | 承接结论 |
| --- | --- | --- |
| `2026-11-22-01` | `2026-11-22_空数据根首建四个目录与两份配置/evidence/**`（28 条：`reviews/`、`host/d`、`host/o`、`RUN-001`、`RUN-003`）、`2026-12-06_素材导入与设备表单/evidence` | 附件 28/35 有字节副本；7 条 Markdown 记录仅 Git＋来源级引用（18 处）。`07_CLOSE.md` 记 44 份与 35 份的差额仍未查明（§9-3） |
| `2026-11-22-02` | `2026-11-22_设备五类档案新增与编辑保存/evidence`（`environment.md`、`host-pytest.xml`）、`2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence`（`storage-drive-root.png`） | 14 条有副本；`storage-path-conflict.png` 有**文字记录**（`storage-path-conflict-说明.md`，明确写原件不在仓库、脱敏约定）；`RUN-003/backend-integration.xml` 由日志记「未搬」；其余为仅 Git |
| `2026-11-24-03` | `2026-12-06_素材导入与设备表单/evidence/asset-import-run-001/`（19 件，含 `README.md` 索引）、`2026-11-24_导入页不选项目`、`2026-11-24_子帧组详情共享参数与只读单帧`、`archive/completed/feature/2026-11-24_复制导入按可读路径落盘/evidence/`（6 件已改名 `head-RUN-00x.txt`）、`2026-11-24_素材筛选分区按全库实际值` | 53 条中 45 条有副本（全部 37 张 PNG 里唯一无副本的 `storage-path-conflict.png` 属 11-22-02）；其余 8 条为记录级 |
| `2026-11-25-04` | [已放弃 Feature 的历史证据](../../../../../abandoned/research/2026-11-25_真实Agent联调可观测/evidence/)（6 件：2 JSON＋2 TXT＋1 PY＋`retest-hashes.json`） | 验收脚本与 JSON 唯一证据已入证据目录；记录级 8 |
| `2026-11-25-05` | `archive/completed/refactor/2026-11-25_文档知识权责入口与非空权威页`、`2026-11-25_文档区分历史规划与未验证` | 7 条记录级；无副本 |
| `2026-11-25-06` | `2026-12-06_V1遗留收尾/evidence/V1-AUDIT-台账.md`（1205 行，字节相同） | 1 条整文承接＋6 条记录级 |
| `2026-11-25-07` | `2026-12-06_契约治理索引/evidence/agent-knowledge-software/{TECH,CLOSE}.md`（第六阶段恢复） | 记录级：`2026-12-06_知识检索`、`用户记忆与个性化`、`工作流历史版本` 等；6 条仅 Git |
| `2026-11-27-01` | `2026-12-06_契约治理索引/evidence/architecture-investigations/`（4 份调查＋4 张截图，全部为第六阶段从 HEAD 恢复） | 附件全部入证据；4 条编号记录（`DEV.md`、`PRD.md`、`TEST.md`、`document-architecture-…`）仅 Git，靠 `2026-11-27_*` 12 篇日志的来源引用承载 |
| `2026-11-27-02` | `2026-11-27_Siril软件管理控件改用设计系统/evidence/DESIGN_SYSTEM.md`（正文未改，头部加迁移说明＋路径改写） | 3 条记录级 |
| `2026-11-28-01` | `archive/completed/refactor/2026-11-25_文档知识权责入口与非空权威页/log.md:13`（R2，已注明「该 PRD 现存 R1／R2，原文记 R4」） | **需求条目承接**（`PRD.md` R1 第一条）；`DEV.md` 的迁移核对表与未确定项、`TEST.md` 的检查清单仅 Git |
| `2026-11-28-02` | `2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md`（6 行路径改动）、3 份 SIRIL 证据、`2026-12-06_Siril候选能力` 等 115 篇引用 | 4 条唯一载体已入证据；`PRD/DEV/TEST` 记录级 |
| `2026-11-28-03` | 内容**逐字进入** `HEAD:.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md` 的 `R6 — 素材节点内容`（三行与原 `PRD.md` R1 完全一致），再由 `2026-11-28_来源节点移除手动路径入口/log.md:51` 提取为单场景 | 承接可复算：`git show HEAD:…</2026-11-28-02…/PRD.md> | sed -n '58,61p'` 与本案 `PRD.md` 逐行相同；`DEV.md`/`TEST.md` 的对应内容仅 Git |
| `2026-11-29-01` | `2026-12-06_节点双语与命令面/evidence/{COMMANDS,DECISIONS}.md`（各 1 行链接改文字） | 3 条记录级 |
| `2026-12-01-01` | `2026-12-01_路由断言与测试映射表/evidence/http-behavior.md`（字节相同，75 行） | 3 条记录级 |
| `2026-12-01-02` | `2026-12-06_预览倍率与快速预览`（唯一来源引用） | 3 条全部记录级；无副本 |
| `2026-12-04-01` | `2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md`（2 行路径改动）＋4 条 C 级引用 | **承接最薄**：10 条文档无逐条载体（§9-1） |
| `2026-12-05-01-data-directory` | 24 篇日志＋15 处短号引用 | 7 条记录级 |
| `2026-12-05-01-standardization` | 4 份证据（`standardization-{PRD,DEV,TEST,PI-REVIEW}.md`）＋`standardization-UI.md`＋`NODE-ERRORS.md`（另一 Feature） | 6 份唯一载体全部保全 |
| `2026-12-05-02` | `2026-12-06_MCP客户端连接与安装验收` 等 4 篇 | 4 条记录级 |
| `2026-12-05-03` | `2026-12-05_参数变更保留校准绑定`、`archive/abandoned/research/2026-12-05_浏览器预检读取FITS片段`、`archive/completed/feature/2026-12-05_校准批量绑定与部分失败` 等 | 11 条文档仅 Git（§9-2） |
| `2026-12-05-04` | `2026-12-06_节点接口单轨迁移`、`2026-12-06_V1遗留收尾`（2 条 B 级） | 决定原文（`PRD.md:30-34`）在日志中被引用；文件本身仅 Git |
| `2026-12-05-05` | `2026-12-06_路由声明收敛为显式执行方式`（引 `DEV.md` 阶段 4） | 2 条记录级 |
| `2026-12-05-06` | 21 篇日志的来源引用 | 4 条记录级 |

## 6. 237 条逐项核对结果

### 6.1 分类（按扩展名）与承接层级

`A` = 仓库内有字节相同或换行归一后相同的副本；`B` = 以「来源目录/文件名」被现日志指认；`C` = 文件名在 237 条中唯一且被现日志以裸名指认；`D` = 无以上任一载体，仅 `git show HEAD:` 可取回。

| 类型 | 条数 | A | B | C | D | 说明 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Markdown 需求/记录 | 143 | 15 | 12 | 13 | 103 | 15 条是整文入证据的载体；其余靠场景日志的需求条目＋Git |
| 截图 PNG | 37 | 36 | 0 | 1 | 0 | 唯一未入证据的 `storage-path-conflict.png` 有文字记录（脱敏约定） |
| JSON 测试输入/回执 | 23 | 22 | 0 | 0 | 1 | 未入证据的 `DEV_117_REVIEW_INPUTS.json` 无任何引用 |
| 文本记录 TXT | 13 | 13 | 0 | 0 | 0 | 全部有副本（含改名的 `head-RUN-00x.txt`） |
| JUnit/XML | 12 | 11 | 0 | 0 | 1 | 未入证据的 `RUN-003/backend-integration.xml`，日志已记「未搬」 |
| 验收脚本 PY | 6 | 6 | 0 | 0 | 0 | [已放弃 Feature 的历史证据](../../../../../abandoned/research/2026-11-25_真实Agent联调可观测/evidence/) |
| SHA-256 基线 | 2 | 2 | 0 | 0 | 0 | `snapshot-before.sha256`、`media-check-script.sha256` |
| 补丁 PATCH | 1 | 1 | 0 | 0 | 0 | `REVIEW-001_diff.patch` |
| **合计** | **237** | **106** | **12** | **14** | **105** | — |

对上表的核对口径说明：

- 副本判定用 git blob SHA-1 与「按扩展名分组的新行归一 SHA-1」，因此 `snapshot-before.sha256`（27 796 B）这类纯文本可判等，PNG 只判原始字节。
- 31 条 PNG 存在**多对一**（旧文件本身重复，最大一组 7 个同内容）——`Image-Result-saves-the-same-image-result-model.png` 是 6 条旧截图的目标，故"条数"不等于"不同内容数"。
- `D` 的 105 条不是"内容丢失"：全部可从 `d9807ba` 取回（§3、§6.3），且 103 条 Markdown 的**需求级**内容已被相应来源的场景日志承接（每来源 `cite` 列 >0，唯 11-28-03 用短号）。

### 6.2 三处与第六阶段结论不同的实测

| 第六阶段结论 | 实测 | 影响 |
| --- | --- | --- |
| `report-06-references.md` §6：「248 个旧文件中**没有一份**在仓库内有字节相同的副本（SHA-1 全等 0/232 blob）」 | 该结论**只对 HEAD 跟踪内容成立**（HEAD 中非旧文件共享旧 blob 数为 0）；工作树中 **102 条**（换行归一后 106 条）有字节相同副本，全部是第五、六阶段迁入的**未跟踪** `evidence/` 文件 | 若按旧结论理解，"逐篇承接只有 15 份"会严重低估：附件类 94 条中 91 条已有副本 |
| `report-06-evidence.md` §4 / `log.md:145`：清单已加 `_note` | 无 `_note`，mtime 停在 12-06 22:00 | 该"已办"项实际未办 |
| `report-06-references.md` §5.4：「237 条路径现在全部不存在」 | 成立（工作树 237 条全为 `D`），但**全部存在于 `d9807ba`**，且 6 条需按新父目录解析 | 清单是失效地址表，但不是内容损失 |

### 6.3 可读取性

237 条全部可从 `HEAD` 读到：231 条路径与 `HEAD` 完全一致，6 条标准化记录按 `.agents/features/2026-12-05-01-standardization/` 解析（换行归一后逐行相同）。因此"来源无法核对"只发生在条数与内容层面（§9-3），不在可读取层面。

## 7. 15 份具名唯一载体比较表（复算）

| # | 旧文件（HEAD） | 现位置 | 行数 旧→新 | 字节 旧→新 | 归一行级差异 | 判定 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | `2026-11-25-06/AUDIT.md` | `2026-12-06_V1遗留收尾/evidence/V1-AUDIT-台账.md` | 1205→1205 | 186 025→186 025 | 0 | 字节相同 |
| 2 | `2026-12-01-01/assets/http-behavior.md` | `2026-12-01_路由断言与测试映射表/evidence/http-behavior.md` | 75→75 | 15 571→15 571 | 0 | 字节相同 |
| 3 | `2026-11-28-02/SIRIL-CLI-AUDIT.md` | `2026-11-28_CLI帮助快照缺失与重建/evidence/` | 170→170 | 4 771→4 771 | 0 | 字节相同 |
| 4 | `2026-11-28-02/SIRIL-NODE-INVENTORY.md` | `2026-11-28_逐项核对CLI后再适配节点/evidence/` | 264→264 | 24 980→24 980 | 0 | 字节相同 |
| 5 | `2026-11-28-02/SIRIL-CALIBRATION-PROPOSAL.md` | `2026-11-28_校准批量专用选项取舍/evidence/` | 36→36 | 4 161→4 161 | 0 | 字节相同 |
| 6 | `standardization/PRD.md` | `2026-12-06_标准化历史验证台账与Pi审查缺口/evidence/standardization-PRD.md` | 72→72 | 6 397→6 457 | 0 | 仅换行（CRLF→LF） |
| 7 | `standardization/DEV.md` | 同上 `standardization-DEV.md` | 151→151 | 14 985→14 989 | 0 | 仅换行 |
| 8 | `standardization/TEST.md` | 同上 `standardization-TEST.md` | 92→92 | 8 707→8 786 | 0 | 仅换行 |
| 9 | `standardization/PI-REVIEW.md` | 同上 `standardization-PI-REVIEW.md` | 16→16 | 1 938→1 954 | 0 | 仅换行 |
| 10 | `2026-11-27-02/assets/DESIGN_SYSTEM.md` | `2026-11-27_Siril软件管理控件改用设计系统/evidence/DESIGN_SYSTEM.md` | 89→91 | 14 425→14 619 | +30/−28 | 迁移说明 2 行＋26 行相对深度＋3 处已移动源码路径＋1 条 docs 链接改指 `docs/development.md`；正文语义未改 |
| 11 | `2026-11-28-02/GOAL.md` | `2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` | 2430→2430 | 287 326→289 826 | +6/−6 | 4 行路径深度＋2 处失效源码路径改文字（「现已不存在」） |
| 12 | `2026-11-29-01/COMMANDS.md` | `2026-12-06_节点双语与命令面/evidence/COMMANDS.md` | 132→132 | 7 570→7 528 | +1/−1 | 同目录 `TEST.md`/`DEV.md` 链接改文字 |
| 13 | `2026-11-29-01/DECISIONS.md` | 同目录 `evidence/DECISIONS.md` | 51→51 | 10 532→10 571 | +1/−1 | 同上 |
| 14 | `standardization/UI.md` | `…标准化历史验证台账与Pi审查缺口/evidence/standardization-UI.md` | 225→225 | 14 333→14 625 | +1/−1 | `NODE-ERRORS.md` 链接改文字＋副本位置 |
| 15 | `standardization/NODE-ERRORS.md` | `2026-12-06_节点失败单次提示与节点内错误详情/evidence/NODE-ERRORS.md` | 51→51 | 4 509→4 620 | +1/−1 | `UI.md` 行锚链接改文字 |

### 7.1 9/6 与 11/4 的复算结论

| 口径 | 完全相同 | 有改动 | 复算命令结果 |
| --- | ---: | ---: | --- |
| 原始字节相等 | **5** | 10 | 上表第 1–5 行 |
| 换行归一后逐行相等（`difflib` 0 差异，归一行级 SHA-1 相等） | **9** | **6** | 第 1–9 行；与 `report-06-references.md` §6 的 9/6 **一致** |
| ① 仅换行归一 | 9 | 6 | 与上同 |
| ② 换行 + 路径深度归一（`(?:\.\./)+`→`../`） | 9 | 6 | DESIGN_SYSTEM 仍有 4 行实质差异 |
| ③ 换行 + 去除全部 `../` | 9 | 6 | 同上 |
| ④ 换行 + 去「历史证据」说明行 + 去 `../` | 9 | 6 | 同上 |

结论：`report-06-references.md` §6 的「9 份相同 / 6 份仅改路径或说明」**可复算且正确**；`report-06.md`（§1 未给该数字）与 `report-06-evidence.md` §3.4 的「换行归一后 **11** 份完全相同，**4** 份只改了迁移说明或失效链接」**在 4 种归一口径下都无法复现**。11 与 4 的数值恰好等于 `report-06-evidence.md` §3.4 同段另一句「本轮恢复的 **11** 个文件」与 15−11=4，判断该组数字是从"恢复文件数"误植到"载体比较"，而不是另一次比较的结果。历史报告不覆盖；更正登记于此。

补充：第六阶段的"15 份载体"清单本身不完整——上表之外还有第 16 份整文迁移 `2026-12-04-01/docs/first-acceptance-story.md → 2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md`（2 行路径改动），以及 `reviews/REVIEW-001_code_state.md`、`REVIEW-001_postfix_code_state.md`、`RUN-003/environment.md`、`DEEPSEEK-2026-11-24-TC-018{,-current}.md` 等整文副本。这解释了 §6.2「A 列 15 条 Markdown 副本 ≠ 15 份载体」的差额。

## 8. 当前引用核对

| 项 | 结果 |
| --- | --- |
| 指向清单的 Markdown 链接 | **0**（`grep` 的 Markdown 链接模式无匹配，退出码 1） |
| 提到清单的纯文本 | 本 Feature 的 `log.md`、`report-04*`、`report-06*`、`guide_prompt-phase-07.md` 等 20+ 处，均为历史载体内的台账说明，不是可打开地址 |
| 读取清单的代码 | 仅 `check-06-references.py:29` 的注释与 `check_manifest()` 的**按名计数**（`*.json` 中含旧来源名的条数），无结构化解析、无断言依赖 |
| 删除后的影响 | `check-06-references.py` 的 `legacy manifests` 由 **1 → 0**；失效链接/锚点/历史标识计数不受影响（清单内 `"path"` 行不计入 Markdown 扫描） |
| 删除后断链数 | 0（现无任何链接指向它）；若第六阶段报告里"链接到清单"之类的表述存在，本轮实测为 0，故无需改链接 |
| 旧路径当前是否被当入口 | `check-06-references.py` 03:24 快照：维护面待复查 **0**、指向旧来源的链接 **0**、无效锚点 **0**（第六阶段登记的 8+7 处已被并行 lane 修正） |

## 9. 未承接内容与阻碍（精确）

### 9-1 `2026-12-04-01-architecture-redesign`：10 条文档无逐条载体（承接最薄）

- 事实：13 文件 2 350 行；`A=0`、`B=0`、`C=4`、`D=9`；506 篇非本 Feature Markdown 中提及该来源目录的只有 **1** 篇（`2026-12-04_首轮端到端验收前端轮/log.md:37` 的证据搬迁行）。
- `grep -rln` 对 `migration-00-coordination`、`module-architecture`、`storage-design`、`tech-stack`、`logging-design` 全部 **0 命中**（退出码 1），即这 5 篇在仓库内无任何承接记录；`requirements.md`、`architecture.md`、`repository-structure-plan.md`、`first-acceptance-story.md` 仅以裸名被引用（C 级，其中 `docs/architecture.md`/`docs/requirements.md` 的命中含同名新页，属弱信号）。
- `report-04.md` §7 已登记该来源「8 项『结论已迁、理由无落点』」，与本轮实测一致：**结论在 `docs/` 有落点，设计理由只有 Git 历史**。
- 阻碍性质：不影响清单删除（清单也不保存正文），但属于"有价值内容未逐项承接"。处理方式二选一：(a) 从 `d9807ba` 恢复 5 篇到证据目录（第六阶段对同类材料已用过该办法）；(b) 明确接受"仅 Git 历史"，与第六阶段对 233 个文件的处置一致。

### 9-2 `2026-12-05-03-library-integration`：11 条文档依赖合并链

- 事实：15 文件（JSON 13，含 2 个已删）；`A=0`、`B=1`、`C=1`、`D=11`；`grep` 对 `seven-step-inventory`、`staged-recommendation` 等 `docs/` 名 **0 命中**。
- `report-04.md` §7 记「可删 7（`docs/`，需先改 44 处互链）」「7 条已确认规则 docs 无承载」；本轮实测该来源只在 4 篇日志中出现（`2026-12-05_参数变更保留校准绑定`、`archive/abandoned/research/2026-12-05_浏览器预检读取FITS片段`、`archive/completed/feature/2026-12-05_导入辅助仅按文件名`、`archive/completed/feature/2026-12-05_校准批量绑定与部分失败`），承接链要经过已删除的合并日志。
- 与 9-1 同类：结论级承接存在，逐文件承接不存在。

### 9-3 `2026-11-22-01`：来源自身条数无法核对（44 与 35）

- `git show HEAD:.agents/features/archive/2026-11-22-01-mcp-storage-init/07_CLOSE.md` 第 35 行：「移动前后核对全部 **44** 份文件的 SHA-256 一致」；`HEAD` 实有 **35** 份，JSON 也记 35 份。
- 结论：9 份文件在归档时被声称存在但从未进入 Git，**无法从仓库核对**（`git rev-list --all -- <路径>` 亦无历史）。这属"来源无法核对"，不属清单的过错，但应在摘要中保留该事实。

### 9-4 无任何载体的两条附件

| 文件 | 现状 |
| --- | --- |
| `2026-11-22-02/assets/test-runs/RUN-003/backend-integration.xml` | 未入证据；`2026-11-24_复制导入按可读路径落盘/log.md:40` 明确记「未搬…与组合、校准、直传场景共享，留在旧目录」——但旧目录已删除，该表述现在是**不可执行地址** |
| `2026-11-22-02/DEV_117_REVIEW_INPUTS.json` | 未入证据，且 506 篇 Markdown 无任何提及，仅 `git show` 可读 |

### 9-5 并发写入

- `report-04-file-inventory.json`：mtime 2026-12-06 22:00:24，SHA-256 在本 lane 开工与结束两次计算一致 → **无并发写入**。
- 同一工作树存在并行 lane：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-storage.md`（03:2x 新建）曾含一条指向尚不存在的 `report-07.md` 的链接，致 `test_document_navigation.py` 03:31 为 1 failed / 3 passed、`check-06-references.py` 退出码 1；主 Agent 03:38 写入 `report-07.md` 后，两项在 03:39 分别回判 4 passed 与退出码 0。该文件不属本 lane 写权范围，全程未改动。
- 写权范围核对：本 lane 唯一写入是 [report-07-inventory.md](report-07-inventory.md)；清单 SHA-256 在开工与结束两次计算一致（§3），无被覆盖风险。

## 10. 清单处置建议（未执行删除）

### 10.1 可清理性判断

| 判据 | 结果 |
| --- | --- |
| 清单是否含不可重建信息 | 237 条路径、字节、行数均可从 `d9807ba` 重建（231 条同路径；6 条改父目录；字节用 `git cat-file -s`、行数用换行计数）。**唯一例外**：6 条标准化记录的 `bytes`（合计比 HEAD 多 384 B，§4.2），来源是已不存在的未跟踪副本 |
| 是否有链接依赖 | 无（0 条 Markdown 链接） |
| 是否有代码依赖 | 无（仅注释与按名计数） |
| 有价值内容是否已承接 | 106/237 有仓库内副本，12/14 有日志指认，105 条依赖场景日志的需求条目 + Git；其中 9-1、9-2 两簇只剩"仅 Git"，9-4 两条附件无载具 |
| 结论 | **清单本身可清理**（技术上无独有信息、无引用、无代码依赖）；但按指南「任何有价值内容尚未确认承接时保留原清单」，9-1／9-2／9-3／9-4 需先由主 Agent（必要时用户）给出"恢复 / 接受仅 Git 历史"的决定 |

### 10.2 建议摘要（供主 Agent 在处置时直接采用；建议写入本 Feature 的 `log.md` 或 `report-07.md`，不整体复制 237 条路径）

```text
旧文件清单摘要（2026-12-07，第七阶段 V7 lane 核对）
- 来源：23 个旧目录（22 个 `.agents/features/archive/` + `.agents/features/2026-12-05-01-standardization/`），248 个文件，232 个不同 blob。
- 清单快照：21 个来源 / 237 条路径（Markdown 143、PNG 37、JSON 23、TXT 13、XML 12、PY 6、SHA-256 2、PATCH 1），合计 4,286,515 B / 20,881 行；缺 2 个来源（11-28-01、11-28-03，共 6 文件）与 5 个已删文件（共 11 之差）。
- 原清单 SHA-256：bbf62e3d5939ee759599c9f95daa1a33c58cffd93ff12f902c29e1a6ef2ab3a8（49,698 B，1,423 行）；SHA-1 65b3b58135876221763411bff82a41be76c2330c。
- 核对依据：Git HEAD d9807ba 全量比对（237 条全部可读，231 条同路径 + 6 条改父目录）；工作树字节副本 102 条（换行归一后 106）；日志指认 26 条；其余 105 条仅 Git 历史，其中 2026-12-04-01 与 2026-12-05-03 两簇只剩结论级承接。
- 恢复方式：`git ls-tree -r d9807ba -- <旧目录>`、`git cat-file -s <blob>`、`git show d9807ba:<路径>`。
- 说明：本摘要不能还原逐条明细（237 行的 path/bytes/lines 三元组）；逐条数据只能经上述 Git 对象重算，6 条标准化记录的 bytes 为当时未跟踪副本的字节数，已无法重算。
- 遗留（与本清单无关但须一并登记）：2026-11-22-01 的 `07_CLOSE.md` 记 44 份、实有 35 份；`RUN-003/backend-integration.xml` 与 `DEV_117_REVIEW_INPUTS.json` 无仓库内载体。
```

### 10.3 若决定保留

保留时不要再用它当可访问地图：它列出的 237 条路径在工作树全部为 `D`。第六阶段建议的"文件头注明历史清单"在该文件上无法执行（顶层是数组，加 `_note` 会改变结构与所有读取方），可选做法是另写同名 `.md` 说明页，或在 `log.md` 的处置行内注明（推荐后者，改动面最小）。

## 11. `log.md` 两处数字复算

### 11.1 「恢复 13 份」 vs 报告 11 份

| 出处 | 数字 |
| --- | --- |
| `log.md` S10「从 HEAD 恢复 13 份唯一载体」 | 13 |
| `log.md` 第六阶段关键变化「恢复…13 份（契约调查 4 份 + 截图 4 张 + 测试计划 1 份 + `TECH.md`/`CLOSE.md` + 旧清单标注）」 | 13，但其自身分解为 4+4+1+2+1 = **12** |
| `report-06-evidence.md` §3.4「本轮恢复的 11 个文件（3.1 的 8 个 + 3.2 的 1 个 + 3.3 的 2 个）」 | 11 |
| `report-06.md` §2「`evidence/` 文件 119 → 130，+11（8 份契约调查/截图、2 份 `TECH.md`/`CLOSE.md`、1 份测试计划）」 | 11 |
| 磁盘实测 | `2026-12-06_契约治理索引/evidence/architecture-investigations/`：4 md + 4 png = **8**；`…/evidence/agent-knowledge-software/`：`TECH.md`、`CLOSE.md` = **2**；`2026-12-06_素材导入与设备表单/evidence/TEST_PLAN-2026-11-24.md` = **1**。合计 **11 个文件** |

结论：**11 正确，13 不成立**。13 既不等于实际文件数（11），也不等于其自身分解（12，且其中「旧清单标注」不是恢复文件而是对 JSON 的修改，而该修改实际未发生）。建议把 `log.md` S10 与关键变化的 13 改为 11，并删除"旧清单标注"这一未发生项。

### 11.2 packaging「30 passed / 1 failed」 vs 「31 passed / 1 failed」

| 出处 | 数字 |
| --- | --- |
| `log.md` S9（第六阶段文档整理）、第六阶段关键变化 | 30 passed / 1 failed |
| `log.md` S6/S7/S8（第三至五阶段）、`report-04.md`、`report-06.md` §1 | 31 passed / 1 failed |
| 实测：`pytest tests/packaging --collect-only -q` | **32 tests collected** |
| 实测：`pytest tests/packaging -q -p no:cacheprovider` | **1 failed, 31 passed**（`test_frontend_translation_keys.py::test_public_frontend_literal_keys_use_public_dictionaries_only`，缺 `fits.emptyFolder` 英文条目） |
| HEAD 版本用例数 | `git show HEAD:tests/packaging/*.py` 的 `def test_`：7+6+4+2+2+4+2+2 = 29；`test_contents.py` 有 4 例参数化（+3）= 32；与工作树相同 |

结论：**31 passed / 1 failed 正确，30/1 不可复现**。30+1=31 需要收集到 31 个用例，而 `tests/packaging` 在 HEAD 与工作树都产生 32 个（第六阶段只改写了两个测试的函数体与断言，未改变用例数：`test_document_navigation.py` 4 个、`test_api_inventory.py` 7 个，前后一致）。S9 同时记录的「`test_api_inventory` 7 passed、`test_document_navigation` 4 passed」与 30 passed 也自相矛盾（其余文件 20 passed，7+4+20=31）。按此，`log.md` S9 与关键变化的 30 应改为 31；`fits.emptyFolder` 缺口本身属实且为 HEAD 既有，不属本 lane 修复范围。

## 12. 未覆盖范围

1. 未逐字通读 143 篇旧 Markdown 正文。"有价值内容是否承接"的判断依据是：整文副本、日志指认、来源级引用三类可复算信号，加上对 9-1／9-2／9-3／9-4 四个异常簇的人工核查；未做逐篇语义等价性论证。
2. 未核对 JUnit XML 的用例内容、PNG 的画面内容（与第六阶段限制相同）；`report-05.md` §6 的附件批次大小/张数未复算。
3. 未验证 `2026-12-05-01-standardization` 6 条 JSON 路径当时是否真位于 `.agents/features/archive/`（该未跟踪副本已删除，只能由字节差反推）。
4. 未核对 `report-05.md` §5 的场景计数（活动/completed/abandoned 分配）本身；本 lane 只核对"来源→日志"的可追溯性，未复核每个场景的验收状态。
5. 未运行 ruff、pnpm、真实宿主、真实 Siril；`tests/packaging` 的 1 failed 为既有翻译缺口，未修。
6. `check-06-references.py` 在 03:31 的 1 条失效链接来自并行 lane 在建文件，非本 lane 修复范围，未修也未据此下结论。

## 13. 执行披露

- 目标模型 `opencode-go/deepseek-v4.1-flash`、推理等级 `high`；本 lane 为单个子 Agent 顺序执行，无法自证运行标识，按派发配置披露。无并发子 Agent、无限流失败、无重试。
- 开始 03:2x、结束 03:3x（本地时间）；期间同工作树上有并行 lane 写入（`report-07-storage.md`）。所有计数带时间点，`check-06-references.py` 的两次结果差异即并行写入所致。
- 本 lane 只新增本文件；未删除、未改写清单与任何既有文件，未暂存、未提交。
