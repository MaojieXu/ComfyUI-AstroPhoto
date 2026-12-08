# report-05-build-library-http-b

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B13（library-http，后半段） |
| 分配区间 | `report-05-library-http.md` 场景登记表的 **SC-L12-31 … SC-L12-59**（29 条） |
| 写入范围 | 仅新建活动/归档 Feature 目录与 `log.md`、3 处并入已有 Feature 的验收场景追加、本报告；未改 `docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`、`mcp/`、他人报告；未删除或移动任何旧目录；未执行 `git add/commit` |
| 实际模型 | 任务指定 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`；本子 Agent 无法自证运行时标识，如实披露为「任务指定，未自证」 |
| 基线 | 只读核对工作树与 `report-05-library-http.md`；未做 git 写操作 |
| 结果 | 新建 **26** 个目录（活动 9、归档 15、放弃 2），**并入已有 3**，未落地 0，附件搬迁 0 |

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L12-31 | `2026-12-05_校准尺寸与通道差异提示`（活动） | active-待决定候选 | 是 | 无 | — |
| SC-L12-32 | `2026-11-22_同类型校准新绑定替换旧绑定`（活动，追加 S3） | 已有（保持 active-未验证） | 是（原文件） | 无 | `2026-11-22_同类型校准新绑定替换旧绑定` |
| SC-L12-33 | `archive/completed/feature/2026-12-05_校准批量绑定与部分失败` | completed | 是 | 无 | — |
| SC-L12-34 | `archive/completed/feature/2026-12-05_主帧Bias校准状态提示` | completed | 是 | 无 | — |
| SC-L12-35 | `2026-12-05_参数变更保留校准绑定`（活动） | active-未验证 | 是 | 无 | — |
| SC-L12-36 | `archive/completed/feature/2026-12-05_导入辅助仅按文件名` | completed | 是 | 无 | — |
| SC-L12-37 | `2026-11-22_重复导入同一来源以冲突拒绝`（活动，追加 S3） | 已有（S2 运行证据补录） | 是（原文件） | 无 | `2026-11-22_重复导入同一来源以冲突拒绝` |
| SC-L12-38 | `archive/completed/feature/2026-12-05_导入缺省Binning为1` | completed | 是 | 无 | — |
| SC-L12-39 | `archive/completed/feature/2026-12-05_导入时加入项目` | completed | 是 | 无 | — |
| SC-L12-40 | `archive/completed/feature/2026-12-05_素材筛选支持未知值` | completed | 是 | 无 | — |
| SC-L12-41 | `archive/completed/feature/2026-12-05_素材批量编辑仅更新选定字段` | completed | 是 | 无 | — |
| SC-L12-42 | `archive/completed/feature/2026-12-05_素材批量删除逐项确认` | completed | 是 | 无 | — |
| SC-L12-43 | `archive/completed/feature/2026-12-05_素材库不新增预览窗口` | completed（负需求） | 是 | 无 | — |
| SC-L12-44 | `archive/completed/feature/2026-12-05_素材跨文件夹项目引用` | completed | 是 | 无 | — |
| SC-L12-45 | `archive/completed/feature/2026-12-05_项目引用重命名` | completed | 是 | 无 | — |
| SC-L12-46 | `2026-12-06_素材导入与设备表单`（活动，追加 S11） | 已有（S8 运行证据补录） | 是（原文件） | 无 | `2026-12-06_素材导入与设备表单` |
| SC-L12-47 | `archive/completed/feature/2026-12-05_MCP与界面同等业务能力` | completed | 是 | 无 | — |
| SC-L12-48 | `archive/completed/feature/2026-12-05_MCP删除确认与回执查询` | completed | 是 | 无 | — |
| SC-L12-49 | `2026-12-05_MCP分层依赖方向`（活动） | active-未验证 | 是 | 无 | — |
| SC-L12-50 | `archive/completed/refactor/2026-12-05_MCP工具契约平移比对` | completed | 是 | 无 | — |
| SC-L12-51 | `archive/completed/feature/2026-12-05_MCP任务来源索引行为不变` | completed | 是 | 无 | — |
| SC-L12-52 | `2026-12-05_MCP工具注解语义核查`（活动） | active-待决定候选 | 是 | 无 | — |
| SC-L12-53 | `2026-12-05_MCP契约回归载体选择`（活动） | active-待决定候选 | 是 | 无 | — |
| SC-L12-54 | `archive/abandoned/research/2026-12-05_浏览器预检读取FITS片段` | abandoned | 是 | 无 | — |
| SC-L12-55 | `archive/abandoned/feature/2026-12-05_重复文件内容比较与提示` | abandoned | 是 | 无 | — |
| SC-L12-56 | `2026-12-05_Pi自然语言素材导入`（活动） | active-未验证 | 是 | 无 | — |
| SC-L12-57 | `2026-12-05_素材设备预设项目界面验收`（活动） | active-需用户界面验收 | 是 | 无 | — |
| SC-L12-58 | `2026-12-05_素材库批量与筛选界面`（活动） | active-需用户界面验收 | 是 | 无 | — |
| SC-L12-59 | `2026-12-05_设备表单与相机预设界面`（活动） | active-需用户界面验收 | 是 | 无 | — |

统计：新建目录 26（活动 9 / 归档 15 / 放弃 2），并入已有 3，未落地 0。工作性质：feature 21、refactor 3、research 2（活动 8 feature + 1 refactor；归档 14 feature + 1 refactor；放弃 1 feature + 1 research）。

### 与 Wave 1 建议状态的 1 处改判

- **SC-L12-49（MCP 分层依赖方向）由 `completed` 改为 `active-未验证`。** 理由：该场景没有任何用例或门禁证明「依赖方向」，而 Wave 2 的完成门槛是「已实跑且对应场景的用例」。本轮定向扫描还发现 `mcp/src/astrophoto_mcp/runtime/task_origins.py:10` 反向依赖 `..api.status`，与「runtime 为叶子」的目标表述冲突，不能按已完成归档。
- 其余 28 条沿用 Wave 1 的状态建议；其中 SC-L12-32/37/46 因已有 Feature 覆盖，改为追加验收场景而不是新建目录（Wave 1 已提示 SC-16/57/59 的界面部分宜与 `2026-12-06_素材导入与设备表单` 合并；本轮只把「删除项目保留素材」并入该 Feature，SC-57/59 仍按各自的单一界面场景建档，因为字段单位与相机预设不在该 Feature 的 R1–R6 范围内）。

## 2. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| 无 | — | — | SC-L12-31…59 均无单属附件 |

说明：`report-05-library-http.md` §3 记录本 lane 唯一附件是 `archive/2026-12-01-01-library-equipment-http/assets/http-behavior.md`，其所属场景为 SC-L12-06（A 段，不属本 lane）；本段 29 条场景没有脚本、JUnit、JSON 或截图。因此本轮零搬迁，也没有需要主 Agent 决定去向的残留附件。

## 3. 未能落地的场景（原因）

无。29 条全部落地（26 新建 + 3 并入）。三条并入项说明：

1. SC-L12-32 → `2026-11-22_同类型校准新绑定替换旧绑定`：同一场景（预检旧主帧 + 令牌复核），该活动 Feature 已有 S1/S2。追加 S3 补本轮运行证据与写入层替换动作（`astrophoto/assets/catalog/writes.py:84-92`），并保持其「未验证」结论。
2. SC-L12-37 → `2026-11-22_重复导入同一来源以冲突拒绝`：其 S2 即「不同来源同内容不做去重」。追加 S3 用本轮实跑替代 S2 的「未运行」，同时保留 S1（同一来源重复提交）未验证的事实。
3. SC-L12-46 → `2026-12-06_素材导入与设备表单`：其 S8 即「删除项目保留素材」。追加 S11 用本轮实跑替代 S8 的「未执行」。

## 4. 实际运行的命令

| # | 命令 | 结果 | 用于哪些场景 |
| --- | --- | --- | --- |
| 1 | `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` | **19 passed / 2.78s** | 33、34、38、44、46 |
| 2 | `uv run pytest -q` 定向 7 节点（`test_library_numeric_filters_…`、`test_batch_library_routes_return_per_item_results`、`test_path_import_project_failure_…`、`test_copy_preview_snapshot_and_independent_identity`、`test_copy_import_preserves_fits_bytes_…`、`test_typed_catalog_import_calibration_and_project_tree`、`test_project_paths_resolve_to_the_project_tree`） | **7 passed / 4.28s** | 36、37、39、40、41、45、46 |
| 3 | `uv run pytest -q tests/integration/test_unified_asset_removal.py` | **20 passed / 13.29s** | 42 |
| 4 | `uv run pytest -q tests/packaging/test_api_inventory.py` | **7 passed / 3.28s** | 50、53 |
| 5 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests` | **384 passed / 12.47s** | 47、48、49、51 |
| 6 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/runtime/host_binding/test_target_discovery.py mcp/tests/domains/library/test_import_recovery.py` | **6 passed / 1.02s** | 51 |
| 7 | `uv run ruff check mcp/src/astrophoto_mcp` | **All checks passed** | 49 |
| 8 | `uv run python -c`（统计 `docs/api/inventory.json` 的 `mcp.local`） | 8 分类合计 **73** | 47 |
| 9 | `grep -rn` 导入方向扫描（`api`/`operations`/`protocol` 对 `tools`、`api → operations`、`protocol → api`；`runtime` 对 `api`） | 前三类 **0 命中**；`runtime → api.status` **1 命中**（`task_origins.py:10`） | 49 |
| 10 | `find frontend/src -iname "*preview*"`、`ls frontend/src/features/assets \| grep -ci prev` | 素材目录 **0**；预览组件只在 `frontend/src/features/nodes/preview/` | 43 |
| 11 | `find docs/api -name "*.json"` | 仅 `docs/api/inventory.json` | 53 |
| 12 | `find mcp/tests -name "*.py" \| grep -i "target\|origin\|recovery"`、`git ls-files benchmark` | 任务来源用例在 `mcp/tests/runtime/host_binding/test_target_discovery.py` 与 `mcp/tests/domains/library/test_import_recovery.py`；`benchmark/` 只有 `README.md` | 51、56 |

未运行（原因）：真实 ComfyUI 宿主与 8188、`pnpm` 全部命令、MCP 真实客户端与 Pi 联调、Siril；`tests/integration` 全量与覆盖门禁（属 A 段与主 Agent 收口）。本 lane 未运行全量测试。

## 5. 未覆盖与风险

1. **界面场景全部未预览（57、58、59，以及 43 的界面侧）**：只做了源码静态核对，`pnpm -C frontend test` 未运行。三个活动 Feature 均标「需用户界面验收」，不得视为已验收。
2. **Pi 联调证据链断裂（56）**：`benchmark/checks/pi_astrophoto.py` 从未被跟踪且当前不存在，`.artifact/` 现存 4 份与 MCP 布局排查相关的文本，历史「一次通过」无法复核；log 只记结论与缺失，未声称已迁移。
3. **SC-49 的改判可能与其他 lane 的口径不一致**：Wave 1 建议 `completed`，本 lane 依据「无用例即不入归档」的完成门槛改为活动，并在日志中写明反向依赖证据。若主 Agent 采用更宽口径，可再归档，但需先补一条能失败的依赖方向门禁。
4. **HTTP 覆盖缺口仍在**：SC-33（`/catalog/calibration-bindings/batch`）与其同批 8 条缺项没有 HTTP 用例，相关日志在「未覆盖项」里如实标注；覆盖门禁本身是 A 段的 SC-L12-05，本轮未动。
5. **并入三条改变了他人文件的验证状态表述**：均在追加场景里明确「本条以运行证据替代 Sx 的未运行」，未改写原文段落；主 Agent 复核时请确认这种追加方式符合归档门禁的校验规则。
6. **六章节自查**：26 份新建 `log.md` 用脚本逐份校验六个二级标题齐全、行数 39–48 行、无 Markdown 链接；3 份并入文件保持原行数区间（54/54/138）且结构未变。
