# report-05-build-frontend-a

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B1（第五阶段 Wave 2：建目标 Feature） |
| 分配区间 | `report-05-frontend.md` 场景登记表中的 **SC-L9-01 至 SC-L9-27**（27 条） |
| 仓库 HEAD | `d9807ba`，工作树未提交；本轮未执行 reset/checkout/stash |
| 执行时间 | 2026-12-06（夜） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `high`（无法自证模型标识，沿用配置） |
| 源证据 | `report-05-frontend.md` §1 对应行、§2 逐源文件处置、§3 逐附件处置；只读核对了 `archive/2026-11-27-02-frontend-host-alignment/` 的 PRD/DEV/TEST/DESIGN_SYSTEM 全文与 `frontend/src`、`extension/`、`docs/architecture/frontend.md` 的相关行 |
| 写入范围 | 27 个 Feature 的 `log.md`、SC-L9-01 的 `evidence/DESIGN_SYSTEM.md`、本报告。未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除任何旧归档目录或文件；未 `git add/commit` |

## 1. 逐场景落地表

状态与工作性质沿用登记表；行数为落地后的实际行数（要求 30–50）。全部 27 条六章节齐全、无 Markdown 链接（不依赖将被删除的旧归档）。

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L9-01 | 活动 `2026-11-27_Siril软件管理控件改用设计系统`（42 行） | active-需用户界面验收 / refactor | 是 | `evidence/DESIGN_SYSTEM.md` | 否 |
| SC-L9-02 | 活动 `2026-11-27_PixInsight规划开关保留禁用`（41 行） | active-需用户界面验收 / refactor | 是 | 无（按名引用） | 否 |
| SC-L9-03 | 活动 `2026-11-27_项目添加素材复选列表`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-04 | 活动 `2026-11-27_素材导入三处复选控件`（41 行） | active-需用户界面验收 / refactor（内含待决定） | 是 | 无 | 否 |
| SC-L9-05 | 活动 `2026-11-27_Siril比较面板参数控件`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-06 | 归档 `archive/abandoned/refactor/2026-11-27_绘图节点工具栏设计系统替换`（41 行） | abandoned / refactor | 是 | 无 | 否 |
| SC-L9-07 | 活动 `2026-11-27_来源节点异步素材控件`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-08 | 活动 `2026-11-27_来源节点异步名称不残留旧值`（40 行） | active-未验证 / bugfix | 是 | 无 | 否 |
| SC-L9-09 | 活动 `2026-11-27_直传恢复动作按钮`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-10 | 活动 `2026-11-27_素材重定位与校准主帧`（41 行） | active-需用户界面验收 / refactor（内含待决定） | 是 | 无 | 否 |
| SC-L9-11 | 活动 `2026-11-27_设备列表空态与分页刷新`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-12 | 活动 `2026-11-27_节点预览操作按钮`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-13 | 活动 `2026-11-27_导入流程按钮与移除图标`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-14 | 活动 `2026-11-27_素材筛选浮层按钮`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-15 | 活动 `2026-11-27_Siril命令用法折叠`（40 行） | active-需用户界面验收 / refactor（内含待决定） | 是 | 无 | 否 |
| SC-L9-16 | 活动 `2026-11-27_存储位置编辑浮层`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-17 | 活动 `2026-11-27_目录浏览路径导航按钮`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-18 | 活动 `2026-11-27_图像比较工具栏按钮`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-19 | 活动 `2026-11-27_子帧分页与关联组合入口`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-20 | 活动 `2026-11-27_节点树书签按钮与图标`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-21 | 活动 `2026-11-27_存储状态徽章`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-22 | 活动 `2026-11-27_比较面板分隔器与窄屏`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-23 | 活动 `2026-11-27_统一折叠控件接入`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-24 | 活动 `2026-11-27_主题语义变量映射`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-25 | 活动 `2026-11-27_存储重排手柄`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-26 | 活动 `2026-11-27_比较帮助提示`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |
| SC-L9-27 | 活动 `2026-11-27_软件图标与子帧组链接`（41 行） | active-需用户界面验收 / refactor | 是 | 无 | 否 |

统计：活动目录 **26**，归档目录 **1**（abandoned/refactor），并入已有 **0**，未落地 **0**。

## 2. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `.agents/features/archive/2026-11-27-02-frontend-host-alignment/assets/DESIGN_SYSTEM.md` | `.agents/features/2026-11-27_Siril软件管理控件改用设计系统/evidence/DESIGN_SYSTEM.md` | 14,425 B → 14,656 B | SC-L9-01（设计系统不变式唯一载体） |

- 搬迁方式为普通 `mv`；旧目录其余文件（PRD/DEV/TEST）原样保留，未删除。
- 选择 SC-L9-01 的原因：登记表与该文档的共同起点是「用设计系统组件替换自研实现、保留业务语义」这条不变式，它由历史 PRD 第 2 条的获批决定确立，SC-L9-01 正是该决定的首个落地场景；组件复用表、主题变量、布局交互与视觉验收段为 SC-L9-01…31 的共同规范依据，其余场景只在 log 中按名引用 `DESIGN_SYSTEM.md`。
- **搬迁时对副本做了三处规范化（正文其余未改）**：①仓库相对链路由 `../../../../../` 改为 `../../../../`（新目录深度少一级）；②3 处此后已移动的源码路径更新为当前路径（`library/components/equipmentFields.tsx` → `equipment/components/equipmentFields.tsx`、`host/fitsSource.tsx` → `features/nodes/sources/fitsSource.tsx`、`library/components/DetailAccordion.tsx` → `shared/DetailAccordion.tsx`）；③文件开头加一行来源说明。原因：`tests/packaging/test_document_navigation.py` 会遍历活动 Feature 下的全部 Markdown 并校验链接，未规范化时该门禁失败（实测）。
- 45 张历史截图（`siril-switch-review.png` 等）**全部缺失**，逐条在各 log 的「影响文件 · 证据」中记录「历史截图已丢失（原始名称）」，未声称已迁移；未搬任何截图。

## 3. 未能落地的场景（原因）

无未落地条目。以下 3 条按登记表建成目录，但 log 内标出了与登记表/长期文档不一致的实现缺口，需主 Agent 收口时确认口径：

- **SC-L9-04**：登记表称「三处为 Checkbox」，现行 `ImportAssets.vue` 只有校准主帧一处（`:478-482`），「并行导入」「目标位置」复选在 `frontend/src` 无载体（grep `parallel`/`targetLocation` 0 命中，词条 `assetLibrary.parallelImport` 无调用方）；`docs/architecture/frontend.md:49` 仍写三处。log 记「待决定」，未替用户判定放弃。
- **SC-L9-10**：校准主帧动作有载体（`CatalogCalibration.vue:74-75`），素材级「重定位输入新路径」在现行源码无载体（grep `relocat`/`repath` 0 命中）；`docs/architecture/frontend.md:46` 仍写该输入。log 记「待决定」。
- **SC-L9-15**：共享折叠控件存在，但 `extension/siril/frontend` 已无 `DetailAccordion` 引用，词条 `siril.catalogue.usage`/`requirements` 无调用方，现行节点只剩比较面板 `description` 信息提示；`docs/architecture/frontend.md:71` 仍声称节点内命令用法使用折叠控件。log 记「待决定」，状态保留活动。

另有两处登记表举证位置与实际承载文件不同，已在对应 log 中按实际文件记账：SC-L9-11（`EquipmentList.tsx` 而非 `EquipmentPage.tsx`）、SC-L9-19（`ProjectSubframes.vue:107` 与 `EquipmentDetails.tsx:46`）。

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖 |
| --- | --- | --- |
| `mkdir -p .agents/features/archive/paused/refactor/2026-11-27_Siril软件管理控件改用设计系统/evidence` | 通过 | 建 evidence 目录 |
| `mv .agents/features/archive/2026-11-27-02-frontend-host-alignment/assets/DESIGN_SYSTEM.md .agents/features/archive/paused/refactor/2026-11-27_Siril软件管理控件改用设计系统/evidence/` | 通过 | 附件搬迁 1 个 |
| 生成脚本（27 个 `log.md`，逐场景字段 + 六章节模板） | 通过 | 27 个日志初稿，行数 39–41 |
| 空白行规范化脚本（`## ` 标题前补空行） | 通过，**但 glob 过宽** | 见 §5 风险 1 |
| 六章节/行数/链接自检脚本（31 份日志） | 通过 | 六章节齐全、30–50 行、0 个 Markdown 链接 |
| `python` 修正 evidence 副本链路深度与 3 处已移动路径 | 通过 | 32 处相对链路按新深度改写 |
| `uv run pytest -q tests/packaging/test_document_navigation.py` | 通过（4 passed，0.76s） | 活动 Feature 内 Markdown 链接可解析、归档日志六章节齐全 |

未运行：任何 Vitest/Playwright、typecheck、lint、pnpm 构建、真实宿主（8188）、Siril、MCP 客户端。原因：本 lane 只做文档建档，派发说明禁止启动宿主与前端构建；场景验证状态因此在各 log 中标为「未执行」。

## 5. 未覆盖与风险

1. **写入越界（需主 Agent 知情）**：空白行规范化脚本使用 `2026-11-27_*/log.md` 通配，同时命中了并行 lane 已建的 4 个目录（`2026-11-27_导入模式单选无现行载体`、`2026-11-27_视觉验收证据格式写入长期文档`、`2026-11-27_项目树行保留自研行交互`、`2026-11-27_单选适配保留单项禁用`）。改动仅为「`## ` 标题前补一个空行 + 文件末尾保留单个换行」，未改任何文字内容，行数仍在 30–50；但这是本 lane 的边界失误，若对应 lane 需要原样字节，请以其自身产物为准重新生成这 4 份。
2. **evidence 副本非逐字节复制**：`DESIGN_SYSTEM.md` 为保证文档门禁通过做了路径深度与 3 处源码路径规范化（见 §2），并在文件头写明来源与改动。若主 Agent 要求历史附件保持原样，可改为在 `docs/` 承接该文档后删除副本，但这会与「不变式唯一载体」的要求冲突。
3. **长期文档与代码不一致仍未修**：`docs/architecture/frontend.md:46,49,71` 三处描述与现行实现不同（重定位输入、导入三处复选、Siril 命令用法折叠）。本轮按约束未改 `docs/**`，冲突已写进 SC-L9-10、SC-L9-04、SC-L9-15 的 log。
4. **无任何场景通过验收**：27 条全部缺本轮测试与真实宿主证据；`completed` 为 0。日志中的「历史台账称已通过」均标为历史记录，未按通过计。
5. **活动 Feature 数量**：本轮新增 26 个活动目录，与并行 lane 新建项叠加后 `.agents/features/` 下活动目录显著增多；若主 Agent 计划收口时再做合并，请优先合并同源界面批次（如 SC-L9-11/13/19 与 SC-L9-16/17/21/25 同为存储与设备页控件替换）。
6. **未验证的登记表差异**：SC-L9-11、SC-L9-19 的举证文件与登记表不同，可能影响主 Agent 的全局注册表交叉引用；本报告与对应 log 已按实际文件记录，未回改登记表。
