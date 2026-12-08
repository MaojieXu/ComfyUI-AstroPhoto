# 目录补齐并发创建后目标消失的诊断

## 当前状态
- 状态：归档 / 已完成（2026-12-07 归档为 `.agents/features/archive/completed/bugfix/`）。
- 目标：补齐目录时预检判缺失、`mkdir` 时却撞到 `FileExistsError`、且该路径随后又不是目录（并发创建后又被删除/替换）时，给出可定位的 `STORAGE_INITIALIZATION_FAILED` 诊断；本阶段目录准备结束时再复查必需目录，失败后由现有生命周期自动重试。
- 进度：R1–R3 的受控注入用例（第一轮，[report-01.md](report-01.md)）与 R4 的末轮复查、自动重试用例（第二轮，[report-02.md](report-02.md)）均已实跑通过。
- 剩余工作：无必需项；真实多进程并发与真实宿主开库仍未验证。
- 待决定：无。

## 当前需求
- R1：并发创建后目标消失报 `STORAGE_INITIALIZATION_FAILED`，`details.path` 指向该目标（已确认，历史 PRD FR-04「失败不静默」）。
- R2：保留原始 `FileExistsError` 作为异常链，便于定位竞态而非误报为权限或磁盘问题（已确认，历史 TECH 的失败与重试段）。
- R3：同次补齐的其余缺项不被创建，失败后现场可重试（已确认，历史 TECH 同段「保留本次已创建的目录」）。
- R4：目录准备完成后再检查本阶段必需目录；若已检查的必需目录随后消失，停止本次操作，报告具体路径并保留现场，通过现有生命周期自动重试（2026-12-07 用户确认）。本来允许缺失的目录不得被误判或重新创建。

## 方案与决策
- 历史实现位于 `initializer.py`；当前 `ensure_top_level_directories` 转交 `astrophoto/storage/layout.py` 的 `DataRootLayout.prepare`，创建时捕获 `FileExistsError` 并复查目标。目标消失时报告 `STORAGE_INITIALIZATION_FAILED`；普通文件占位由目录类型检查处理。
- 历史记录要求最后统一复查全部路径；现行实现已按用户确认恢复为：`DataRootLayout.prepare` 在创建缺项后、返回前按声明顺序复查本阶段必需目录（排除 `preserve_missing`），缺失时报 `STORAGE_INITIALIZATION_FAILED` 并附 `path`，由 `StorageLifecycle` 的 `waiting_retry` 自动重试；`_create_directory` 末尾重复且报 `INVALID_STORAGE_PATH` 的单项检查已删除。实现与差异曲线见 [report-01.md](report-01.md) 第 4 节与 [report-02.md](report-02.md) 第 1 节。
- 以上为历史决定；历史调试用的 `mkdir` 注入探针（一次性的 LOG-003）未留存，不可重放。本轮改用可重复的注入方式写入测试，并在报告第 4 节留存一次性探针内容。

## 验收场景
### S1：并发创建后目标消失的诊断（关联 R1–R3）
- 前置条件：某缺项目录在预检时不存在；另一进程在 `mkdir` 前创建同名目录又删除，使 `mkdir` 抛 `FileExistsError` 且路径已消失。
- 操作与输入：开库触发 `ensure_top_level_directories`（或 `POST /storage/init` 的安全补建）。
- 预期结果：抛 `STORAGE_INITIALIZATION_FAILED`；`details.path` 为该路径；`__cause__` 是原始 `FileExistsError`；同批其余缺项未创建。
- 当前验证：通过（自动化、受控注入，2026-12-07）。`tests/backend/test_data_root_layout.py::test_prepare_reports_a_directory_that_disappears_after_concurrent_creation` 用 `Path.mkdir` 注入“创建后随即删除再报 `FileExistsError`”，断言 `STORAGE_INITIALIZATION_FAILED`、「Storage directory disappeared after concurrent creation」、精确 `details.path`、`__cause__` 为 `FileExistsError`、`config` 保留而后续缺项未创建，并在解除注入后重试补齐（`storage` 按 `preserve_missing` 保持缺失）；`test_prepare_accepts_a_directory_that_another_process_already_created` 覆盖另一进程抢先正常创建时不报错。实跑 `uv run pytest tests/backend/test_data_root_layout.py -q` 20 passed，`tests/backend/test_storage_init.py` 78 passed，`tests/integration/test_storage_init.py` 23 passed。
- 未覆盖项：真实多进程并发与真实宿主开库未执行；`FileExistsError` 后目标变为普通文件、`mkdir()` 成功后目录立即消失两个分支未单独建例（理由见 [report-01.md](report-01.md) 第 2、4 节）；`storage-recovery` 与 `component_enable` 阶段的同类竞态未验证。
- 2026-12-07 用户确认补充竞争场景测试；已创建的目录保留，错误发生后尚未处理的目录不应继续创建。现行代码与上述断言一致，报告与差异证据见 [report-01.md](report-01.md)。

### S2：最终复查发现必需目录消失（关联 R4）
- 前置条件：本阶段先前已检查或创建的必需目录，在其他目录准备期间消失。
- 操作与输入：完成其余目录准备后执行最终复查，经正常开库入口观察错误及自动重试。
- 预期结果：本次操作不成功；错误为 `STORAGE_INITIALIZATION_FAILED` 且包含消失路径，保留已创建内容，不误创建允许缺失的目录；原因消除后现有自动重试可就绪。
- 当前验证：通过（自动化、受控注入，2026-12-07）。`tests/backend/test_data_root_layout.py::test_prepare_rejects_a_required_directory_that_disappears_during_preparation` 参数化覆盖“阶段开始时已存在”的 `database` 与“本次调用创建”的 `config` 在最后一个声明目录创建时消失，断言错误码/消息/精确 `details.path`/`__cause__ is None`、其余目录保留、解除注入后重试补齐且 `storage` 仍缺失；`test_storage_recovery_phase_requires_only_its_own_directory` 覆盖 `storage_recovery` 阶段不牵连开库阶段目录。生命周期侧 `tests/integration/test_storage_init.py::test_required_directory_missing_after_preparation_retries_and_recovers_without_another_open` 在隔离 HOME/数据根下先正常开库，再注入删除 `runtime/locks`，断言首次开库为 `waiting_retry` + `STORAGE_INITIALIZATION_FAILED` + `details.path`、`storage_instance_id` 为空且 `runtime.storage is None`，不再次 POST 而在下个重试周期内恢复 `ready`、实例 ID 不变、锁目录重建、现场保留。实跑：`test_data_root_layout.py` 23 passed，`test_storage_init.py`（backend）+ 上述文件 81 passed，`tests/integration/test_storage_init.py` 24 passed，生命周期恢复/异步 41 passed，`test_storage_reset.py` 20 passed/1 skipped，Ruff 与文档导航检查通过。
- 未覆盖项：真实多进程并发与真实宿主开库未执行；末轮复查不能保证其后外部进程不再改动目录；`component_enable` 阶段由缓存所有者自行登记，未单独建例。
- 验证期间 `astrophoto/storage/data_root.py` 曾被另一会话改写到中间状态（`_verify_link` 只调用未定义），导致相关套件一度整体失败；该文件恢复后全部重跑通过，详见 [report-02.md](report-02.md) 第 4 节。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/log.md｜单一场景记录。
- 2026-12-07｜修改｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/log.md｜记录用户补测决定及现行路径。
- 2026-12-07｜新增｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/guide_prompt.md｜记录 Pi 的验证与交付要求。
- 2026-12-07｜修改｜tests/backend/test_data_root_layout.py｜新增并发补齐的消失分支与并发正常创建两个受控注入用例。
- 2026-12-07｜新增｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/report-01.md｜按指南交付调用链核查、测试结果、历史差异证据与待决定项。
- 2026-12-07｜修改｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/log.md｜记录补测结果、差异核查与报告入口。
- 2026-12-07｜修改｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/log.md｜记录最终复查与自动重试决定及待验收场景。
- 2026-12-07｜修改｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/guide_prompt.md｜追加第二轮交接，保留第一轮。
- 2026-12-07｜修改｜astrophoto/storage/layout.py｜`prepare` 增加阶段末轮必需目录复查（`STORAGE_INITIALIZATION_FAILED` + `path`，排除 `preserve_missing`），删除 `_create_directory` 中重复且报 `INVALID_STORAGE_PATH` 的单项检查。
- 2026-12-07｜修改｜tests/backend/test_data_root_layout.py｜新增末轮复查的参数化消失用例与 `storage_recovery` 阶段用例。
- 2026-12-07｜修改｜tests/integration/test_storage_init.py｜新增生命周期级自动重试与现场保留用例。
- 2026-12-07｜修改｜docs/modules/storage.md｜声明式目录段补充末轮复查、`path` 与自动重试，以及允许缺失目录不参与复查。
- 2026-12-07｜新增｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/report-02.md｜第二轮交付报告：实现、测试结果、中断恢复与未覆盖项。
- 2026-12-07｜修改｜.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/log.md｜记录 R4 实施与验证结果、归档结论。
- 说明：以上条目中的 `.agents/features/2026-11-22_目录补齐并发创建后目标消失的诊断/...` 为归档前的历史路径；本目录现位于 `.agents/features/archive/completed/bugfix/2026-11-22_目录补齐并发创建后目标消失的诊断/`，`astrophoto/`、`tests/`、`docs/` 的相对路径未变。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判定未验证：修复代码在但无当前版本用例，历史探针未留存。
- 2026-12-07：用户同意补充竞争场景测试；当前入口采用声明式布局，历史最终统一复查的描述有待重新核实。
- 2026-12-07：补充受控注入用例并实跑通过（`test_data_root_layout.py` 20 passed，`test_storage_init.py` 78 passed，`integration/test_storage_init.py` 23 passed）；核实历史描述的末轮全量复查已随声明式布局丢失：`ensure_top_level_directories` 在已创建的 `config` 于后续创建期间消失时正常返回（探针输出 `entries: ['database', 'runtime']`），与 `docs/modules/storage.md:148`「再复核实际布局」及历史 TECH 第 4 步不一致。生产代码未改，按指南交用户确认后保持活动状态。
- 2026-12-07：用户选择最后再次检查，必需目录消失时失败并自动重试；保留现场，允许缺失的目录不误判。
- 2026-12-07：在 `DataRootLayout.prepare` 实现末轮必需目录复查并删除重复的单项检查；单元与生命周期级受控注入用例、存储重置、生命周期恢复回归、Ruff 与文档导航均通过。验证期间并行会话对 `data_root.py` 的中间改写曾使相关套件整体失败，恢复后全部重跑通过。Feature 按 feature-lifespan 归档为 `archive/completed/bugfix/`。
