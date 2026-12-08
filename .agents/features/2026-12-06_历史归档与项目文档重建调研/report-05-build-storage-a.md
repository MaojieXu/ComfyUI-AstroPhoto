# report-05-build-storage-a

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B3（第五阶段 Wave 2：建目标 Feature、搬证据、写映射） |
| 分配区间 | `report-05-storage-init.md` 场景登记表 **前 20 条**：SC-L1-01 至 SC-L1-20 |
| 仓库 HEAD | `d9807ba`，工作树未提交；本轮未 reset/checkout/stash，未 `git add/commit` |
| 执行时间 | 2026-12-06（夜） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`（无法自证模型标识，沿用配置） |
| 源证据 | `report-05-storage-init.md` §1 前 20 行、§2 逐源文件处置、§3 逐附件处置；另只读核对了 `archive/2026-11-22-01-mcp-storage-init/` 的 `01_PRD.md`/`03_TECH.md`/`04_DEV_LOG.md`、`archive/2026-12-05-01-data-directory-optimization/PRD.md`，以及 `astrophoto/storage/**`、`astrophoto/database/manager.py`、`astrophoto/host/extension.py`、`docs/domains/storage.md` 的相关行 |
| 写入范围 | 20 份 `log.md`、2 个 `evidence/` 目录（18 个附件，普通 `mv`）、本报告。未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除任何旧归档目录或未搬文件 |

## 1. 逐场景落地表

状态与工作性质沿用登记表；行数为落地后实际行数（要求 30–45）。20 份日志六章节齐全、无 Markdown 链接（不依赖将被删除的旧归档）。

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L1-01 | 活动 `2026-11-22_空数据根首建四个目录与两份配置`（37 行） | active-未验证 / feature | 是 | 17 个（RUN-001 宿主四类 + host-acceptance.py + RUN-003 四件） | 否 |
| SC-L1-02 | 归档 `archive/completed/feature/2026-11-22_已初始化数据根缺失顶层目录的同次补齐`（32 行） | completed / feature | 是 | `evidence/pytest.xml` | 否 |
| SC-L1-03 | 归档 `archive/completed/feature/2026-11-22_补齐目标被占位时报告路径冲突`（33 行） | completed / feature | 是 | 无（host-acceptance.py 共享，见 §2） | 否 |
| SC-L1-04 | 归档 `archive/completed/feature/2026-11-22_配置缺失或损坏时报告缺项并保留现场`（33 行） | completed / feature | 是 | 无（同上） | 否 |
| SC-L1-05 | 活动 `2026-11-22_数据根不可写时报告并自动重试`（33 行） | active-未验证 / bugfix | 是 | 无（ACL 取证代码共享，见 §2） | 否 |
| SC-L1-06 | 活动 `2026-11-22_数据根写入遇到磁盘空间不足`（33 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L1-07 | 活动 `2026-11-22_目录补齐并发创建后目标消失的诊断`（32 行） | active-未验证 / bugfix | 是 | 无（历史探针未留存） | 否 |
| SC-L1-08 | 活动 `2026-11-22_未知顶层内容的数据根被拒绝开库`（32 行） | active-未验证 / feature | 是 | 无（本轮一次性探针，非附件） | 否 |
| SC-L1-09 | 活动 `2026-11-22_旧布局数据根升级的处置方案`（32 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L1-10 | 活动 `2026-11-22_数据根协调记录与锁限定在数据根内`（33 行） | active-未验证 / refactor | 是 | 无（历史断言共享，见 §2） | 否 |
| SC-L1-11 | 归档 `archive/completed/bugfix/2026-11-22_首建中断后重启复用身份继续`（32 行） | completed / bugfix | 是 | 无 | 否 |
| SC-L1-12 | 归档 `archive/completed/feature/2026-11-22_已开库后的布局复核与安全补建`（34 行） | completed / feature | 是 | 无（`host-init.json` 属 SC-L1-39，见 §3） | 否 |
| SC-L1-13 | 归档 `archive/completed/feature/2026-11-22_旧结构数据库拒绝开库且不迁移`（33 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-14 | 归档 `archive/completed/refactor/2026-12-05_开库由面板请求触发而加载阶段不初始化`（32 行） | completed / refactor | 是 | 无 | 否 |
| SC-L1-15 | 归档 `archive/completed/feature/2026-12-05_开库生命周期九状态与五步骤对外一致`（34 行） | completed / feature | 是 | 无（同上 `host-init.json`） | 否 |
| SC-L1-16 | 归档 `archive/completed/feature/2026-12-05_并发开库请求复用同一次后台尝试`（32 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-17 | 归档 `archive/completed/feature/2026-12-05_开库失败分类与三十秒自动重试`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-18 | 归档 `archive/completed/feature/2026-12-05_关闭期间拒绝新的开库请求`（39 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-19 | 活动 `2026-12-05_重置进行中拒绝开库请求`（32 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L1-20 | 归档 `archive/completed/bugfix/2026-12-05_已有库数据库缺失时报告并保留现场`（33 行） | completed / bugfix | 是 | 无 | 否 |

统计：**活动 8**、**归档 12**（`completed/feature` 9、`completed/bugfix` 2、`completed/refactor` 1）、**并入已有 0**、**未落地 0**、**附件搬迁 18**。工作性质：feature 14、bugfix 4、refactor 2。20 条均无同名或同场景的既有活动 Feature（逐一对比 `.agents/features/` 下 63 个活动目录名称与场景，最接近的 `2026-12-05_存储生命周期单一所有者`、`2026-12-05_开库失败只通知一次`、`2026-12-05_等待用户处理低频检查` 分别讲前端单一所有者、失败通知去重、轮询节奏，与本区间后端场景不同）。

## 2. 附件搬迁明细

全部用普通 `mv`（同文件系统重命名），共 18 个；旧目录未删除，`candidate-python.json`、`source-status.txt` 与 `assets/dev/**`、`assets/reviews/**` 原样保留。

| 旧路径（`archive/2026-11-22-01-mcp-storage-init/assets/test-runs/`） | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `RUN-001/head.txt` | `2026-11-22_空数据根首建四个目录与两份配置/evidence/head.txt` | 42 B | SC-L1-01 |
| `RUN-001/before-install.json` | 同上 `evidence/before-install.json` | 768 B | SC-L1-01（兼证 SC-L1-10） |
| `RUN-001/host-child.py` | 同上 `evidence/host-child.py` | 1,262 B | SC-L1-01 |
| `RUN-001/host-acceptance.py` | 同上 `evidence/host-acceptance.py` | 19,591 B | SC-L1-01（共享：SC-L1-02/03/04/05/08/11） |
| `RUN-001/host/o/01-first-command.json` | 同上 `evidence/host/o/01-first-command.json` | 3,422 B | SC-L1-01 |
| `RUN-001/host/o/after-install-before-start.json` | 同上 `evidence/host/o/` | 407 B | SC-L1-01 |
| `RUN-001/host/o/result.json` | 同上 `evidence/host/o/` | 168 B | SC-L1-01 |
| `RUN-001/host/o/after-first.json` | 同上 `evidence/host/o/` | 973 B | SC-L1-01（兼证 SC-L1-10） |
| `RUN-001/host/o/first-readers.json` | 同上 `evidence/host/o/` | 648 B | SC-L1-01 |
| `RUN-001/host/d/01-first-command.json` | 同上 `evidence/host/d/` | 1,868 B | SC-L1-01 |
| `RUN-001/host/d/after-install-before-start.json` | 同上 `evidence/host/d/` | 420 B | SC-L1-01 |
| `RUN-001/host/d/result.json` | 同上 `evidence/host/d/` | 264 B | SC-L1-01 |
| `RUN-001/host/d/traceback.txt` | 同上 `evidence/host/d/` | 789 B | SC-L1-01 |
| `RUN-003/test_first_load.py` | 同上 `evidence/RUN-003/test_first_load.py` | 2,034 B | SC-L1-01（共享：SC-L1-10 的 `.astrophoto-control` 断言） |
| `RUN-003/execution.txt` | 同上 `evidence/RUN-003/` | 247 B | SC-L1-01 |
| `RUN-003/pytest.xml` | 同上 `evidence/RUN-003/` | 404 B | SC-L1-01 |
| `RUN-003/baseline.json` | 同上 `evidence/RUN-003/` | 8,196 B | SC-L1-01 |
| `RUN-001/pytest.xml` | `archive/completed/feature/2026-11-22_已初始化数据根缺失顶层目录的同次补齐/evidence/pytest.xml` | 974 B | SC-L1-02 |

共享证据归属：`host-acceptance.py`（六类宿主用例 + `deny_mkdir` ACL 夹具）与 `RUN-003/test_first_load.py`、`before-install.json`、`after-first.json` 的唯一持有者是 SC-L1-01 的 `evidence/`。SC-L1-02/03/04/05/08/10/11 的日志以相对目录名引用它们，未复制副本。

## 3. 未能落地的场景（原因）

20 条全部落地，无未落地场景。以下是**未搬附件**与**证据缺口**，需主 Agent 收口时决定：

1. `assets/dev/host-init.json`（2,297 B，10 条 MCP `init` 回执）：登记表把它列给 SC-L1-12/15/39，但主属 SC-L1-39（MCP 初始化工具，已属本区间之外）。为避免把 MCP 闭环证据挂到后端布局场景，**未搬**，留在原目录。
2. `assets/reviews/REVIEW-001_report.txt`、`REVIEW-002_report.txt`、`REVIEW-001_diff.patch`、两篇 `*_code_state.md`：对应 SC-L1-39 与共享边界结论，本区间 20 条无独占关系，**未搬**。
3. `RUN-001/candidate-python.json`（63 个文件 SHA-256）与 `RUN-001/source-status.txt`：构件指纹与基线 `git status`，无单场景语义，**未搬**。
4. 历史宿主截图：本区间源目录无 PNG，不存在丢失需要记录。
5. SC-L1-07 的一次性 `mkdir` 注入探针（历史 LOG-003）未留存，日志已写明「历史探针未留存，不可重放」，未声称已迁移。
6. SC-L1-08 的证据是本轮一次性探针命令，不是文件，日志写明命令与输出。

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖 |
| --- | --- | --- |
| `uv run pytest -q tests/backend/test_storage_init.py::test_host_startup_checks_and_repairs_top_level_directories` | **3 passed** | 单缺/三缺补齐、两份 JSON 字节不变、`runtime` 被普通文件占位 → `INVALID_STORAGE_PATH` 且其余缺项未创建（SC-L1-02/03） |
| `uv run pytest -q tests/backend/test_storage_init.py::test_registered_root_never_reenters_creation_after_manifest_regression tests/integration/test_storage_init.py::test_http_open_preserves_missing_or_invalid_settings_then_retries tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace tests/backend/test_storage.py::test_incompatible_schema_is_preserved …` | **11 passed**（含前述 3 例与 `::test_open_reports_missing_database_or_default_workspace` 3 例） | 配置回退/缺失/无效保现场、缺库、旧结构保字节（SC-L1-04/13/20） |
| `uv run pytest -q tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace` | **3 passed** | 缺库、缺库+缺设置、缺默认工作区三变体（SC-L1-20、SC-L1-15 的 `step=="preparing_database"`） |
| `uv run pytest -q tests/backend/test_storage_init.py::test_bootstrap_lock_timeout_and_restart_reuse_identity tests/backend/test_storage_lifecycle_recovery.py::test_initial_creation_preserves_orphan_sqlite_files ::test_initial_creation_preserves_unowned_empty_database ::test_restore_before_first_open_does_not_claim_empty_root` | **7 passed** | 首建中断复用身份、三类孤儿 sidecar、空库两变体、首开不接管（SC-L1-11） |
| `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` | **9 passed** | 并发复用、关闭等待与通知拒绝、不可写自动重试、恢复重试阶段（SC-L1-05/16/17/18） |
| `uv run pytest -q tests/integration/test_status_api.py` | **3 passed** | 加载期不建根、开库到 ready、路由冲突保现场（SC-L1-01/14/15） |
| `uv run pytest -q tests/backend/test_storage.py::test_incompatible_schema_is_preserved` | **1 passed** | 旧结构库 `DEV_SCHEMA_RESET_REQUIRED` + 字节不变（SC-L1-13） |
| `uv run pytest -q tests/backend/test_storage_init.py -k "init_confirms or init_preserves or cannot_recreate or defers_repair or concurrent_init or reentry_preserves or init_uses_effective or init_does_not_replace or init_rechecks"` | **13 passed, 61 deselected** | 布局复核只补安全缺项、缺证据拒绝、租约 `STORAGE_BUSY`、并发收敛（SC-L1-12） |
| `uv run pytest -q tests/integration/test_storage_api.py` | **64 passed** | `init` 先校验后写、`/storage/lifecycle` 浅查询（SC-L1-12/15） |
| `uv run python -c "…check_data_root(含 databases/workspace/cache 的临时根)…"` | 输出 `code= TARGET_NOT_EMPTY entries= ['cache','databases','workspace']` | 未知顶层内容拒绝（SC-L1-08/09） |
| `uv run pytest -q tests/packaging/test_document_navigation.py` | **4 passed** | 新建活动日志链接可解析、归档日志六章节齐全 |
| 自检脚本（`python` 遍历 20 份日志） | 32–41 行、六章节齐全、0 个 Markdown 链接 | 粒度与门禁自查 |
| `grep -rn "INSUFFICIENT_DISK_SPACE" tests/`（21 处）、`grep -rn "disappeared after concurrent creation" tests/`（0 处）、`grep -rn "astrophoto-control" astrophoto/ tests/ extension/ mcp/src`（0 处）、`grep -rn "resetting" tests/` | 见各日志 | 证明 SC-L1-06/07/10/19 无用例（判定 active 的依据） |

未运行：真实宿主 8188 验收、Siril、MCP 客户端、`pnpm` 与前端测试、跨卷用例、`ruff`。原因：本 lane 只做文档建档与只读核对，派发说明禁止启动宿主与前端构建；与本区间场景无直接关系。

## 5. 未覆盖与风险

1. **completed 的口径**：12 条 completed 均以「本轮当前版本用例实跑通过 + 后端可观察面」为验收，日志逐条写明命令与断言。**没有任何一条**获得真实宿主界面或用户预览确认（界面部分在 SC-L1-24/34，不在本区间）。若主 Agent 采用「R3/R5 式界面预览才算验收」的更严口径，本区间 SC-L1-14/15/16/17/18 等仍需按同一规则复核，但它们本身是后端契约，无界面需求。
2. **附件行数与粒度**：任务要求 30–45 行，Wave 2 说明要求「搬入的附件逐个列出」。17 个附件的 SC-L1-01 若一文件一行会超出上限，故按来源目录（`evidence/` 根、`host/o/`、`host/d/`、`RUN-003/`）分四行并在行内逐一点名文件；全部文件名可在日志中查到，未省略。
3. **共享证据的引用质量**：`host-acceptance.py` 放在 SC-L1-01 的 `evidence/`，SC-L1-03/04/05 只能以「共享证据」行说明其位置，未复制副本。若后续删除 SC-L1-01 目录，这几条会失去唯一的 ACL 取证代码。
4. **旧归档的引用已悬空**：搬迁后 `archive/2026-11-22-01-mcp-storage-init/06_TEST_REPORT.md` 与 `07_CLOSE.md` 里的附件对应表指向已移走路径；`assets/test-runs/RUN-001/` 与 `RUN-003/` 目录仍在但已空。主 Agent 删除旧目录时需一并处理这些指向，本 lane 按约束未改旧文件。
5. **`degraded` 口径偏差（新发现）**：SC-L1-15 的「两接口 `status` 同值」只在 9 个生命周期状态上成立——`GET /storage` 走运行时快照，健康度为 `degraded` 时返回 `degraded`（`astrophoto/storage/runtime.py:323`、`astrophoto/storage/schemas.py:79` 的 `StoragePhase | Literal["degraded"]`），而 `/storage/lifecycle` 只返回 9 状态之一。已在 SC-L1-15 日志记为已知偏差，`docs/domains/storage.md:21-33` 的 9 状态表未提该值，是否补文档由主 Agent 决定。
6. **`STORAGE_PATH_UNWRITABLE` 的 HTTP 分类**：该码在 `error_catalog.py:47-52` 的 `UNAVAILABLE` 集合内（503），与「路径不可写」的直觉不同；本轮未在日志中声称具体 HTTP 码，只写状态机行为，避免引入未经运行的断言。
7. **SC-L1-09 无决定**：旧布局升级处置仍是 `active-待决定候选`，日志明确写「需用户选择迁移/一次性提示/仅报错」，未发明预期；若用户在本轮收口时给出决定，需要更新该 Feature 与 SC-L1-08 的状态表。
8. **探针不是用例**：SC-L1-08/09 的唯一实测是单函数探针（`check_data_root`），不是从 `DataRoots.open` 入口的整链断言；日志已按「探针」而非「通过」记录。
