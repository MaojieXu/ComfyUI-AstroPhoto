# 双语适配缺口审计

## 当前状态

- 状态：**活动**（research，2026-12-08 建档）。只做盘点与清单，**未获准修改实现**。
- 目标与范围：找出项目中「应当中英双语、实际只覆盖一种语言或依赖运行时回退」的位置，给出可核对清单（位置、触发条件、影响）。范围先按 `frontend/src`、`extension/siril/frontend`、`locales/`、Python 节点声明与后端错误文案；MCP、docs、CLI 输出是否纳入待 R2 确认。
- 当前进度：完成初筛（词条对称性、CJK 字面量分布、门禁覆盖方式、宿主语言归一），见「方案与决策」已核对事实与 G1–G5；已跑通 3 项静态门禁（S2、S4 及错误码文案门禁）。
- 剩余工作：按 R2/R3 确认后，对 G1–G5 逐项取证并给出缺口清单；补做 S2–S5 验证。
- 待决定事项：R2（审计边界）、R3（缺口是就地修复还是另立修复 Feature）、C1（清单落点）。

## 当前需求

- **R1（已确认）**：建立 Feature 专门负责盘点双语未适配位置；本 Feature 输出调查与清单，不直接改业务代码。
- **R2（待确认）**：审计边界是否包含非前端用户可见面——MCP 工具说明、`docs/`、`scripts/` 与 CLI 输出、诊断导出原文。
- **R3（待确认）**：发现缺口后的处理口径——在审计 Feature 内就地修复，还是只登记并另立修复 Feature。

## 方案与决策

已核对事实（2026-12-08，一次性脚本静态统计，未固化为测试）：

- 词条文件 en/zh 键集合完全对称、无空值：`sidebar.json` 807/807、`assets.json` 361/361、`mcp.json` 35/35、`extension/siril/frontend/locales/siril.json` 233/233、`locales/main.json` 63/63。
- 值完全相同的条目均为技术缩写，不属缺口：`L/R/G/B/Hα/OIII/SII`、`ISO`、`FWHM`、`1/2`、`ComfyUI`、`NOMAD/APASS/Gaia/sRGB/Rec. 2020/Lanczos2-4/CFA/Drizzle/Turbo/k-MAD/RBF`、`nodeCategories.Siril`。
- `locales/en/nodeDefs.json` 不存在且非缺失：英文节点名与描述由 `NodeDefinition` 的 `LocalizedText` 默认值承载；`scripts/siril_locales.py` 只生成 zh 的 `nodeDefs.json` 与两侧 `nodeCategories`。
- 前端 CJK 字面量仅 7 个文件（`extension/siril/frontend/{CommonNodePreview,CropRegion,SirilNodes,SingleImagePreview}.tsx`、`optionLabels.ts`、`frontend/src/features/nodes/sources/fitsSource.tsx`、`frontend/src/host/sidebar.ts`），均为 `locale === 'zh' ? … : …` 双语三元；`astrophoto/` 后端 Python 仅 `host/native_dialog.py` 含 CJK，且同为双语取值。

缺口候选区（**候选，未逐项取证**）：

- **G1 动态键绕过门禁**：`tests/packaging/test_frontend_translation_keys.py` 只扫描字面量 `t(['"…'"])`；`t(installKey)`、`t(a ? 'x' : 'y')`、`t(key + 'Help', fallback)`、`t(label)` 等运行时键不在覆盖内（`SirilSettings.tsx`、`SirilNodes.tsx`、`TaskPanel.vue`、`StorageLifecyclePanel.vue`、`useStorageLifecycle.ts`、`DiagnosticsDialog.vue`、`EquipmentForm.tsx` 等），缺键只在真机暴露。
- **G2 非词条原文直出**：`t(key, parameter.label)` 回退到后端标签、Siril CLI 原始输出（`astrophoto/system/runlog.py`、诊断导出）直接进界面，语言不受切换控制。
- **G3 宿主语言归一**：`frontend/src/host/locale.ts` 与 `normalizeLocale` 只支持 en/zh，宿主设为 ja/fr 等语言时全站回退英文；需确认是否为期望行为。
- **G4 非前端面语言**：MCP 工具说明为英文单语（`mcp/src/astrophoto_mcp/tools/schemas/*.py`）；`docs/` 为中文单语；`scripts/` 输出语言未核对。
- **G5 发布与宿主标签**：`js/main.js` 构建产物与源码词条一致性、ComfyUI 节点目录与设置项标签在真实宿主的显示未核对。

## 验收场景

### S1：词条键对称（关联 R1）
- 前置条件：5 组 en/zh 词条文件可读。
- 操作与输入：递归展开叶子键，比较键集合、空值与同值条目。
- 预期结果：键集合一致、无空值；同值条目可逐条解释为技术缩写。
- 当前验证：**已执行静态统计**（2026-12-08，一次性脚本），结果对称、同值条目均为缩写；未固化为自动化用例。

### S2：字面量键门禁（关联 R1）
- 前置条件：项目独立 uv 环境可用。
- 操作与输入：`uv run pytest tests/packaging/test_frontend_translation_keys.py`。
- 预期结果：全部通过；公共源码只用公共字典，Bundle 源码可用公共键加 Siril 字典。
- 当前验证：**已执行**（2026-12-08，`uv run pytest tests/packaging/test_frontend_translation_keys.py -q` → 2 passed）；`tests/packaging/test_error_catalog_translations.py` 同批执行 → 2 passed（后端错误码 en/zh 均有非空文案）。

### S3：动态键与运行时回退（关联 R1、R3）
- 前置条件：真实宿主 8188 已开库。
- 操作与输入：中英切换后遍历动态键入口——Siril 软件候选/安装动作、任务面板状态、存储生命周期恢复动作、节点参数标签与帮助、诊断导出按钮。
- 预期结果：无键名裸露、无空白文案；回退文案与当前语言一致。
- 当前验证：**未执行**（需先确认 R3 是否含真机验证范围）。

### S4：双语资源漂移（关联 R1）
- 前置条件：同上。
- 操作与输入：`uv run python -m scripts.siril_locales --check`。
- 预期结果：退出码 0；不一致时提示刷新命令。
- 当前验证：**已执行**（2026-12-08，`uv run python -m scripts.siril_locales --check` → 退出码 0）。

### S5：非 en/zh 宿主语言回退（关联 R2）
- 前置条件：宿主语言设为 ja 或 fr。
- 操作与输入：打开侧栏、素材库、Siril 设置。
- 预期结果：待 R2 确认期望（全站英文，或至少不出现混排）。
- 当前验证：**未执行**，预期未确认。

## 影响文件

- 2026-12-08｜新增｜`.agents/features/2026-12-08_双语适配缺口审计/log.md`｜建立审计 Feature 记录。

## 关键变化

- 2026-12-08：建立 Feature。仅登记范围与初筛事实，未修改实现、测试、docs、前端、`locales/` 或 MCP。
- 2026-12-08：跑通字面量键门禁、错误码双语门禁与 `scripts.siril_locales --check`（均通过）；动态键、真机切换、非 en/zh 回退仍未验证。
