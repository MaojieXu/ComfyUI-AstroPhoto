# report-05-build-library-http-a

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B12（第五阶段 Wave 2：建目标 Feature、搬证据、写映射） |
| 分配区间 | `report-05-library-http.md` 场景登记表**前 30 条**：SC-L12-01 至 SC-L12-30 |
| 仓库 HEAD | `d9807ba`，工作树未提交；本轮未 reset/checkout/stash，未 `git add/commit` |
| 执行时间 | 2026-12-06（夜） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`（无法自证模型标识，沿用配置） |
| 源证据 | `report-05-library-http.md` §1 前 30 行、§2 逐源文件处置、§3 逐附件处置、§6 运行清单；另只读核对了 `astrophoto/api/{routes,contract}.py`、`astrophoto/equipment/{devices,trains}/**`、`astrophoto/assets/{catalog,library,direct_imports,projects}/**`、`astrophoto/database/*_models.py`、`tests/{packaging,backend,integration}/**`、`frontend/src/i18n/locales/zh/sidebar.json` |
| 写入范围 | 26 份 `log.md`（活动 7、归档 19）、1 个 `evidence/` 目录（1 个附件，普通 `mv`）、本报告。未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除任何旧归档目录或未搬文件；未改动他人日志 |

统计：**活动 7**、**归档 19**（`completed/refactor` 4、`completed/feature` 15）、**附件搬迁 1**、**并入已有 4**（SC-L12-17/18/28/30）、**未落地 0**。

## 1. 逐场景落地表

状态与工作性质沿用登记表（两处按实测调整，见 §3）。26 份日志均为 30–45 行、六章节齐全、无 Markdown 链接。

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L12-01 | 归档 `archive/completed/refactor/2026-12-01_业务包自持HTTP路由声明`（40 行） | completed / refactor | 是 | 无 | 否 |
| SC-L12-02 | 归档 `archive/completed/refactor/2026-12-01_项目与分类重叠路由顺序`（38 行） | completed / refactor | 是 | 无 | 否 |
| SC-L12-03 | 归档 `archive/completed/refactor/2026-12-01_HTTP清单与参考页由声明生成`（40 行） | completed / refactor | 是 | 无 | 否 |
| SC-L12-04 | 归档 `archive/completed/refactor/2026-12-01_HTTP分层与事务门禁`（40 行） | completed / refactor | 是 | 无 | 否 |
| SC-L12-05 | 活动 `2026-12-01_HTTP成功路径覆盖门禁`（42 行） | active-失败 / bugfix | 是 | 无 | 否 |
| SC-L12-06 | 活动 `2026-12-01_路由断言与测试映射表`（42 行） | active-未验证 / refactor | 是 | `evidence/http-behavior.md` | 否 |
| SC-L12-07 | 活动 `2026-12-04_素材原件移动后重定位引用`（42 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L12-08 | 归档 `archive/completed/feature/2026-12-01_设备PATCH省略与显式空值`（38 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-09 | 归档 `archive/completed/feature/2026-12-01_设备删除影响令牌与204回执`（39 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-10 | 归档 `archive/completed/feature/2026-12-01_设备字段错误与MCP写入`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-11 | 归档 `archive/completed/feature/2026-12-01_项目批量引用整批回滚`（39 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-12 | 归档 `archive/completed/feature/2026-12-01_直传发布回执失败仍可查询`（39 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-13 | 活动 `2026-12-01_素材设备HTTP真实宿主验收`（41 行） | active-未验证 / refactor | 是 | 无 | 否 |
| SC-L12-14 | 活动 `2026-12-01_发行物可加载验收`（41 行） | active-未验证 / refactor | 是 | 无 | 否 |
| SC-L12-15 | 活动 `2026-12-01_Copy预检逐帧移除界面`（42 行） | active-需用户界面验收 / feature | 是 | 无 | 否 |
| SC-L12-16 | 归档 `archive/completed/feature/2026-12-05_设备技术字段与单位`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-17 | `已有:2026-11-22_设备与组合名称唯一校验`（`archive/completed/feature/`） | completed / feature | 不适用（未新建） | 无 | 是（补「验收场景」S1 已覆盖） |
| SC-L12-18 | `已有:2026-11-22_设备组合保存不完整配置与已配置状态`（活动）+`已有:2026-11-22_归档设备禁止新增组合引用`（归档） | completed / feature | 不适用（未新建） | 无 | 是（两个子行为分别已有 S1/S1-S2） |
| SC-L12-19 | 归档 `archive/completed/feature/2026-12-05_素材设备快照不回写`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-20 | 归档 `archive/completed/feature/2026-12-05_拍摄预设独立持久化`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-21 | 归档 `archive/completed/feature/2026-12-05_相机预设匹配去重`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-22 | 归档 `archive/completed/feature/2026-12-05_拍摄参数自动收录预设`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-23 | 归档 `archive/completed/feature/2026-12-05_预设删除后重新收录`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-24 | 归档 `archive/completed/feature/2026-12-05_删除相机连带删除预设`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-25 | 归档 `archive/completed/feature/2026-12-05_按预设批量应用已知参数`（41 行） | completed / feature（登记表为 active-未验证，见 §3） | 是 | 无 | 否 |
| SC-L12-26 | 归档 `archive/completed/feature/2026-12-05_主帧图像结果单独选择相机`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-27 | 活动 `2026-12-05_视频不参与拍摄预设`（41 行） | active-未验证 / feature（登记表为 completed，见 §3） | 是 | 无 | 否 |
| SC-L12-28 | `已有:2026-11-22_校准绑定比较与差异提示`（`archive/completed/feature/`） | completed / feature | 不适用（未新建） | 无 | 是（S2 与「方案与决策」首条已含矩阵） |
| SC-L12-29 | 归档 `archive/completed/feature/2026-12-05_校准比较按主帧类型`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L12-30 | `已有:2026-11-22_校准绑定比较与差异提示`（`archive/completed/feature/`） | completed / feature | 不适用（未新建） | 无 | 是（R2 与 S1 已含 ±1°C） |

工作性质分布：refactor 8（01–04、06、13、14 + 并入项）、feature 21、bugfix 1。**已建目录 26 个，全部为新建，无同名覆盖。**

## 2. 附件搬迁明细

全部用普通 `mv`（同文件系统重命名），共 1 个；旧目录 `archive/2026-12-01-01-library-equipment-http/` 未删除，其 `assets/` 现已为空。

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `archive/2026-12-01-01-library-equipment-http/assets/http-behavior.md` | `2026-12-01_路由断言与测试映射表/evidence/http-behavior.md` | 15,571 B（75 行，61 行数据） | SC-L12-06（主属）；SC-L12-07、SC-L12-25、SC-L12-29 以相对目录名引用，不复制副本 |

未搬附件：`2026-12-05-03-library-integration/` 13 篇全为 Markdown，无附件；`TEST.md:56` 与 `benchmark/checks/pi_astrophoto.py` 等缺失证据属 SC-L12-56/57（本区间之外），未搬。

## 3. 未能落地的场景（原因）

**未落地 0 条**，30 条全部处置。以下 4 条为「并入已有」，未新建目录也未改动他人日志：

1. SC-L12-17（设备与组合名称唯一）：`archive/completed/feature/2026-11-22_设备与组合名称唯一校验` 的 S1 已覆盖「重名创建与改名（空白、大小写、NFC 变体）→ `fields.name=duplicate`」，R2 已含「归档记录继续占用名称」。属同场景既有归档，不再新建。
2. SC-L12-18（组合不完整保存与归档成员）：两个子行为分别落在活动 `2026-11-22_设备组合保存不完整配置与已配置状态`（S1 仅名称创建组合并回读）与归档 `2026-11-22_归档设备禁止新增组合引用`（S1 保留、S2 新增被拒）。
3. SC-L12-28（校准主帧适用类型矩阵）：`archive/completed/feature/2026-11-22_校准绑定比较与差异提示` 的「方案与决策」首条列出完整矩阵，S2 用例 `test_allowed_types` 覆盖。
4. SC-L12-30（校准温度 ±1°C）：同一归档的 R2 与 S1 已写「温度两侧都有值时按 ±1°C 容差比较」，并引用 `tests/backend/test_calibration_rules.py` 4 passed。

**状态与登记表不一致的 2 条（需主 Agent 确认）**：

1. SC-L12-25 由 `active-未验证` 升为 `completed`：本轮实跑 `tests/integration/test_direct_import.py::test_batch_apply_preset_updates_only_matching_camera_and_known_fields` → **1 passed**，断言正是「只写预设已知值、`CAMERA_MISMATCH` 逐项失败」。登记表记 active 的理由是「HTTP 层无集成用例」，该缺口属 SC-L12-05 的覆盖门禁，不在本场景行为内；日志 S1 已写明这是服务级调用且 HTTP 路由未被覆盖。
2. SC-L12-27 由 `completed` 降为 `active-未验证`：在 `tests/`、`mcp/tests/` 检索 `INVALID_ASSET_TYPE` **零命中**，视频分支（`astrophoto/assets/library/batch.py:191-192`）没有任何用例断言。按「已实现但没有测试也进活动」处理。

**未执行的追加**：4 条并入项按「禁止改他人日志」未在其日志内追加「验收场景」小节，仅在本报告登记。若主 Agent 要求实体化，需要授权改这两份既有日志。

## 4. 实际运行的命令

| # | 命令 | 结果 | 覆盖断言 |
| --- | --- | --- | --- |
| 1 | `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` | **11 passed / 4.88s** | 注册声明与清单逐条一致、Siril 组路由按注册出现、渲染页覆盖与新鲜度；四条分层门禁（处理器不触库、业务不依赖 aiohttp、SQL 只在 writers、writes 用调用方事务）。落 SC-L12-01/03/04 |
| 2 | `uv run pytest -q tests/backend/test_projects.py tests/backend/test_equipment.py tests/backend/test_camera_presets.py tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py` | **27 passed / 3.94s** | 项目批量引用回滚、设备域、预设生命周期与 ±1°C/默认 binning、显式相机、校准矩阵与候选。落 SC-L12-11/16/20/21/22/23/24/26/29 |
| 3 | `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` | **19 passed / 9.68s** | 设备 PATCH 省略/null、删除令牌 + 204 空体 + 规范 `X-Request-ID`、字段错误定位、MCP 经公开 HTTP 增删改、项目专用路径解析与改名。落 SC-L12-02/08/09/10 |
| 4 | `uv run pytest -q tests/integration/test_direct_import.py::test_http_publish_commit_error_preserves_queryable_completed_result` | **1 passed / 0.77s** | 回执提交抛错后作业仍 `completed`、`copied` 正确、字节可读。落 SC-L12-12 |
| 5 | `uv run pytest -q tests/integration/test_direct_import.py::test_batch_apply_preset_updates_only_matching_camera_and_known_fields` | **1 passed / 1.11s** | 只写预设已知值、`CAMERA_MISMATCH` 与子帧组分支。落 SC-L12-25 |
| 6 | `uv run pytest -q tests/integration/test_photography_library.py::test_video_filter_must_belong_to_train_and_snapshot_is_stable` | **1 passed / 0.87s** | 滤镜须属组合、快照绑定后不被设备改动回写。落 SC-L12-19 |
| 7 | `uv run pytest -q tests/integration/test_photography_library.py::test_removed_optical_devices_preserve_master_history_and_compare` | **1 passed / 2.13s** | 移除光学设备后仍用历史成员与滤镜比较。落 SC-L12-19/24/29 |
| 8 | `uv run pytest -q tests/integration -m "not host" -p tests.library_http_report`（未传 `--library-http-report`） | **314 passed / 1 skipped / 1 deselected / 186.25s，EXIT=0** | 证明插件只在显式传入输出路径时生效，不带参数时门禁不生效（易漏点） |
| 9 | `uv run pytest -q tests/integration -m "not host" -p tests.library_http_report --library-http-report <临时目录>/report.json` | **314 passed / 1 skipped / 1 deselected / 170.71s，覆盖率 78/86，EXIT=1** | 缺失 8 条：`POST /library/batch-apply-preset`、`POST /catalog/calibration-candidates`、`POST /equipment/by-name/archive`、`GET|POST /equipment/{id}/presets`、`DELETE /equipment/{id}/presets/{preset_id}`、`GET /equipment/{id}/presets/{preset_id}/deletion-impact`、`POST /optical-trains/by-name/archive`。落 SC-L12-05（失败） |
| 10 | `grep -rn "INVALID_ASSET_TYPE" --include=*.py .` / `grep -rn "relocate" docs/api/inventory.json` | 前者仅实现处命中、`tests/` 零命中；后者只剩 `POST /storage/locations/{id}/relocate` | 证明 SC-L12-27 无用例、SC-L12-07 的素材重定位路由确实不存在 |
| 11 | `mv archive/2026-12-01-01-library-equipment-http/assets/http-behavior.md 2026-12-01_路由断言与测试映射表/evidence/` | 成功，15,571 B | 附件迁移 |
| 12 | 自查脚本（`python` 遍历 26 份日志） | 26 文件、0 问题（30–45 行、六章节齐、0 个 Markdown 链接） | 粒度与门禁自查 |

未运行：真实 ComfyUI 宿主（`-m host`）、`pnpm` 与前端用例、`ruff`、`scripts/release.py` 构建与隔离安装、MCP 客户端联调、`tests/packaging/test_document_navigation.py`（由主 Agent 收口）。原因：派发说明禁止启动宿主、前端构建与发行流程，且这些不属本区间 30 条的直接验收面。

## 5. 未覆盖与风险

1. **覆盖门禁仍是红的**：78/86、`EXIT=1` 已由本轮两次实跑确认（其中一次带输出参数）。修法（补 8 条 HTTP 用例 vs 收窄 `LIBRARY_GROUPS`）未定，需主 Agent 授权排期；本阶段不改测试。
2. **聚合归档日志与新拆分目录重叠**：`archive/completed/refactor/2026-12-01_素材设备HTTP分层`（S1–S9）内容覆盖 SC-L12-01/02/03/04/05/06。本轮按「单场景拆分」新建了 6 个目录并在各自「关键变化」注明拆分来源，但聚合日志未改。收口时需决定是否删除或保留为索引，否则同一事实有两份归档。
3. **SC-L12-14 跨 lane 风险**：发行物验收按登记表归本区间，但报告 §2 记「发行属存储/发行 lane」。若该 lane 也建了同名目录，会出现两份；本目录名 `2026-12-01_发行物可加载验收` 未被其他现有目录占用（建时逐一核对）。
4. **4 条并入未实体化**：受「禁止改他人日志」限制，SC-L12-17/18/28/30 只在报告登记，未在既有日志追加指向。若要求「补进验收场景」，需主 Agent 授权。
5. **附件搬迁让旧引用悬空**：`archive/2026-12-01-01-library-equipment-http/assets/` 现为空目录，`PRD.md`/`TEST.md` 及历史报告对 `assets/http-behavior.md` 的提及已失效；旧目录去留由主 Agent 处理，本轮未删除。
6. **SC-L12-06 的「60 行实跑全部通过」引用自调查报告**：本轮只复跑了其中三个文件的 30 条用例（打包 11 + HTTP 19），未逐行重跑 60 行；日志已写清「本阶段调查实跑 + 本轮文件级复跑」，未把 60 行逐行结论记成本轮结果。
7. **两处状态与登记表不同**（SC-L12-25 升、SC-L12-27 降），理由见 §3；若主 Agent 以登记表为准，需要回改这两份日志的状态与 S1 措辞。
8. **界面类场景全部未预览**：SC-L12-15 及并入项的界面部分无本轮证据；`frontend/tests/components/AssetsLibrary.test.ts` 的断言属历史声明，未执行 `pnpm`。
