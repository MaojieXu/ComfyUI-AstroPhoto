# report-05-build-siril-a

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B5（Wave 2 建目标） |
| 分配区间 | `report-05-siril.md` 场景登记表 **SC-L10-01 … SC-L10-30**（30 条） |
| 源 Feature | `.agents/features/archive/2026-11-28-02-autostretch-node/`（7 文件 / 3,619 行 / 0 附件） |
| 源日期 | 2026-11-28（目录名前缀），目录名沿用该日期 |
| 实际模型 / 推理等级 | `opencode-go/deepseek-v4.1-flash` / `high`（与 lane 作业说明一致） |
| 仓库 HEAD | `d9807ba`（工作树 dirty；未 reset / checkout / stash，未 `git add`） |
| 执行时间 | 2026-12-06（夜） |
| 写入范围 | 25 个新活动 Feature 的 `log.md`、2 个 `archive/completed/feature/` 的 `log.md`、2 个已有 Feature 的「验收场景」追加节、本报告 |
| 未写入 | `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除或移动任何旧文件 |

分配到的登记表行与本轮核对方式：先按行读源 Feature 的 `PRD.md`、`DEV.md`、`TEST.md`、`SIRIL-CALIBRATION-PROPOSAL.md` 对应段落（Wave 1 已逐行通读 3,619 行，本 lane 重读承载本区间的段落），再在现行源码中定位实现证据。**本轮未运行任何 pytest、未启动真实宿主、未调用本机 Siril**；所有「当前验证」都标注了是静态阅读还是未执行。

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L10-01 | `.agents/features/archive/paused/feature/2026-11-28_自动拉伸节点主体精简` | active-需用户界面验收 | 是（52 行） | 无（源目录 0 附件） | — |
| SC-L10-02 | `.agents/features/archive/paused/feature/2026-11-28_自动拉伸工具按钮与单色联动提示` | active-需用户界面验收 | 是（52 行） | 无 | — |
| SC-L10-03 | `.agents/features/archive/paused/feature/2026-11-28_阴影裁剪参数无业务上下限` | active-未验证 | 是（49 行） | 无 | — |
| SC-L10-04 | `.agents/features/archive/paused/refactor/2026-11-28_节点当前结果单一来源` | active-未验证 | 是（52 行） | 无 | — |
| SC-L10-05 | 并入 `.agents/features/2026-12-06_预览倍率与快速预览` | active-未验证 | 追加 `### S11` | 无 | **并入已有**（验收场景） |
| SC-L10-06 | `.agents/features/archive/paused/feature/2026-11-28_来源节点移除手动路径入口` | active-需用户界面验收 | 是（52 行） | 无 | — |
| SC-L10-07 | 并入 `.agents/features/archive/paused/feature/2026-12-06_素材导入与设备表单` | active-未验证 | 追加 `### S9` | 无 | **并入已有**（验收场景） |
| SC-L10-08 | 并入 `.agents/features/archive/paused/feature/2026-12-06_素材导入与设备表单` | active-未验证 | 追加 `### S10` | 无 | **并入已有**（验收场景） |
| SC-L10-09 | `.agents/features/archive/paused/feature/2026-11-28_外部引用子帧组只登记登记成员` | active-未验证 | 是（53 行） | 无 | — |
| SC-L10-10 | `.agents/features/archive/paused/feature/2026-11-28_汇集文件到节点结果目录` | active-未验证 | 是（52 行） | 无 | — |
| SC-L10-11 | `.agents/features/archive/paused/bugfix/2026-11-28_启动复制按钮只执行当前节点` | active-未验证 | 是（52 行） | 无 | — |
| SC-L10-12 | `.agents/features/archive/paused/feature/2026-11-28_提取文件单选与多选端口形态` | active-未验证 | 是（52 行） | 无 | — |
| SC-L10-13 | `.agents/features/archive/paused/feature/2026-11-28_导入文件夹显示成员列表` | active-需用户界面验收 | 是（59 行） | 无 | — |
| SC-L10-14 | `.agents/features/archive/paused/feature/2026-11-28_节点结果作用域与删除撤销` | active-未验证 | 是（60 行） | 无 | — |
| SC-L10-15 | `.agents/features/archive/paused/bugfix/2026-11-28_未使用输出槽返回阻塞值` | active-未验证（bugfix） | 是（50 行） | 无 | — |
| SC-L10-16 | `.agents/features/archive/paused/feature/2026-11-28_坏像素修复单节点` | active-未验证 | 是（60 行） | 无 | — |
| SC-L10-17 | `.agents/features/archive/paused/feature/2026-11-28_校准图像单张与批量合并节点` | active-未验证 | 是（59 行） | 无 | — |
| SC-L10-18 | `.agents/features/archive/paused/feature/2026-11-28_CFA平场通道均衡单张节点` | active-未验证 | 是（52 行） | 无 | — |
| SC-L10-19 | `.agents/features/archive/paused/feature/2026-11-28_X-Trans伪影修复单张节点` | active-未验证 | 是（51 行） | 无 | — |
| SC-L10-20 | `.agents/features/archive/paused/feature/2026-11-28_配准参考帧三策略` | active-未验证 | 是（59 行） | 无 | — |
| SC-L10-21 | `.agents/features/archive/paused/feature/2026-11-28_配准部分成功发布成功帧` | active-未验证 | 是（53 行） | 无 | — |
| SC-L10-22 | `.agents/features/archive/paused/feature/2026-11-28_Drizzle序列与逐帧权重保留` | active-未验证 | 是（52 行） | 无 | — |
| SC-L10-23 | `.agents/features/archive/paused/bugfix/2026-11-28_叠加显式归一化参数传递` | active-未验证（bugfix） | 是（49 行） | 无 | — |
| SC-L10-24 | `.agents/features/archive/paused/bugfix/2026-11-28_剔除图零阈值拒绝` | active-未验证 | 是（49 行） | 无 | — |
| SC-L10-25 | `.agents/features/archive/paused/feature/2026-11-28_叠加在临时副本上执行` | active-未验证 | 是（49 行） | 无 | — |
| SC-L10-26 | `.agents/features/archive/paused/feature/2026-11-28_裁剪选区编辑与原图坐标` | active-未验证 | 是（50 行） | 无 | — |
| SC-L10-27 | `.agents/features/archive/paused/bugfix/2026-11-28_单成员文件夹按序列命令裁剪` | active-未验证（bugfix） | 是（49 行） | 无 | — |
| SC-L10-28 | `.agents/features/archive/completed/feature/2026-11-28_移除通用命令节点` | completed | 是（43 行） | 无 | — |
| SC-L10-29 | `.agents/features/archive/paused/refactor/2026-11-28_业务节点显式注册与离线翻译` | active-未验证（refactor） | 是（58 行） | 无 | — |
| SC-L10-30 | `.agents/features/archive/completed/feature/2026-11-28_六阶段十六分组分类与排序` | completed | 是（44 行） | 无 | — |

合计：**25 个新活动 Feature、2 个归档（completed/feature）、3 条并入已有、0 条未落地**。工作性质：25 条 feature、2 条 bugfix（SC-15、SC-23）、1 条 bugfix（SC-27）、1 条 refactor（SC-29）；其余按登记表建议。

## 2. 附件搬迁明细

无。源目录 `.agents/features/archive/2026-11-28-02-autostretch-node/` 只有 7 个 Markdown 文件、0 附件，不存在需要 `mv` 的证据文件；未创建任何 `evidence/` 目录。

## 3. 未能落地的场景（原因）

无未落地场景。以下为按授权调整处理方式的两类情况：

1. **3 条改为并入**（SC-L10-05、07、08）。按本 lane 任务要求，只在目标 Feature 的「验收场景」追加一节，**没有改动它们的其他节**。因此：
   - `2026-12-06_预览倍率与快速预览` 追加 `### S11：调参失败保留上次结果并淡入替换`（在 S10 之后、`## 影响文件` 之前）。
   - `2026-12-06_素材导入与设备表单` 追加 `### S9：来源节点只输出绝对路径` 与 `### S10：子帧组复制导入落到一个工作区目录`。
   - 上述两个文件的 `## 影响文件` 未追加登记行，与 lane brief「并在影响文件登记」不同；本轮以任务书「不要动它的其他节」为准，登记信息由此表承载。两个 Feature 的 `## 影响文件` 里原有「8 个未执行验收场景」的表述因此与现在的场景数（10 个）不一致，留给主 Agent 决定是否修正。
2. **2 条归档为 completed**（SC-L10-28、SC-L10-30）。判定依据不是「旧 Feature 说过完成」，而是现行代码、注册用例与长期文档三者对齐：注册表为显式 66 项业务节点（`extension/siril/registry.py` 末尾 `NODE_DEFINITIONS`）、`tests/nodes/test_registration.py` 断言 16 个分类的逐类节点计数（4/2/5/2/4/3/6/4/5/4/9/3/5/6/3/1 = 66）、`docs/domains/node-list.md` 首段统计与 16 个二级标题一致。这两个场景都不依赖真实宿主交互即可判定成立；宿主目录渲染仍在日志的「未覆盖」中保留。

## 4. 实际运行的命令

只读核对与自检，未运行 pytest、未启动宿主、未跑 pnpm / ruff / MCP：

| 命令 | 结果 |
| --- | --- |
| `ls .agents/features/`、`ls .agents/features/archive/{completed,abandoned}` | 确认现有 12 个活动 Feature 与归档布局，避免新建同名目录 |
| `wc -l .agents/features/archive/2026-11-28-02-autostretch-node/*` | 7 文件 / 3,619 行，附件 0 |
| `sed -n` / `read` 读 `PRD.md` 全文、`TEST.md` 全文、`DEV.md` 全文、`docs/domains/{siril,workflow,node-list}.md` 相关段 | 提取本区间 30 条的需求原文与决定来源 |
| `grep -n '^    "' extension/siril/command_presentation.py`、`sed -n '325,375p'` | 确认 `PUBLIC_WORKFLOW_GROUPS` 为 16 个分组 |
| `sed -n '180,230p' tests/nodes/test_registration.py` | 确认分类计数断言与 `shadowsclip` 浮点范围断言存在及其位置 |
| `grep -n "GROUPS" -A 40 extension/siril/command_presentation.py` | 确认分组定义与序列变体归组逻辑 |
| `sed -n '1,60p' extension/siril/registry.py` | 确认 66 项业务节点显式注册 |
| `sed -n '25,50p' extension/siril/node.py` | 确认 `path_output()` 用 `ExecutionBlocker(None)` 占位 |
| `sed -n` 读 `nodes/bad_pixels.py`、`calibration.py`、`registration.py`、`stacking.py`、`cropping.py`、`batch.py`、`flat.py`、`xtrans.py` | 确认各场景的实现分支与错误分支位置 |
| `sed -n '1,60p' astrophoto/storage/node_results.py`、`120,230p` | 确认 `publish()` / `publish_version()` / `retire()` 语义 |
| `sed -n` 读 `nodes/scientific.py`、`astrophoto/storage/aggregation.py`、`frontend/src/host/runFileNode.ts`、`extension/siril/frontend/SingleImagePreview.tsx` | 确认来源端口、汇集复制、单节点提交与预览失败态 |
| `python - <<'PY' …`（只读自检） | 28 份新日志六章节齐全；两个并入文件的追加节落在 `## 影响文件` 之前 |
| `python - <<'PY' …`（插入追加节） | 见 §5-3 的换行符说明 |

## 5. 未覆盖与风险

1. **没有运行任何自动化断言**。所有「当前验证」都是静态阅读；历史记录里的 passed 数字（158 通过、76 项 Chromium 等）来自 2026-11-28 至 2026-12-05 的历史，本轮未复跑，日志中均标为「未执行」或「历史记录」。
2. **报告证据路径有一处错误需更正**：`report-05-siril.md` 把自动拉伸实现写在 `nodes/autostretch.py:40-51`，现行文件是 `extension/siril/nodes/autostretch.py`（`Parameter("shadowsclip", …, -2.8)`、`Parameter("targetbg", …, 0.25, …, 0, 1)`）。本 lane 的日志按实际路径书写，未改他人报告。
3. **两个并入文件的换行符不同**（`2026-12-06_预览倍率与快速预览` 为 CRLF，`2026-12-06_素材导入与设备表单` 为 LF）。追加节用插入脚本按各文件原有换行符写入，未做全文件换行统一，避免产生无关 diff。
4. **发现一处历史需求与现行契约的偏差，已作为待决定写进 SC-L10-04**：2026-11-28 的 R3 要求「不保留候选历史、不另建正式 outputs」，而现行 `astrophoto/storage/node_results.py` 同时提供 `publish_version()`／`mark_formal_version()` 与 `versions/<版本>` 目录，`docs/domains/siril.md`、`docs/domains/workflow.md` 已把该机制写成现行契约（AutoStretch 为队列保留交付版本）。日志把「当前结果」与「队列交付版本」并存记为该 Feature 的 Q1，需用户确认，未推断为放弃或完成。
5. **SC-L10-17 遗留待决项**：校准节点的 `-cc=bpm`（坏像素图档位）历史无用户追认记录，登记表原属 SC-L10-60 的候选问题；本条日志只把它列为 Q1，避免与候选能力台账重复定状态。
6. **命名沿用了登记表建议**：`2026-11-28_外部引用子帧组只登记登记成员` 的「只登记登记成员」读起来重复，含义是「只登记已登记的成员」。为保持与 `report-05-siril.md` 一一对应未改名；若主 Agent 要统一命名，需同步本报告与登记表。
7. **未复核的旧结论**：`TEST.md` 中「真实宿主视觉验收」「真实观测数据」「真实 X-Trans 样本」「第二物理卷」四类缺口在对应日志里都保留为未覆盖，没有因为归档或重建而被当作通过。
8. **未触碰**：未删除任何旧归档目录（`.agents/features/archive/2026-11-28-02-autostretch-node/` 仍在原位），未改 `docs/`、`AGENTS.md`、代码、测试、`locales/`、`frontend/`、`mcp/`，未执行 `git add/commit`。
