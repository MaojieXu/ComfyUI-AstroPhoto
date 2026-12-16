# 参考项目代码管理与结构组织调研

## 当前状态

- 状态：**已完成（2026-12-12 归档到 `completed/research/`）**。8 路探查与汇总报告已交付；治理建议的实施由后续 Feature 承接，本 Feature 不修改业务代码。
- 目标与范围：只读探查 `reference/` 下三个本地克隆的上游项目，弄清它们如何组织和治理代码，再判断哪些做法适用于 AstroPhoto。
  - `reference/comfy-cli`（b06d135d，2026-12-11）
  - `reference/comfy-mcp`（42cf0d1，2026-12-01）
  - `reference/ComfyUI_frontend`（c62d747，2026-11-19，1.59.6）
- 当前进度：完成 8 路并行探查（cli 结构、cli 风格与门禁、comfy-mcp、FE `src`、FE monorepo、FE 文档体系、AstroPhoto 结构量化、AstroPhoto 风格与门禁），汇总见 [report-00](report-00-对比与治理建议.md)。
- 剩余工作：用户从 P1/P2/P3 建议中选择范围；被选中的结构改动各自作为独立 Feature 实施（本 Feature 不修改业务代码）。
- 待决定事项：
  - P1 的改名与合并范围（本报告给了候选，未逐文件核对职责）。
  - P2 的 `storage/`、`assets/`、`equipment/` 结构调整是否执行。
  - P3 的结构清单快照测试、ruff 复杂度 ratchet、模块 docstring 边界句、落点规则，是否纳入。
  - 调研结论是否上提到 `docs/`（当前只留 Feature）。

## 当前需求

- R1：说明三个仓库的代码组织方式——顶层目录职责、分层与模块边界、单文件大小与命名习惯、测试目录与源码的对应关系。（已确认，第一阶段完成）
- R2：说明工程工具链与门禁——构建、打包、lint、format、typecheck、测试分层、CI 工作流各自负责什么、在何处配置。（已确认，第一阶段完成）
- R3：说明文档与 Agent 指令体系——`AGENTS.md`、`CLAUDE.md`、`docs/`、`.claude/`、`.agents/` 的分层与互相引用规则。（已确认，第一阶段完成）
- R4：说明变更管理——提交与 PR 约定、ADR 使用、发布与版本流程、兼容性处理方式。（已确认，第一阶段完成）
- R5：输出可迁移结论：每个可借鉴做法写明来源路径、它解决的具体问题、迁移到 AstroPhoto 的成本与风险；不适用于 AstroPhoto 的做法同样写明理由。（已确认，初版完成）
- R6：针对"文件结构过于复杂"的现有感受给出诊断，区分真实复杂度来源与误解，并给出分级治理建议。（2026-12-11 新增，已确认）
- 约束：`reference/` 被根 `.gitignore` 第 103 行忽略，属于本地第三方克隆；调研不得修改其中内容，也不把上游约定直接当作 AstroPhoto 的规定。（已确认）

## 方案与决策

- 按主题产出 `evidence/report-01..08`，每份只写证据与观察；跨项目结论集中在 `report-00`，避免把三套上游规则混成不可核对的清单。
- 结论区分三类：已核对的事实（附仓库相对路径）、推断（写明依据）、建议（写明迁移成本与风险）。
- 8 路并行探查用 scout 子 agent，只读、只跑只读命令，报告各自落到 `evidence/`，不互相覆盖。
- 复杂度诊断的判据定为「一个文件 = 一个职责」，而不是「一个文件 = 一个函数」或「一个目录 = 一个领域」；据此同时得出"要合并碎片文件"和"要拆分两个大文件"两个方向相反但判据一致的建议。
- 治理建议分三批：P1 低风险局部（删除空目录、消除高价值同名、合并碎片、拆两个大文件）、P2 需用户决策的结构调整、P3 防回归门禁。P1/P2/P3 均未实施。
- 待确定：被采纳的建议是否合成为独立 Feature 实施；本 Feature 只承载调研与建议。

## 验收场景

### S1：三个仓库的组织结构说明（关联 R1）

- 前置：三个克隆存在且未被修改。
- 预期结果：每个仓库给出职责划分与关键路径，能回答"新增一个功能应放在哪里"。
- 当前验证状态：已完成。comfy-cli 的落点规则在 `CONTRIBUTING.md:206-262`（`cmdline.py` 的 `lazy_subcommands` 表）；comfy-mcp 在 `docs/agents/module-layout.md`；FE 在 `.agents/checks/ddd-structure.md` 与 `docs/architecture/domains/README.md`。证据见 report-01/03/04/06。

### S2：工具链与门禁清单（关联 R2）

- 预期结果：列出每个仓库的检查项、执行命令、配置位置和 CI 触发条件。
- 当前验证状态：已完成（配置层面）。comfy-cli：ruff check/format + pytest + pre-commit + C901=48 ratchet；comfy-mcp：ruff 9 组固定 select + 预算类 AST 测试 + contract/e2e 分层；FE：oxlint+eslint+stylelint+oxfmt+knip+fallow+husky 分层。**未运行任何参考项目的 CI**，其"会被拦截"的判断来自配置，不是实测。

### S3：文档与 Agent 指令分层（关联 R3）

- 当前验证状态：已完成。comfy-cli 用 `AGENTS.md`+`CONTRIBUTING.md`+24 篇 ADR；comfy-mcp 用唯一 `AGENTS.md` + 2 篇 `docs/agents`；FE 用 `AGENTS.md` + 11 份 provisioned guidance（`globs:` frontmatter，未找到加载器）+ 90 篇 ADR + 25 份 `.agents/checks/`。证据见 report-02/03/06。

### S4：变更管理与发布流程（关联 R4）

- 当前验证状态：已部分完成。已核对：Conventional Commits + PR squash（comfy-cli）、ADR 命名/状态/校验脚本（comfy-cli 24 篇、FE 90 篇）、CHANGELOG 的 Unreleased 约定、FE 的 `version-bump-*` 与 npm 发布链。未核对：三个仓库的 branch protection 与 required checks（不在仓库内）。

### S5：可迁移结论与差异对照（关联 R5）

- 当前验证状态：已完成初版，见 `report-00` 第 1、3 节（对比表 + 可迁移/不采纳清单）。差异对照覆盖 AstroPhoto 结构、命名、规模、边界强制方式、门禁宽度、文档体系六项。

### S6：现有结构复杂度诊断与治理建议（关联 R6）

- 前置：AstroPhoto 工作树可读（含未提交修改）。
- 操作与输入：量化 `astrophoto/`、`extension/`、`mcp/src/` 的目录、文件、行数、import 邻接、`__init__` 导出面、同名文件分布；抽样打开碎片文件确认职责。
- 预期结果：区分真实来源与误解，给出可执行的 P1/P2/P3 建议并标注成本与风险。
- 当前验证状态：诊断完成（`report-00` 第 2 节）；建议已给出但**未逐文件核对 P1 第 3、4 条的候选清单**，且未实施任何改动。

## 影响文件

- 2026-12-11｜新增｜`.agents/features/active/research/2026-12-11_参考项目代码管理与结构组织调研/log.md`｜建立调研记录与验收场景。
- 2026-12-11｜新增｜同目录 `evidence/report-01-cli-structure.md`｜comfy-cli 目录、分层、测试对应。
- 2026-12-11｜新增｜同目录 `evidence/report-02-cli-style.md`｜comfy-cli 风格与工程门禁。
- 2026-12-11｜新增｜同目录 `evidence/report-03-mcp.md`｜comfy-mcp 结构与 thin-wrapper 规则强制程度。
- 2026-12-11｜新增｜同目录 `evidence/report-04-fe-src.md`｜ComfyUI_frontend `src/` 目录职责与分层规则。
- 2026-12-11｜新增｜同目录 `evidence/report-05-fe-monorepo.md`｜FE monorepo、workspace 边界、工具链与门禁。
- 2026-12-11｜新增｜同目录 `evidence/report-06-fe-docs.md`｜FE 文档与 Agent 指令体系。
- 2026-12-11｜新增｜同目录 `evidence/report-07-astro-structure.md`｜AstroPhoto Python 结构量化（该子 agent 把参考面理解为本仓库自身，第 4/5 节结论不采用，第 1–3 节数据采用）。
- 2026-12-11｜新增｜同目录 `evidence/report-08-astro-style.md`｜AstroPhoto 风格与门禁现状、可执行命令表。
- 2026-12-11｜新增｜同目录 `report-00-对比与治理建议.md`｜四项目对比、复杂度诊断、P1/P2/P3 建议、不采纳清单。
- 2026-12-11｜未修改｜`reference/**`｜只读探查，未修改任何被忽略的第三方克隆内容。

## 关键变化

- 2026-12-11：创建本调研 Feature。初勘记录：`reference/` 由根 `.gitignore` 第 103 行忽略；`comfy-cli` 与 `ComfyUI_frontend` 均已有 `.agents/` 与 `.claude/` 双指令目录，`comfy-mcp` 只有 `AGENTS.md` 加 `docs/agents`、`docs/research`；`ComfyUI_frontend` 为 pnpm workspace monorepo（`apps/`、`packages/`、`comfyui_frontend_package/`）。
- 2026-12-11：用户授权最多 10 个 subagent 并行探查文件结构与代码风格，并要求对 AstroPhoto 给出治理建议。实际启动 8 个 scout 子 agent（只读），报告落 `evidence/`。
- 2026-12-11：新增 R6 与 S6。诊断结论：AstroPhoto 的层级与目录数不构成复杂度（最深 3 层、25 个目录）；真实来源是角色式文件名全仓重复（`schemas`×14、`routes`×14）、碎片化（111/347 个文件 ≤50 行）、同名概念竞争，外加一个空目录 `astrophoto/software/`。
- 2026-12-11：确认 AstroPhoto 的机械化边界检查（`tests/packaging/` AST 测试）强于 comfy-cli（其 thin-wrapper 规则纯靠 review），因此不建议整体重做结构；建议只做局部改名/合并 + 防回归门禁。
- 2026-12-11：`evidence/report-07` 的子 agent 误把"参考项目"理解为本仓库，第 4/5 节（可迁移/不采纳）不采用；第 1–3 节的量化数据（目录分布、import 邻接表、`__init__` 导出面、同名文件职责对照）经主 Agent 抽查后采用。
- 2026-12-12：按用户要求归档到 `completed/research/`。交付范围为 `report-00-对比与治理建议.md` 与 8 份证据报告；S4 的 branch protection 与 required checks 不在仓库内，未核对；P1/P2/P3 建议是否执行由后续 Feature 决定。参考项目克隆未修改。
