# 第六阶段 V4 lane 报告：固定旧来源基线与引用检查重写

## 0. 元信息与执行披露

| 项 | 值 |
| --- | --- |
| 任务入口 | [log.md](log.md) → [guide_prompt-phase-06.md](guide_prompt-phase-06.md) → [phase-06-lane-brief.md](phase-06-lane-brief.md)；本 lane 为「工作三：固定来源清单 + 重写引用检查脚本」 |
| 交付物 | 本报告 + [check-06-references.py](check-06-references.py)（新增，唯一改动文件） |
| 目标模型 | `opencode-go/deepseek-v4.1-flash`，推理等级 `high`；本 lane 为单个子 Agent 顺序执行，无法自证运行标识，按派发配置披露 |
| 失败与重试 | 无。未出现限流、崩溃或重发；无并发 lane 内并行 |
| Git HEAD | `d9807ba`（`main`）；未提交、未暂存；`git status` 开工 528 项变更（含阶段 4/5/6 未提交工作树） |
| 执行时间 | 2026-12-07 01:52–02:12（本地），收尾快照 02:09:27 |
| 写权边界 | 只写 `check-06-references.py` 与 `report-06-references.md`；未改 `docs/`、`AGENTS.md`、`.agents/skills/`、任何 Feature 日志、`tests/**`、业务代码、依赖。临时核验脚本写到 `%TEMP%` 并在使用后不再保留于仓库 |
| 并行影响 | 执行期间有并行的 docs lane 正在重写 `docs/`（`docs/README.md` mtime 01:58 → `docs/modules/*.md` 02:05 → 02:07 完成）。本报告的「现行断链/锚点」数字是时间点快照，见 §5.5 |

## 1. 任务与范围

### 1.1 完整阅读

| 文件 | 说明 |
| --- | --- |
| [phase-06-lane-brief.md](phase-06-lane-brief.md) | 第六阶段统一约束、事实基线、允许写入范围 |
| [guide_prompt-phase-06.md](guide_prompt-phase-06.md) | 第六阶段主指南（工作三指定本 lane 的交付要求） |
| [check-05-references.py](check-05-references.py) | 被重写的第五阶段脚本，逐行读过：旧实现从 `archive/` 现存目录动态取名，旧目录归零后该检查退化为空集 |
| [report-05.md](report-05.md) | §5 源→目标映射、§6 附件处置、§7 验证记录 |
| [report-04.md](report-04.md) | §7 的 21 个旧目录逐目录台账、§5 删除记录 |
| `.agents/skills/feature-lifespan/SKILL.md` | 日志六章节与「影响文件／关键变化」记录契约 |
| [guide_prompt-phase-06-docs.md](guide_prompt-phase-06-docs.md)（前 60 行） | 只为解释并行 docs lane 的目标结构与它登记的同批断链 |
| [phase-06-docs-plan.md](phase-06-docs-plan.md)（前 60 行） | 同上；该文件由主 Agent/其他 lane 维护，本 lane 只读 |

### 1.2 按需检索（未通读）

- [log.md](log.md)：用 `grep` 定位 `11-28-01`／`11-28-03`／`合并来源`/`影响文件` 相关行（131、136–137、239 等），未逐行通读 52 KB 全文。
- `report-01*.md`、`report-02*.md`、`report-03*.md`、`report-04-*.md`：只按工具输出定位具体行，未通读。**这是本报告的主要未覆盖项**：对 788 处「报告正文未标记旧路径」的判定基于脚本规则，不是逐条人工语义复核。
- `report-05-*.md`（25 份）：未读；§3 的 23 个来源口径改用 `report-05.md` §5＋`report-04.md` §7＋`git ls-tree HEAD` 三路交叉，不依赖子报告。

### 1.3 扫描范围（全量）

脚本每行都读取：入口 4 篇（`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`）、`docs/**/*.md` 17 篇、`.agents/skills/**/*.md` 21 篇、216 个其他活动 Feature 的 240 篇、`archive/**/*.md` 210 篇（209 份 `log.md` + 1 份证据 md）、本 Feature 92 篇，另检 `report-04-file-inventory.json`。合计 **584 个 md**，见 §4。

## 2. 方法与命令

### 2.1 脚本设计

[check-06-references.py](check-06-references.py) 三件独立能力：

1. **固定旧来源清单**（`LEGACY_SOURCES`，23 条）：不读现存目录，因此旧目录归零后检查不会退化。每条记录名称、旧根类型（`archive/` 或 `.agents/features/`）、文件数、report-05 §5 去向摘要。
2. **分类检查**：
   - Markdown 相对链接存在性（含 `[x]: path` 引用式定义、`<...>`、`"title"`、URL 解码、跳过 http/mailto/ftp/data）；
   - 标题锚点有效性（`slug()` 与 `tests/packaging/test_document_navigation.py` 完全一致，支持 `#L12-L34` 行锚）；
   - 纯文本旧路径：按「已标记历史标识」与「待复查」分桶，再按「维护面 / 历史载体」分面（维护面 = 入口、`docs/`、`.agents/skills/`、216 个其他活动 Feature；历史载体 = `archive/` 与本研究 Feature 的阶段报告）；
   - 旧路径短名形式（`2026-11-28-02/GOAL.md`）；
   - 机器清单（本 Feature 的 `*.json`）中的旧路径条数。
3. **正反例自检**（`--selftest`）：在临时目录建 6 个夹具文件，断言 9 条用例，不触碰仓库。

判定规则（写在脚本注释里，便于复核）：

- 「已标记历史标识」= 该行含 `历史/旧 Feature/旧目录/旧路径/旧记录/原路径/来源/归档/迁出/拆出/已删除/已退出/已迁移/已拆分/已移出/已失效/不再存在/移动｜/删除｜` 之一，**或**该行位于 `## 影响文件`／`## 关键变化` 节内（feature-lifespan 规定这两节就是历史记录）。
- 其余含旧名称的行一律进「待复查」，因为读者会把它当作可打开的地址。
- 退出码：`0` 无硬问题；`1` 存在失效链接或无效锚点；`2` 自检失败。

### 2.2 可复算命令

```sh
# 汇总（本报告 §4 的数据）
python .agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py
# 逐条清单（失效链接、锚点、历史标识、待复查、旧清单）
python .agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py --detail
# 逐文件计数（历史载体聚合表）
python .agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py --per-file
# 机器可读明细
python .agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py --json OUT.json
# 正反例自检
python .agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py --selftest
```

### 2.3 实跑记录（时间点快照）

| 时间 | 命令 | 退出码 | docs 篇数 | 失效链接 | 无效锚点 | 说明 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 01:59 | `check-06-references.py` | **1** | 48 | 25 | 11 | 并行 docs lane 已开始重写：`docs/README.md` 指向当时尚不存在的 `modules/*` |
| 02:02 | 同上 | **1** | 38 | 170 | 8 | 重写高峰期，大量链接指向已删/未建页面 |
| 02:06 | 同上 | **1** | 17 | 7 | 1 | 只剩 6 条 `node-develop` 链接、1 条本 Feature 计划文件路径、1 条 `#领域` 锚 |
| 02:07:55 | 同上 | **0** | 17 | 0 | 0 | docs lane 收口后清零 |
| 02:09:27 | 同上（`--json`） | **0** | 17 | 0 | 0 | 本报告 §4 的引用值 |
| 02:13:41 | 同上 | **1** | 17 | 795 | 0 | 并行 lane 在 02:12 移入 4 份调查原文到 `2026-12-06_契约治理索引/evidence/architecture-investigations/`，相对深度多退一级（见 §5.5）；`test_document_navigation.py` 同时回退为 1 failed / 3 passed |
| 02:14:40 | 同上 | **1** | 17 | 311 | 3 | 同一 lane 正在逐个修正，数值处于下降过程 |
| 02:14:58 | 同上 | **0** | 17 | 0 | 0 | 修正完毕，再回到全绿 |
| — | `--selftest` | **0** | — | — | — | 9 条用例全 pass（§7） |

交叉验证：01:59 用 `uv run pytest tests/packaging/test_document_navigation.py -q` 复跑门禁，报错清单为 35 行 + `AssertionError` 行首 1 条 = **36 条**，与本脚本当时的 25+11=36 条**逐条一致**（首条同为 `docs/api/http/contracts.md: ../../README.md#领域`）。02:08 再跑门禁为 **4 passed**，与本脚本 0 条一致。lane 开工说明记录的「6 条既有失效链接」对应 `docs/README.md` 重写前的状态，被 01:59 的快照打断，不是基线错误。

说明：02:12–02:14 的 795 → 311 → 0 是同一条并行 lane 修正自身移入文件的过程，本 lane 未参与。它说明两件事：该类指标在本工作树会随并行写入振荡，不能当交付门槛；而脚本对 795 条与随后的 0 条都给出与门禁一致的判定。

### 2.4 完整性/基线核验命令（只读）

```sh
git ls-tree -d --name-only HEAD '.agents/features/archive/'          # 22 个旧目录
git ls-tree -r --name-only HEAD '.agents/features/archive/' | wc -l   # 242 个文件
git ls-tree -r --name-only HEAD '.agents/features/2026-12-05-01-standardization/'  # 6 个文件
git show HEAD:<旧路径>                                               # 逐份取原文
```

另用一次性脚本（临时目录，不入库）对 248 个旧文件的 blob 与工作树 `.md/.json/.txt/.xml/.py/.patch/.sha256/.png` 逐一比对 SHA-1，并对 15 份具名载体做 `difflib` 行级比较（§6）。

## 3. 固定旧来源基线：23 个目录 / 248 个文件

三路来源合并，任一都不依赖现存目录（现存 0）：

| 来源 | 内容 | 与另两路的差异 |
| --- | --- | --- |
| `report-04.md` §7 | 21 个旧目录逐个台账（文件/MD/行数/通读/处置/阻碍） | 含 `2026-12-05-01-standardization`；**缺** `2026-11-28-01`、`2026-11-28-03` |
| `report-05.md` §5 | 21 行源→目标映射 | 与 report-04 同集合同缺两目录 |
| `report-04-file-inventory.json` | 21 个目录 / 237 条路径（带字节数与行数） | 同上；另对 11-24-03（53/54）、11-25-05（7/8）、12-05-03（13/15）、12-05-04（3/4）少计 |
| `git ls-tree HEAD .agents/features/archive/` | 22 个目录 / 242 个文件 | 含 `2026-11-28-01-document-contract-governance`、`2026-11-28-03-asset-node-simplification`；不含 standardization（其旧位置在 `.agents/features/` 根） |

并集 = **23 个目录、248 个文件（232 个不同 blob，重复件见 11-22-01 的 RUN-002 脚本）**。两个被 report-04/05 漏掉的目录不是无名目录：`2026-11-28-01-document-contract-governance`（3 篇 98 行，文档体系与契约治理）与 `2026-11-28-03-asset-node-simplification`（3 篇 29 行，素材节点精简），第五阶段 `log.md:136-137` 记了它们的删除。**如果沿用 report-04 的 21，这两个来源永远不会被检查**，这正是「基线不能来自现存目录」的反例。

按目录的文件数（脚本 `LEGACY_SOURCES` 的 `files` 列，合计 248）：

| 旧来源 | 旧根 | 文件数 |
| --- | --- | ---: |
| `2026-11-22-01-mcp-storage-init` | archive | 35 |
| `2026-11-22-02-equipment-image-data-integration` | archive | 26 |
| `2026-11-24-03-asset-equipment-storage-integration` | archive | 54 |
| `2026-11-25-04-agent-asset-management` | archive | 14 |
| `2026-11-25-05-docs-reorganization` | archive | 8 |
| `2026-11-25-06-v1-legacy-remediation` | archive | 8 |
| `2026-11-25-07-agent-knowledge-software` | archive | 7 |
| `2026-11-27-01-contract-governance` | archive | 11 |
| `2026-11-27-02-frontend-host-alignment` | archive | 4 |
| `2026-11-28-01-document-contract-governance` | archive | 3 |
| `2026-11-28-02-autostretch-node` | archive | 7 |
| `2026-11-28-03-asset-node-simplification` | archive | 3 |
| `2026-11-29-01-node-localization-follow-up` | archive | 5 |
| `2026-12-01-01-library-equipment-http` | archive | 4 |
| `2026-12-01-02-preview-optimization` | archive | 3 |
| `2026-12-04-01-architecture-redesign` | archive | 13 |
| `2026-12-05-01-data-directory-optimization` | archive | 7 |
| `2026-12-05-01-standardization` | `.agents/features/` | 6 |
| `2026-12-05-02-mcp-lifecycle` | archive | 4 |
| `2026-12-05-03-library-integration` | archive | 15 |
| `2026-12-05-04-modular-node-interface` | archive | 4 |
| `2026-12-05-05-backend-architecture` | archive | 3 |
| `2026-12-05-06-frontend-architecture` | archive | 4 |

「现存旧目录」实测：**0**（22 个 archive 旧目录与 `.agents/features/2026-12-05-01-standardization/` 在工作树均为未提交删除；`git status` 显示 `D`）。

## 4. 扫描分母与分类结果（快照 02:09:27，退出码 0）

| 分面 | 文件数 | 相对链接（校验数） | 失效链接 | 无效锚点 | 历史标识 | 待复查 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 入口（`README.md`/`AGENTS.md`/`mcp/README.md`/`benchmark/README.md`） | 4 | 计入下方合计 | 0 | 0 | 0 | 0 |
| `docs/` | 17 | — | 0 | 0 | 0 | 0 |
| `.agents/skills/` | 21 | — | 0 | 0 | 0 | 0 |
| 216 个其他活动 Feature | 240 | — | 0 | 0 | 176 | **8** |
| `archive/`（含全部日志与证据） | 210 | — | 0 | 0 | 230 | **1** |
| 本 Feature 阶段报告与指南 | 92 | — | 0 | 0 | 287 | **788** |
| **合计** | **584** | **857** | **0** | **0** | **693** | **797** |

补充口径：`docs/` 48 篇是阶段开工基线，执行中被并行 docs lane 合并为 17 篇；证据目录共 119 个文件，其中 94 个非 Markdown（png/json/xml/txt/py/patch/sha256），已单独扫描旧名称，命中 **0**（唯一命中为脚本自身与下面的旧清单）。短名形式（如 `2026-11-28-02/GOAL.md`）另有 152 条，均已按同一规则分桶，计入上表。

分母漂移声明：同一工作树上有其他 lane 在把场景日志从 `archive/` 移回活动目录（对应主指南「工作二」）。同一脚本在 02:09–02:12 之间实测到：`archive` 日志 210 → 186、活动 Feature 目录 217 → 241、本 Feature 篇数 92 → 94（含本报告）。因此「分面文件数」会随后续搬迁变化；不受影响的稳定结论是：旧来源清单 23、现存旧目录 0、指向旧目录的链接 0、维护面未标记旧路径 8。

## 5. 问题清单

### 5.1 指向已删除旧目录的 Markdown 链接：0 条

857 条相对链接全部解析成功，其中含旧来源名称的链接 0 条。也就是说：**没有任何导航入口把读者送到已删除的旧目录**。这与第五阶段「链接已清零」的结论一致，且这次是用固定清单验证的，不是靠「现存目录为空所以没有命中」。

### 5.2 维护面未标记旧路径：8 条（待修）

以下 8 处把已删除的旧目录写成可打开的位置，但所在行没有历史标记，读者会认为路径仍有效。都是活动 Feature 的记录，不是历史报告。

| # | 位置 | 旧来源 | 现状文本要点 |
| --- | --- | --- | --- |
| 1 | `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-path-conflict-说明.md:3` | `2026-11-22-02` | 「原件：`archive/2026-11-22-02…/assets/observations/storage-path-conflict.png`（125,621 B）」——原件已移出仓库，此处未说明不可访问 |
| 2 | `2026-12-06_Siril候选能力/log.md:6` | `2026-11-28-02` | 目标栏「给 `.agents/features/archive/2026-11-28-02-autostretch-node/GOAL.md` 中曾评估过的 26 项…一个可查的现行台账」 |
| 3 | `2026-12-06_V1遗留收尾/log.md:12` | `2026-12-05-04` | 「不属本 Feature：…（归属 `2026-12-05-04-modular-node-interface`）」 |
| 4 | `2026-12-06_V1遗留收尾/log.md:72` | `2026-11-25-06` | 前置条件「`archive/2026-11-25-06-v1-legacy-remediation` 的 8 篇处置完成」——永久不可能完成的表述 |
| 5 | `2026-12-06_节点接口单轨迁移/log.md:52` | `2026-12-05-04` | 场景标题「并入自 2026-12-05-04-modular-node-interface」 |
| 6 | `2026-12-06_错误码与契约一致性/log.md:13` | `2026-12-05-01-standardization` | 依据「`archive/2026-12-05-01-standardization/PRD.md:9`」——按编号引用已删除文件的行号 |
| 7 | `2026-12-06_预览倍率与快速预览/log.md:21` | `2026-12-01-02` | 「旧探索见 `.agents/features/archive/2026-12-01-02-preview-optimization/DEV.md:29-34`」 |
| 8 | `2026-12-06_预览倍率与快速预览/log.md:143` | `2026-12-01-02` | 场景标题「并入自 2026-12-01-02-preview-optimization」 |

建议（不属本 lane 写权）：把路径改成「历史标识 + 现存承接入口」，例如 `原 archive/2026-11-25-06-v1-legacy-remediation`（历史标识，已拆分；现见 `2026-12-06_V1遗留收尾/log.md`）。可直接照抄的正面样本是 `2026-11-28_来源节点移除手动路径入口/log.md:53`：「本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径」。

02:15 复核：同口径新增 7 条，均在并行 lane 于 02:12 移入的 `2026-12-06_契约治理索引/evidence/architecture-investigations/`：6 条在 `document-architecture-agent-context-investigation-2026-11-27.md:126-137`（一张旧目录清单表），1 条在 `ownership-contracts-governance-2026-11-27.md:428`（原 `DESIGN_SYSTEM.md` 链接在修正相对深度时改成了纯文本）。行号会随该 lane 继续编辑上移，以 `--detail` 复跑为准。它们属同一类问题，处置方式相同；不计入上表的 8 条，因为那是 02:09 快照且当时文件尚未存在。

### 5.3 已标记的历史标识：693 条（正常，不需处置）

分布：`archive/` 230（影响文件与关键变化节内为主）、本 Feature 报告 287、活动 Feature 176。这些是第五阶段要求的来源追溯记录，`## 影响文件`／`## 关键变化` 的 `移动｜`/`删除｜` 行是 feature-lifespan 强制格式，不应删改。

### 5.4 旧机器清单：1 份 / 237 条路径（待决定）

`report-04-file-inventory.json` 是第四阶段生成的旧目录全量清单，含 21 个来源的 237 条路径、字节数与行数。作为历史快照它有价值（可复算 report-04 的分母），但**不能当作可访问地图**：其中 237 条路径现在全部不存在。建议在文件头或读取方注明「历史清单，路径均已失效」，或按 `report-05.md` §11 的建议在后续阶段淘汰该口径。

### 5.5 现行断链与无效锚点：收尾快照 0，过程快照见下表（已由并行 lane 修复）

| 时间点 | 失效链接 | 无效锚点 | 主要成因 |
| --- | ---: | ---: | --- |
| 01:59 | 25 | 11 | `docs/README.md` 已重写为 `modules/*` 索引，但 `docs/modules/` 尚未建立（17 条）；8 篇 docs 的 `../README.md#领域` 锚随 `docs/README.md` 重写失效 |
| 02:02 | 170 | 8 | 重写高峰：`docs/product/**` 批量出现指向已删 `domains/*`、`architecture/frontend.md`、`api/http/routes.md` 的链接 |
| 02:06 | 7 | 1 | 只剩 6 条 `node-develop` 链接（`docs/development.md:187-188`、`docs/modules/siril.md:174`、`comfy-frontend/references/host-interactions.md:12`、`host-ui.md:17`、`http-develop/SKILL.md:10`）、1 条 `phase-06-docs-plan.md:45` 相对路径、1 条 `http-develop/SKILL.md:8` 的 `docs/README.md#领域` |
| 02:07:55 起 | 0 | 0 | 并行 docs lane 已把 `node-develop` 指向改为 `comfyui/SKILL.md` 等现行入口，并修正计划文件路径与锚点；`pytest tests/packaging/test_document_navigation.py` 同时变为 4 passed |
| 02:12:40 | **795** | 0 | 并行 lane 把 4 份 2026-11-27 调查原文移入 `2026-12-06_契约治理索引/evidence/architecture-investigations/`，文件相对深度未随迁移调整（`../../../../../../…`）；其中 **1 条是旧来源链接**：`ownership-contracts-governance-2026-11-27.md:425` → `../../../2026-11-27-02-frontend-host-alignment/assets/DESIGN_SYSTEM.md` |

02:12 那一行是「旧目录已删除但引用仍存在必须检出」的**真实命中**，也是固定清单相对旧脚本的核心价值：旧脚本从现存目录取名，这类引用永远不会被认成「旧来源」。该目录属并行 lane 的在建产物（`git status` 为 `??`）且 mtime 全为 02:12，本轮只记录不改动。

深度诊断（可复算）：以 `ownership-contracts-governance-2026-11-27.md:17` 的 `../../../../../../AGENTS.md` 为例，6 个 `../` 解析到 `custom_nodes/AGENTS.md`（仓库外），5 个才回到仓库根并命中真实文件。因此 795 条的主体是「多退一级」而非内容缺失，重建时统一减一层即可；修改后应重跑本脚本与 `tests/packaging/test_document_navigation.py` 确认。

**本 lane 未修改任何 docs/skills 文件**；上表是同一工作树上的观测，用于说明脚本能捕获这类回归（一次 0 → 170 → 0 的波动被完整记录），也是「静态通过不等于长期有效」的证据。

### 5.6 与历史报告口径不一致的两处（待修）

1. `log.md:136-137` 称 `2026-11-28-01`／`2026-11-28-03` 的「内容逐字存在于 `2026-11-28-02-autostretch-node/` 的『合并来源』段」。但 11-28-02 本身已删除，工作树内检索 `按知识类型和模块所有权重构长期文档`、`简化文件、文件夹和整理节点`、`验证迁移完整性、权威归属` 均 0 命中。实际承接是需求条目，例如 `2026-11-28_来源节点移除手动路径入口/log.md:51`（「合并来源 2026-11-28-03 的 PRD.md R6、DEV.md R6 段、TEST.md R6 验证清单」）与 `archive/completed/refactor/2026-11-25_文档知识权责入口与非空权威页/log.md:12-13`（「来源 2026-11-28-01-document-contract-governance 的 PRD R4」）。原文只能从 `git show HEAD:<路径>` 取回。建议把「逐字存在」改为「需求条目已承接，原文仅存于 Git 历史」。
2. `report-04.md` §7 与 `report-05.md` §5 的 21 个来源漏列 11-28-01／11-28-03，而 `report-04-file-inventory.json` 的 237 条路径也不含这两个目录。本报告的固定清单按并集取 23；历史报告不回改，差异在此登记。

## 6. 完整性与可访问位置（15 份具名唯一载体）

248 个旧文件中**没有一份在仓库内有字节相同的副本**（SHA-1 全等 0/232 blob）。真正被逐份承接的是 15 份具名载体，逐个比对结果：

| 旧文件（HEAD） | 现位置 | 行数 旧→新 | 比对结果 |
| --- | --- | --- | --- |
| `2026-11-25-06/AUDIT.md` | `2026-12-06_V1遗留收尾/evidence/V1-AUDIT-台账.md` | 1205→1205 | 换行归一后**完全相同** |
| `2026-12-01-01/assets/http-behavior.md` | `2026-12-01_路由断言与测试映射表/evidence/http-behavior.md` | 75→75 | 完全相同 |
| `2026-11-28-02/SIRIL-CLI-AUDIT.md` | `2026-11-28_CLI帮助快照缺失与重建/evidence/SIRIL-CLI-AUDIT.md` | 170→170 | 完全相同 |
| `2026-11-28-02/SIRIL-NODE-INVENTORY.md` | `2026-11-28_逐项核对CLI后再适配节点/evidence/SIRIL-NODE-INVENTORY.md` | 264→264 | 完全相同 |
| `2026-11-28-02/SIRIL-CALIBRATION-PROPOSAL.md` | `2026-11-28_校准批量专用选项取舍/evidence/SIRIL-CALIBRATION-PROPOSAL.md` | 36→36 | 完全相同 |
| `2026-12-05-01-standardization/PRD.md` | `2026-12-06_标准化历史验证台账与Pi审查缺口/evidence/standardization-PRD.md` | 72→72 | 完全相同 |
| 同上 `DEV.md` | `…/standardization-DEV.md` | 151→151 | 完全相同 |
| 同上 `TEST.md` | `…/standardization-TEST.md` | 92→92 | 完全相同 |
| 同上 `PI-REVIEW.md` | `…/standardization-PI-REVIEW.md` | 16→16 | 完全相同 |
| `2026-11-27-02/assets/DESIGN_SYSTEM.md` | `2026-11-27_Siril软件管理控件改用设计系统/evidence/DESIGN_SYSTEM.md` | 89→91 | 头部加「历史证据」迁移说明；仓库相对链路按新目录深度改写；3 处已移动源码路径更新。正文未改 |
| `2026-11-28-02/GOAL.md` | `2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` | 2430→2430 | 6 行变化：4 行路径深度、2 处失效源码路径改为文字并注明「现已不存在」 |
| `2026-11-29-01/COMMANDS.md` | `2026-12-06_节点双语与命令面/evidence/COMMANDS.md` | 132→132 | 1 行：原指向同目录 `TEST.md` 的相对链接改为「TEST（原 2026-11-29-01 的 TEST.md，随旧目录退出）」 |
| `2026-11-29-01/DECISIONS.md` | `…/evidence/DECISIONS.md` | 51→51 | 1 行，同上处理 |
| `2026-12-05-01-standardization/UI.md` | `…/evidence/standardization-UI.md` | 225→225 | 1 行：NODE-ERRORS 链接改为文字并给副本位置 |
| `2026-12-05-01-standardization/NODE-ERRORS.md` | `2026-12-06_节点失败单次提示与节点内错误详情/evidence/NODE-ERRORS.md` | 51→51 | 1 行：原指向 `UI.md` 第 2 节的行锚链接改为「UI.md 第 2 节（字段表副本见 …/node-error-fields.md）」 |

结论：

- 9 份字节相同（换行归一），6 份仅改路径深度/加迁移说明/把失效自链改为文字。**没有一份载体的正文被改写**，`DESIGN_SYSTEM.md` 的迁移说明还主动声明了改动范围（可作范例）。
- 其余 233 个旧文件的内容以场景日志的需求/验收条目承接，原文只在 Git 历史中；`git show HEAD:<路径>` 可恢复，237 条路径的清单见 `report-04-file-inventory.json`。
- 附件批次实测存在：`2026-12-06_素材导入与设备表单/evidence/asset-import-run-001/`（25 文件 / 405,848 B，含 16 张 RUN-001 截图、`README.md` 索引、`DEV-111-backend.xml`、`RUN-003/`）、`2026-11-22_空数据根首建四个目录与两份配置/evidence/`（23 文件 / 194,640 B）、[已放弃 Feature 的历史证据](../../../../../abandoned/research/2026-11-25_真实Agent联调可观测/evidence/)（6 文件 / 21,071 B）、`2026-12-05-01` 相关 5 文件 / 46,811 B。全部路径真实存在、可打开。

## 7. 正反例自检（`--selftest`，退出码 0）

夹具在临时目录生成，不读写仓库：`docs/ok.md`、`docs/dead-legacy.md`、`docs/dead-short.md`、`docs/bad-anchor.md`、`docs/marked.md`、`docs/unmarked.md`，外加一份最小 `AGENTS.md`。

| 用例 | 期望 | 结果 |
| --- | --- | --- |
| P1 指向已删除旧目录的链接被检出（全名与短名两种写法） | 两条都进 `dead_links` | pass |
| P2 旧来源链接归类为「失效链接·旧来源」 | 类别集合恰为该值 | pass |
| P3 无效标题锚点被检出 | 仅 `bad-anchor.md` | pass |
| P4 未标记旧路径进入「待复查」 | `unmarked.md` 在列 | pass |
| P5 短名旧标识被检出 | 存在 `form == 'short'` | pass |
| N1 有效链接与有效锚点不被误报 | 无额外条目 | pass |
| N2 已标记历史标识不进入「待复查」 | `marked.md` 不在列 | pass |
| N3 已标记历史标识不被当作可用链接 | `marked.md` 不在 `dead_links` | pass |
| N4 已标记历史标识归入「历史标识」 | `marked.md` 在列 | pass |

P1/P2/P3 就是「旧目录已删除但引用仍存在必须检出」的正例；N2/N3/N4 就是「明确标记的历史标识不得冒充有效链接」的反例。夹具里的旧名取自 `LEGACY_NAMES[0]`／`LEGACY_NAMES[1][:13]`，清单变化时自检不会失效。

工具误报与限制：脚本把代码块里的 `](.)` 字面量也当链接解析（与仓库门禁 `test_document_navigation.py` 同口径），因此「示例链接语法」需要写成文字描述；`path "title"` 形式的标题会并入锚点比较，属已知边角。

## 8. 源→目标映射台账（23 条）

「去向」取 `report-05.md` §5 的场景计数摘要；「引用」列是本轮实测的提及量（全名 + 短名合并，含历史标识与待复查）。

| 旧来源 | 文件 | 提及文件数 | 历史标识 | 待复查 | 去向（report-05 §5） |
| --- | ---: | ---: | ---: | ---: | --- |
| `2026-11-22-01-mcp-storage-init` | 35 | 32 | 39 | 27 | 活动 14 / completed 26 / abandoned 2（40 场景）；附件入空数据根 Feature |
| `2026-11-22-02-equipment-image-data-integration` | 26 | 32 | 24 | 24 | 活动 12 / completed 16 / abandoned 7（36 场景）；15 附件 |
| `2026-11-24-03-asset-equipment-storage-integration` | 54 | 27 | 20 | 22 | 活动 6 / completed 6 / abandoned 2；22 附件 + 5 脱敏副本 |
| `2026-11-25-04-agent-asset-management` | 14 | 19 | 17 | 43 | 活动 8 / completed 12 / abandoned 2；3 份 RUN 回执 |
| `2026-11-25-05-docs-reorganization` | 8 | 26 | 28 | 19 | 17 篇 completed/refactor + 2 活动 |
| `2026-11-25-06-v1-legacy-remediation` | 8 | 28 | 22 | 26 | 活动 2 + 并入 6；AUDIT 入 V1 遗留收尾 |
| `2026-11-25-07-agent-knowledge-software` | 7 | 31 | 31 | 37 | 8 活动 / 12 completed / 2 abandoned；知识检索、记忆、工作流历史版本 |
| `2026-11-27-01-contract-governance` | 11 | 28 | 35 | 35 | 活动 6 / 归档 3 / 并入 1（66 条编号） |
| `2026-11-27-02-frontend-host-alignment` | 4 | 18 | 12 | 25 | 53 场景；DESIGN_SYSTEM 入设计系统证据 |
| `2026-11-28-01-document-contract-governance` | 3 | 7 | 5 | 11 | 文档体系重组 completed + 11-28-02 合并来源（report-04 未列） |
| `2026-11-28-02-autostretch-node` | 7 | 134 | 196 | 48 | 127 场景；4 份唯一载体入证据 |
| `2026-11-28-03-asset-node-simplification` | 3 | 5 | 1 | 9 | 11-28-02 合并来源（report-04 未列） |
| `2026-11-29-01-node-localization-follow-up` | 5 | 20 | 13 | 22 | 活动 17 / 并入 20 → 节点双语与命令面 |
| `2026-12-01-01-library-equipment-http` | 4 | 18 | 12 | 30 | 59 场景：活动 19 / 归档 37 / 并入 3 |
| `2026-12-01-02-preview-optimization` | 3 | 11 | 14 | 19 | 预览统一设置、档位、保存恢复、原尺寸、最新优先 |
| `2026-12-04-01-architecture-redesign` | 13 | 11 | 3 | 21 | 活动 11 / completed 7 / 并入 1 |
| `2026-12-05-01-data-directory-optimization` | 7 | 37 | 34 | 30 | 并入 11-22-01 同一批数据根场景 |
| `2026-12-05-01-standardization` | 6 | 53 | 85 | 88 | 18 活动场景；6 篇唯一载体全部保全 |
| `2026-12-05-02-mcp-lifecycle` | 4 | 14 | 9 | 25 | MCP 生命周期、更新卸载重启、状态分离 |
| `2026-12-05-03-library-integration` | 15 | 17 | 9 | 55 | 并入 12-01-01 同一批 59 场景 |
| `2026-12-05-04-modular-node-interface` | 4 | 17 | 11 | 23 | 并入节点接口单轨迁移及派生场景 |
| `2026-12-05-05-backend-architecture` | 3 | 15 | 8 | 24 | 后端分层、路由声明、清单一致性 |
| `2026-12-05-06-frontend-architecture` | 4 | 33 | 27 | 20 | 并入 11-27-02 同一批 53 场景 |
| **合计** | **248** | — | **655** | **683** | 另有短名形式 152 条（未按来源归属） |

## 9. 未覆盖范围与限制

1. **报告正文未逐条人工复核**：788 条「本 Feature 阶段报告未标记旧路径」由规则判定（行标记 + 章节 + 分面），未逐条读上下文。这些是历史报告，`report-01`–`report-04` 以旧目录为分析对象，路径出现在表格与分析句中；它们都不构成链接（0 条），但若要严格满足「报告必须显式标记历史标识」，需要在每份报告开头加一句总声明——本 lane 无该写权。
2. **docs 数字是时间点值**：执行期间并行 docs lane 把 `docs/` 从 48 篇合并为 17 篇，断链数在 25 → 170 → 7 → 0 之间波动。§5.5 记录的是快照，不是对 docs 质量的结论，也不代表本轮之后不会变化。
3. **不扫描非 Markdown 证据的链接**：119 个证据文件中 94 个非 md（png/json/xml/txt/py/patch/sha256）。已按旧名称全量检索，命中 0；但未做图片可读性、JSON 结构、JUnit 内容核对。
4. **二进制与文本替换模式**：不检查 `\.agents` 之外（如 `astrophoto/**`、`frontend/**`、`tests/**`）的注释、字符串或配置里的旧路径；本轮任务限文档与 Feature 语料。
5. **相对链接语法边角**：代码块内的链接字面量会被解析（与门禁同口径）；HTML `<a href>` 不解析；跨行链接拆分会漏检（本语料 0 例）。
6. **完整性比对用行级 difflib + SHA-1**：换行归一后可判「逐行相同」，但不能证明语义等价；6 份改写件的差异已人工读完，均限于路径/说明。
7. **未运行**：真实宿主、真实 Siril、前端构建与测试、`uv run pytest tests/packaging`（整包，含既有 `fits.emptyFolder` 缺口）；本 lane 只跑 `tests/packaging/test_document_navigation.py`（01:59 失败、6 条；02:08 4 passed；02:13 因并行移入的证据文件回退为 1 failed / 3 passed）与 `uv run ruff check`。
8. **并行写作**：本 lane 执行期间，docs lane（重写 `docs/`）、场景搬迁 lane（`archive` 日志 210 → 161、活动目录 217 → 293）、契约治理 lane（02:12 移入 4 份调查原文）均在同一工作树写入。本报告的每个数字都带时间，不能当作稳定基线；能跨时间复现的只有：23 个旧来源清单、现存旧目录 0、旧来源链接只在并行移入件里命中 1 条、`--selftest` 9 条全 pass。

## 10. 处置建议（交主 Agent，本 lane 未执行）

| 优先级 | 事项 | 依据 |
| --- | --- | --- |
| P0 | 修 8 处「维护面未标记旧路径」（§5.2），照 `2026-11-28_来源节点移除手动路径入口/log.md:53` 的写法 | 这是本轮唯一「旧目录已删、引用仍像可用地址」的实际命中 |
| P0 | 更正 `log.md:136-137`「内容逐字存在」的表述（§5.6） | 工作树内检索不到原文，实际承接是需求条目 |
| P1 | 在 `report-04-file-inventory.json` 或其读取方注明「历史清单，237 条路径均已失效」 | 机器清单最容易被后续脚本当成有效地图复用 |
| P1 | 给本 Feature 的阶段报告加一行总声明：`archive/2026-…` 与 `2026-…-NN` 均为历史标识，原目录已拆分退出 | 一次覆盖 788 条，避免逐行加标记 |
| P2 | 后续阶段把 `check-06-references.py` 接进 `tests/packaging`，作为「旧目录不得重新出现在链接里」的回归断言 | 脚本已有 `--selftest` 与稳定退出码，接入成本低 |
| P2 | 复核 `docs/` 收口后的最终断链（并行 lane 完成后再跑一次本脚本） | 本轮 02:07 后为 0，但 docs 仍在变 |

## 11. 结论

1. 固定基线 23 个旧来源 / 248 个文件建立完成，独立于现存目录；现存旧目录 0。
2. 指向已删旧目录的 Markdown 链接 **0**，无效锚点 **0**（收尾快照退出码 0）。
3. 维护面仍有 **8** 处把旧目录当可用地址的纯文本引用，**1** 处归档日志同类问题，均已给出路径与行号。
4. 693 条历史标识符合 feature-lifespan 的记录契约；788 条报告正文的未标记提及属历史载体，建议一次总声明覆盖。
5. 15 份具名唯一载体全部在位：9 份字节相同、6 份只改路径/说明；其余旧文件原文仅在 Git 历史，可 `git show HEAD:` 恢复。
