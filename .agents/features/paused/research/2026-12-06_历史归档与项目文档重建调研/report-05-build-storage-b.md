# report-05-build-storage-b

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B6（第五阶段 Wave 2：建目标 Feature、搬证据、写映射） |
| 分配区间 | `report-05-storage-init.md` 场景登记表 **后 20 条**：SC-L1-21 至 SC-L1-40 |
| 仓库 HEAD | `d9807ba`，工作树未提交；本轮未 reset/checkout/stash，未 `git add/commit`，未删除任何旧归档目录或未搬文件 |
| 执行时间 | 2026-12-06（夜） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`（无法自证模型标识，沿用配置） |
| 源证据 | `report-05-storage-init.md` §1 后 20 行、§2/§3 逐文件与逐附件处置；只读核对 `astrophoto/storage/{recovery,notices,reset,migration,data_root,lifecycle,runtime,initializer,locations}.py`、`astrophoto/database/manager.py`、`docs/domains/storage.md`、`frontend/src/features/storage/**`、`frontend/src/api/storage.ts`、`mcp/src/astrophoto_mcp/**`、`docs/api/mcp` 与旧归档 `2026-11-22-01-mcp-storage-init/07_CLOSE.md` |
| 写入范围 | 20 份 `log.md`、1 个 `evidence/` 目录（2 个附件，普通 `mv`）、本报告。未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**` |

## 1. 逐场景落地表

行数为落地后实际行数（要求 30–45）；20 份日志六章节齐全、0 个 Markdown 链接（不依赖将被删除的旧归档）。

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L1-21 | 归档 `archive/completed/feature/2026-12-05_按所选数据库恢复并保留源文件`（35 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-22 | 归档 `archive/completed/feature/2026-12-05_设置缺失时按证据补建并通知默认项`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-23 | 归档 `archive/completed/feature/2026-12-05_创建与恢复通知持久保留至确认`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-24 | 活动 `2026-12-05_存储界面状态与通知的用户预览验收`（42 行） | active-需用户界面验收 / feature | 是 | 无 | 否（见 §5-2） |
| SC-L1-25 | 归档 `archive/completed/feature/2026-12-05_数据根搬迁预检与活动任务阻断`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-26 | 归档 `archive/completed/feature/2026-12-05_数据根搬迁成功后重开目标并保留旧副本`（36 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-27 | 归档 `archive/completed/bugfix/2026-12-05_数据根搬迁失败不报告成功`（35 行） | completed / bugfix | 是 | 无 | 否 |
| SC-L1-28 | 归档 `archive/completed/feature/2026-12-05_数据根搬迁期间冻结新请求`（42 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-29 | 归档 `archive/completed/feature/2026-12-05_搬迁后重启定位新根并拒绝旧副本`（41 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-30 | 活动 `2026-12-05_跨卷数据根搬迁与跨卷备份`（41 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L1-31 | 归档 `archive/completed/feature/2026-12-05_数据重置先备份校验再重建`（42 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-32 | 归档 `archive/completed/feature/2026-12-05_重置中断后续跑与改选备份`（42 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-33 | 归档 `archive/completed/feature/2026-12-05_重置保留原素材并在无法核验时新建空目录`（42 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-34 | 活动 `2026-12-05_重置期间的界面可用性与单一重建入口`（42 行） | active-需用户界面验收 / feature | 是 | 无 | 否 |
| SC-L1-35 | 归档 `archive/completed/feature/2026-12-05_删除素材存储位置时迁移全部受管内容`（43 行） | completed / feature | 是 | 无 | 否 |
| SC-L1-36 | 活动 `2026-12-05_部分素材转移是否需要界面入口`（41 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L1-37 | 活动 `2026-12-05_离线数据根搬迁命令的去留`（41 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L1-38 | 活动 `2026-11-22_无位置记录旧数据根的恢复路径`（41 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L1-39 | 归档 `archive/abandoned/feature/2026-11-22_通过MCP初始化工具触发开库`（35 行） | abandoned / feature | 是 | 2 个（`host-init.json`、`REVIEW-001_report.txt`） | 否 |
| SC-L1-40 | 归档 `archive/abandoned/refactor/2026-11-22_本地存储文档当前契约与历史基线拆分`（33 行） | abandoned / refactor | 是 | 无 | 否 |

统计：**活动 6**（`active-需用户界面验收` 2、`active-未验证` 1、`active-待决定候选` 3）、**归档 14**（`completed/feature` 11、`completed/bugfix` 1、`abandoned/feature` 1、`abandoned/refactor` 1）、**并入已有 0**、**未落地 0**、**附件搬迁 2**。工作性质：feature 18、bugfix 1、refactor 1。

与现有 130 个活动目录逐一比对：本区间 20 个场景名与 `.agents/features/` 下现有目录无同名；最接近的三个是「数据目录搬迁前端界面」（只覆盖搬迁界面）、「数据库恢复入口位置」（入口位置取舍）、「存储生命周期单一所有者」（状态所有者），均不含本条场景（详见 §5-2）。

## 2. 附件搬迁明细

全部用普通 `mv`（同文件系统重命名）。旧目录仍存在，未删除。

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `archive/2026-11-22-01-mcp-storage-init/assets/dev/host-init.json` | `archive/abandoned/feature/2026-11-22_通过MCP初始化工具触发开库/evidence/host-init.json` | 2,297 B | SC-L1-39 |
| `archive/2026-11-22-01-mcp-storage-init/assets/reviews/REVIEW-001_report.txt` | 同上 `evidence/REVIEW-001_report.txt` | 25,766 B | SC-L1-39 |

**未搬并需主 Agent 决定**：

1. `assets/reviews/REVIEW-002_report.txt`（27,556 B）：主属 SC-L1-05/07/08/09/11/15，全部在本 lane 区间之外（lane B3 已把其主场景放入活动目录）。报告 §3 建议复制到旧格式目录 `archive/completed/refactor/2026-11-22_数据根与开库生命周期/evidence/`，该目录不属本轮分配范围，**未搬**。
2. `assets/reviews/REVIEW-001_diff.patch`（111,391 B / 2,028 行）：报告 §3 判「保留原位」，引用文件多已删除，**未搬**。
3. `assets/reviews/REVIEW-001_code_state.md`、`REVIEW-001_postfix_code_state.md`：属 md 台账（报告 §2 归类为源 md 而非附件，§3 小计明确「计入 §2」），**未搬**，随旧目录由主 Agent 处置。
4. `assets/test-runs/RUN-001/candidate-python.json`、`source-status.txt`：构件指纹与基线 `git status`，无单场景语义，**未搬**（lane B3 同判）。
5. 本区间源目录无 PNG 或截图，不存在「历史截图已丢失」需要记录的项。
6. `2026-12-05-01-data-directory-optimization/` 无 `assets/`，SC-L1-21…35 的证据只有源码位置与用例名，日志未声称迁移任何附件。

## 3. 未能落地的场景（原因）

20 条全部落地，无未落地场景。以下为落地时发现的**证据偏差与缺口**，需主 Agent 收口：

1. SC-L1-38 的登记表证据写 `astrophoto/storage/locations.py`（`missing_layout_evidence`），该符号在当前源码**不存在**（全仓 `grep missing_layout` 零命中）。日志按实际函数改写为 `locations.py:62-80`（`_evidence_path`/`_evidence`：文件缺失返回空证据）、`117-124`（`verify_location` 冲突判定）与 `runtime.py:199-249`（布局核对）。属登记表笔误，不是代码缺陷。
2. SC-L1-30 的三条跨卷用例本轮全部 `skipped`（需 `ASTROPHOTO_TEST_SECOND_VOLUME` / `ASTROPHOTO_TEST_BACKUP_VOLUME`），日志已按「未执行」记录，未写 completed。
3. SC-L1-24/34 的界面部分只有静态代码位置，没有任何本轮运行证据；两份日志的「当前验证」都写明未执行与原因。
4. SC-L1-39/40 的放弃依据是用户决定而非测试：39 是 D-08 与 2026-12-05 开库入口两次取代，40 是 K-001「不合并」决定（原文在旧 `07_CLOSE.md` 的长期文档候选段，本轮已核）。

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖 |
| --- | --- | --- |
| `uv run pytest -q tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py` | **55 passed** | 恢复链（来源保留、不覆盖、WAL、sidecar 竞争、外来库拒绝、锁定源重试）、通知持久与确认范围、设置补建与冲突拒绝、搬迁后在新根确认（SC-L1-21/22/23/29） |
| `uv run pytest -q tests/integration/test_storage_data_root_relocation.py tests/backend/test_storage_lifecycle_async.py` | **12 passed** | 搬迁预检阻断、成功重开目标、失败不报成功、排空在途请求与回调发布（SC-L1-25/26/27/28） |
| `uv run pytest -q tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py` | **24 passed / 1 skipped** | 备份优先与失败停止、续跑与改选、素材目录复用/新建、拒绝活动任务、HTTP 脱敏；跳过项为跨卷备份（SC-L1-31/32/33/34、SC-L1-30） |
| `uv run pytest -q tests/backend/test_storage.py -k "migration or volume or relocation"` | **12 passed / 2 skipped** | 迁移跨库切换恢复、校验失败保源、部分迁移回滚、容量拒绝、集合文件保留；跳过 2 项为跨卷（SC-L1-35、SC-L1-30） |
| `uv run pytest -q tests/backend/test_storage.py::test_offline_root_move_restarts_from_new_root_and_protects_old_snapshot ::test_offline_root_move_can_roll_back_before_new_root_opens` | **2 passed** | 搬迁后重定位新根、旧副本拒绝、回滚窗口（SC-L1-29） |
| `uv run pytest -q tests/integration/test_storage_init.py::test_missing_settings_are_rebuilt_with_persistent_notice` | **1 passed** | 设置缺失补建与持久通知（SC-L1-22） |
| `uv run pytest -q tests/backend/test_storage_init.py::test_reentry_preserves_conflicting_evidence_and_accepts_absent_record` | **1 passed** | 冲突证据保现场、缺位置记录被接受（SC-L1-38 的 S2） |
| `uv run pytest -q tests/packaging/test_document_navigation.py` | **4 passed** | 归档日志六章节齐全、活动文档链接可解析（本 lane 20 份新日志无链接，不引入悬空） |
| `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-05-references.py` | `archived logs` completed 53 / abandoned 18；`archive logs w/o sections: 0`；`gate links into legacy: 0` | 自检六章节与旧目录引用（2 条 dead link 在 `docs/product/**`，非本 lane 产物） |
| `wc -l` + 自检脚本遍历 20 份日志 | 33–43 行、六章节均齐全、`](` 计数 0 | 粒度与「无 Markdown 链接」要求 |
| 只读核对：`grep -rn "storage/open\|storage/init" mcp/src`（0）、`ls mcp/src/astrophoto_mcp/tools/`（无 `init.py`）、`ls docs/local-storage.md`（不存在）、`grep -rn "migrations/preflight" frontend/src`（0） | 见各日志 | SC-L1-36/39/40 的放弃与待决定依据 |

未运行：真实宿主 8188 界面预览、MCP 客户端、`pnpm` 与前端组件测试、跨卷用例、`ruff`。原因：本 lane 只做建档与只读核对，派发说明禁止启动宿主与前端构建；跨卷缺第二个本地卷。

## 5. 未覆盖与风险

1. **界面类场景只有静态证据**：SC-L1-24/34 判 `active-需用户界面验收`，日志写清「未执行」与原因；不得据此认为界面已达标。若主 Agent 采用「后端用例通过即 completed」的口径，这两条仍需保留界面部分，因为需求本身以用户预览为验收。
2. **SC-L1-24 与既有活动 Feature 的边界**：本条是「开库状态 + 通知 + 恢复入口」的整体预览门禁，与既有「数据目录搬迁前端界面」（搬迁流程）、「数据库恢复入口位置」（入口位置取舍）、「存储生命周期单一所有者」（状态所有者）按功能切分，未合并。若主 Agent 认为整体预览应由现有三个 Feature 分摊，可把本条降为索引记录并删除目录，其日志已写明子项归属，删除不会丢信息。
3. **附件搬迁只做了 SC-L1-39**：`host-init.json` 与 `REVIEW-001_report.txt` 移走后，旧目录 `06_TEST_REPORT.md`、`07_CLOSE.md` 的附件对应表指向已空路径；`assets/dev/` 现为空目录。按约束未改旧文件，需主 Agent 在删除旧目录时一并处理。
4. **`REVIEW-002_report.txt` 无主**：其 R-03/R-06 结论仍是 SC-L1-07/09 的有效边界证据，但主场景在 lane B3 区间，本轮未搬。建议主 Agent 指定一次搬运（旧格式目录 `2026-11-22_数据根与开库生命周期` 或对应活动目录），避免随旧目录一起消失。
5. **SC-L1-38 的登记表符号错误已修正**：该条依赖的历史审查记录（LOG-001 F-02）本身没有可用代码锚点，日志改用现行函数定位。若主 Agent 需要保留原符号以便追溯，应在报告 §5 说明，而不是恢复错误指针。
6. **completed 的口径**：12 条 completed 全部以「本轮当前版本用例实跑通过 + 后端可观察面」为验收，日志逐条写明命令与断言，未把界面或真实宿主写进通过项。跨卷分支属 SC-L1-30，单独为活动。
7. **`degraded` 与 HTTP 分类不在本区间**：健康度 `degraded` 的接口差异与 `STORAGE_PATH_UNWRITABLE` 的 HTTP 分类由 lane B3 记录，本区间日志未重复断言。
8. **未复核项**：`REVIEW-001_diff.patch`（未搬）内容与 111 KB patch 的逐段核对、真实 MCP 客户端工具清单快照、`host-acceptance.py` 全用例（已随 lane B3 迁移）均未在本 lane 复核。
