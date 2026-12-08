# 第七阶段 splits-b lane：12 份活动日志的场景拆分报告

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第七阶段 active-splits-B（`.artifact/splits-b.txt` 列出的 12 份活动日志） |
| 写入范围 | 清单内 12 份 `log.md`、其目录与证据、本报告 |
| 未写入 | `docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖与锁文件；未 `git add/commit/push/reset/stash/clean/checkout` |
| 仓库 HEAD | `d9807ba`；`git diff --cached --name-only` 输出 0 行（无暂存） |
| 解释器 | `.venv/Scripts/python.exe`（CPython 3.12.15、pytest 8.4.2） |
| 执行时间 | 2026-12-07 |
| 判定口径 | `phase-07-lane-brief.md`「场景粒度」与 `guide_prompt-phase-07.md` 工作二：一项可明确描述的独立验收场景对应一个 Feature；不同前置条件、操作或可观察结果分别建档；同一操作的多项断言、互补证据不拆；候选台账仅保留还不能定义可观察预期的条目 |

## 1. 范围与读取清单

必读（全文）：`phase-07-lane-brief.md`、`guide_prompt-phase-07.md`、`.agents/skills/feature-lifespan/SKILL.md`、`report-07-splits-a.md`（同类 lane 的格式与判定先例）、`report-07-docs-ui.md`（判定口径先例）。

`.artifact/splits-b.txt`（CRLF，按 12 行读取）内 12 份日志逐份全文阅读，开工分母 **12 份日志 / 24 个场景**（各 2 个）：

| # | 日志 | 现有场景 |
| --- | --- | --- |
| 1 | `2026-11-22_主帧与图像结果类型入库后固定` | S1 拒绝互转、S2 校准主帧受用途约束 |
| 2 | `2026-11-22_删除被引用设备前的影响确认与引用解除` | S1 影响回执后删除、S2 令牌失配/快照保留/拒绝删除口径 |
| 3 | `2026-11-22_子帧组跨盘并行直写` | S1 双盘并行、S2 单盘整组单目录 |
| 4 | `2026-11-22_无位置记录旧数据根的恢复路径` | S1 缺位置记录处置、S2 证据冲突保现场 |
| 5 | `2026-11-22_组合删除版本重放与幂等` | S1 陈旧版本重放、S2 删除成功后重放幂等 |
| 6 | `2026-11-22_设备与组合归档恢复与名称占用` | S1 归档期间同名新建被拒、S2 恢复到原 ID |
| 7 | `2026-11-22_设备五类档案新增与编辑保存` | S1 五类新增/编辑持久化、S2 中英文界面文案 |
| 8 | `2026-11-22_设备组合保存不完整配置与已配置状态` | S1 仅名称创建、S2 补齐成员后状态与顺序 |
| 9 | `2026-11-27_单选适配保留单项禁用` | S1 不可用项与缺失值、S2 异步选项触发器文字 |
| 10 | `2026-11-27_导入模式单选无现行载体` | S1 存储页现状核对、S2 若恢复后的共存约束 |
| 11 | `2026-12-05_存储生命周期单一所有者` | S1 状态单一所有者、S2 开库顺序与业务加载 |
| 12 | `2026-12-05_开库失败只通知一次` | S1 同一失败只弹一次、S2 恢复后通知结束 |

为核对日志中的路径、行号与用例名而读取的源码（只读，未修改）：`astrophoto/assets/library/service.py`、`astrophoto/assets/direct_imports/service.py`、`astrophoto/equipment/{impact.py,devices/service.py,devices/queries.py,trains/service.py,trains/queries.py,rules.py,writes.py}`、`astrophoto/storage/{locations.py,runtime.py}`、`frontend/src/{shared/ComfySingleSelect.tsx,shared/SearchOptions.tsx,features/storage/StoragePage.vue,features/storage/useStorageLifecycle.ts,features/storage/StorageLifecyclePanel.vue,features/sidebar/Sidebar.tsx,features/sidebar/SettingsPage.tsx}`、`docs/modules/{assets,equipment,storage}.md`、`tests/integration/{test_photography_library.py,test_equipment_api.py,test_direct_import.py}`、`tests/backend/{test_storage_init.py,test_import_planner.py}`。

## 2. 基线与命令

工作树基线：HEAD `d9807ba`，`git status --porcelain` 616 条，全部活动 Feature 目录为未跟踪（`??`），无已暂存改动；本 lane 的 12 个目标目录均为未跟踪目录，写入属工作树操作。

| # | 命令 | 退出码 | 结果 | 用途 |
| --- | --- | --- | --- | --- |
| M1 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_photography_library.py::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles tests/integration/test_photography_library.py::test_copied_image_result_categories_are_separate tests/integration/test_equipment_api.py::test_equipment_crud_without_credentials_or_delete_approval tests/integration/test_equipment_api.py::test_equipment_mcp_crud_and_chat_deletion_against_public_http tests/integration/test_equipment_api.py::test_equipment_catalog_create_and_combination` | 0 | **5 passed** | 校准主帧角色、互转现状、设备删除影响、五类设备与组合回读 |
| M2 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_storage_init.py::test_reentry_preserves_conflicting_evidence_and_accepts_absent_record` | 0 | **1 passed** | 证据冲突保现场与「无位置记录被接受」 |
| M3 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_direct_import.py::test_subframe_direct_import_uses_one_folder` | 0 | **1 passed** | 子帧组整组单目录 |
| M4 | `.venv/Scripts/python.exe .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-inventory.py` | 0 | 开工：活动 296 / 归档 154、缺章节 0、零场景 0、多场景 141、失效本地链接 0、证据 130；收工：活动 **307** / 归档 154、缺章节 **0**、零场景 **0**、多场景 **130**、失效本地链接 **0**、证据 130 | 六章节、零场景、多场景与本地链接复核 |
| M5 | `.venv/Scripts/python.exe .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py` | 0 | 相对链接 1456、失效 0、无效锚点 0、plain legacy（marked）793 /（review）900 | 改写后引用复核 |

M1–M3 中 0 failed、0 skipped。M1–M3 只证明被点名的用例通过；未执行的真实宿主、前端组件用例与界面验收不因此视为通过。

## 3. 逐日志判定

### 3.1 判定表

| # | 日志 | 场景数 | 判定 | 理由 |
| --- | --- | ---: | --- | --- |
| 1 | 主帧与图像结果类型入库后固定 | 2 | 拆分 2 | 互转拒绝（图像结果 ↔ 主帧，未实现、与已确认决定相反）与校准主帧角色约束（已实现、用例 passed）前置对象、操作结果和验证状态都不同 |
| 2 | 删除被引用设备前的影响确认与引用解除 | 2 | 拆分 2（1 处合并） | 「拒绝删除并告知原因」与「影响确认后解除引用并删除」可观察结果相反（删除失败 vs 设备消失）；同一次删除的令牌失配与快照保留属同一操作的异常与互补断言，并入 S1，不另建目录 |
| 3 | 子帧组跨盘并行直写 | 2 | 拆分 2 | 开启并行被拒（`INVALID_SOURCES`）与不加并行的正常导入（整组一个目录）操作与结果相反，且后者有用例证据、前者没有 |
| 4 | 无位置记录旧数据根的恢复路径 | 2 | 拆分 2 | 缺位置记录的处置方向仍待决定，证据冲突保现场是已确认且有用例的独立分支（`WORKSPACE_IDENTITY_MISMATCH`/`RECOVERY_REQUIRED`） |
| 5 | 组合删除版本重放与幂等 | 2 | 拆分 2 | 记录仍存时的陈旧版本重放与已删除记录的重放幂等是不同操作，可观察结果（冲突且不变 vs `TRAIN_NOT_FOUND`/幂等成功）不同，可分别决定 |
| 6 | 设备与组合归档恢复与名称占用 | 2 | 拆分 2 | 归档期间同名新建被拒（`fields.name=duplicate`）与恢复回原 ID/已删除不可复活，前置与可观察结果不同 |
| 7 | 设备五类档案新增与编辑保存 | 2 | 拆分 2 | 新增/编辑后回读持久化数据与界面中英文文案属不同操作与不同可观察结果（界面文本 vs 接口数据） |
| 8 | 设备组合保存不完整配置与已配置状态 | 2 | 拆分 2 | 仅名称创建（成功、成员为空、`draft`）与多次更新补齐/移除成员后的状态转换与顺序保持是不同操作 |
| 9 | 单选适配保留单项禁用 | 2 | 拆分 2 | 打开下拉查看不可用项与清空后空态，对比异步注入选项后触发器文字与值保留，前置与可观察结果不同 |
| 10 | 导入模式单选无现行载体 | 2 | **不拆，保留候选台账** | 见 §6.1 |
| 11 | 存储生命周期单一所有者 | 2 | 拆分 2 | 两处同时挂载时不出现两套状态/重复轮询，与打开侧栏的请求顺序与业务加载时机，操作与可观察结果不同 |
| 12 | 开库失败只通知一次 | 2 | 拆分 2 | 重试继续失败不重复弹窗与恢复 `ready` 后通知结束、可再次通知，操作与可观察结果不同 |

收工分母：**24 个场景 / 23 个目录** = 11 个原目录各 1 场景 + 1 个候选台账 2 场景 + 11 个新目录各 1 场景。场景数不变（无删除内容），目录数 +11；`check-06-inventory.py` 的活动日志数 296 → 307、多场景日志 141 → 130，与本 lane 的 11 次拆分一致。没有目录被删除，也没有场景因拆分被丢弃。

### 3.2 新旧路径映射

| 原日志 | 原场景 | 新路径 | 状态（不变） |
| --- | --- | --- | --- |
| 主帧与图像结果类型入库后固定 | S1 拒绝互转 | 原路径保留 | 活动、未实现（用例断言仍与决定相反） |
| 同上 | S2 校准主帧受用途约束 | `2026-11-22_校准主帧仍受用途约束/log.md` 新增 | 活动、已实现并通过 |
| 删除被引用设备前的影响确认与引用解除 | S1 影响回执后删除 + S2 的令牌失配/快照保留 | 原路径保留（合并为 1 场景） | 活动、待决定候选 |
| 同上 | S2 的「拒绝删除并告知原因」 | `2026-11-22_被引用设备拒绝删除并告知引用原因/log.md` 新增 | 活动、待决定候选、未实现 |
| 子帧组跨盘并行直写 | S1 双盘并行 | 原路径保留 | 活动、待决定候选、未执行 |
| 同上 | S2 单盘整组单目录 | `2026-11-22_子帧组整组写入同一目录/log.md` 新增 | 活动、部分验证（单目录落位 passed） |
| 无位置记录旧数据根的恢复路径 | S1 缺位置记录处置 | 原路径保留 | 活动、待决定候选、部分通过 |
| 同上 | S2 证据冲突保现场 | `2026-11-22_证据冲突时保留现场并报错/log.md` 新增 | 活动、后端证据通过 |
| 组合删除版本重放与幂等 | S1 陈旧版本重放 | 原路径保留 | 活动、待决定候选、未运行 |
| 同上 | S2 删除成功后重放幂等 | `2026-11-22_删除成功后的重放幂等/log.md` 新增 | 活动、待决定候选、未运行 |
| 设备与组合归档恢复与名称占用 | S1 归档期间同名新建被拒 | `2026-11-22_归档记录继续占用名称/log.md` 新增 | 活动、未验证 |
| 同上 | S2 恢复到原 ID | 原路径保留 | 活动、未验证 |
| 设备五类档案新增与编辑保存 | S1 五类新增/编辑持久化 | 原路径保留 | 活动、待真实宿主界面验收 |
| 同上 | S2 中英文界面文案 | `2026-11-22_设备界面中英文文案/log.md` 新增 | 活动、未执行 |
| 设备组合保存不完整配置与已配置状态 | S1 仅名称创建 | `2026-11-22_仅名称创建组合保存为草稿/log.md` 新增 | 活动、未验证 |
| 同上 | S2 状态转换与顺序 | 原路径保留 | 活动、部分覆盖 |
| 单选适配保留单项禁用 | S1 不可用项与缺失值 | 原路径保留 | 活动、未验证 |
| 同上 | S2 异步选项触发器文字 | `2026-11-27_异步选项到达后触发器文字/log.md` 新增 | 活动、未验证 |
| 导入模式单选无现行载体 | S1、S2 | 原路径保留（未拆） | 活动、待决定候选 |
| 存储生命周期单一所有者 | S1 状态单一所有者 | 原路径保留 | 活动、未验证 |
| 同上 | S2 开库顺序与业务加载 | `2026-12-05_开库顺序与业务加载/log.md` 新增 | 活动、未验证 |
| 开库失败只通知一次 | S1 同一失败只弹一次 | 原路径保留 | 活动、未验证 |
| 同上 | S2 恢复后通知结束 | `2026-12-05_恢复后失败通知撤销/log.md` 新增 | 活动、未验证 |

目录名与实际场景不再逐一对应的保留目录共 5 处，均只存 1 个场景、不构成混合日志；改名会牵动历史报告与他属日志的纯文本引用，本 lane 选择保留目录名并写明迁出范围：`2026-11-22_主帧与图像结果类型入库后固定`（现只持互转拒绝）、`2026-11-22_子帧组跨盘并行直写`（现只持并行被拒）、`2026-11-22_组合删除版本重放与幂等`（现只持陈旧版本重放）、`2026-11-22_设备与组合归档恢复与名称占用`（现只持恢复原 ID）、`2026-11-22_设备组合保存不完整配置与已配置状态`（现只持状态转换与顺序）。另 `2026-11-22_删除被引用设备前的影响确认与引用解除`、`2026-11-22_设备五类档案新增与编辑保存`、`2026-11-27_单选适配保留单项禁用` 的目录名仍覆盖所留场景。

### 3.3 证据归属

| 证据 | 所有者 | 其他日志的引用方式 |
| --- | --- | --- |
| `tests/backend/test_storage_init.py::test_reentry_preserves_conflicting_evidence_and_accepts_absent_record`（1 passed，2026-12-07 复跑） | `2026-11-22_无位置记录旧数据根的恢复路径`（原日志） | `2026-11-22_证据冲突时保留现场并报错` 只按文字指向该命令，不重复记录 |
| `tests/integration/test_direct_import.py::test_subframe_direct_import_uses_one_folder`（1 passed） | `2026-11-22_子帧组整组写入同一目录`（迁出场景） | 原日志 S1 未引该用例，无重复 |
| `tests/integration/test_equipment_api.py::test_equipment_catalog_create_and_combination`（1 passed） | 两处各持本场景断言：五类设备持久化（`2026-11-22_设备五类档案新增与编辑保存`）与组合状态/回读（`2026-11-22_设备组合保存不完整配置与已配置状态`）；仅名称创建分支按文字说明「无用例覆盖」 | 互不引用对方断言 |
| `tests/integration/test_equipment_api.py` 两条删除影响用例（各 passed） | `2026-11-22_删除被引用设备前的影响确认与引用解除` | `2026-11-22_被引用设备拒绝删除并告知引用原因` 说明该口径未实现、无断言 |
| `tests/integration/test_photography_library.py::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles`（1 passed） | `2026-11-22_校准主帧仍受用途约束`（迁出场景） | 原日志只保留互转用例的对比说明 |
| `tests/integration/test_photography_library.py::test_copied_image_result_categories_are_separate`（1 passed，断言互转成功） | `2026-11-22_主帧与图像结果类型入库后固定` | 迁出日志说明互转拒绝「见原日志」，不重复 |
| `2026-11-22_设备五类档案新增与编辑保存/evidence/{environment.md,host-pytest.xml}` | 原目录（附件随主场景保留） | `2026-11-22_设备界面中英文文案` 只作文字说明，不复制、也不当作断言文案的证据 |

未移动任何附件文件；本 lane 的 11 个新目录均无证据文件。

## 4. 实际修改（路径级）

新增 11 个活动目录（各 1 个 `log.md`，六章节齐备、各 1 个场景）：

1. `.agents/features/archive/paused/feature/2026-11-22_校准主帧仍受用途约束/log.md`
2. `.agents/features/archive/paused/feature/2026-11-22_被引用设备拒绝删除并告知引用原因/log.md`
3. `.agents/features/archive/paused/feature/2026-11-22_子帧组整组写入同一目录/log.md`
4. `.agents/features/2026-11-22_证据冲突时保留现场并报错/log.md`
5. `.agents/features/archive/paused/bugfix/2026-11-22_删除成功后的重放幂等/log.md`
6. `.agents/features/archive/paused/feature/2026-11-22_归档记录继续占用名称/log.md`
7. `.agents/features/archive/paused/feature/2026-11-22_设备界面中英文文案/log.md`
8. `.agents/features/archive/paused/feature/2026-11-22_仅名称创建组合保存为草稿/log.md`
9. `.agents/features/archive/paused/bugfix/2026-11-27_异步选项到达后触发器文字/log.md`
10. `.agents/features/2026-12-05_开库顺序与业务加载/log.md`
11. `.agents/features/archive/paused/bugfix/2026-12-05_恢复后失败通知撤销/log.md`

修改 12 个（原路径保留，删去已迁出场景，需求按保留场景重排，追加 2026-12-07 的影响文件与关键变化行）：

12. `.agents/features/archive/paused/feature/2026-11-22_主帧与图像结果类型入库后固定/log.md`
13. `.agents/features/archive/paused/feature/2026-11-22_删除被引用设备前的影响确认与引用解除/log.md`
14. `.agents/features/archive/paused/feature/2026-11-22_子帧组跨盘并行直写/log.md`
15. `.agents/features/2026-11-22_无位置记录旧数据根的恢复路径/log.md`
16. `.agents/features/archive/paused/bugfix/2026-11-22_组合删除版本重放与幂等/log.md`
17. `.agents/features/archive/paused/feature/2026-11-22_设备与组合归档恢复与名称占用/log.md`
18. `.agents/features/archive/paused/feature/2026-11-22_设备五类档案新增与编辑保存/log.md`
19. `.agents/features/archive/paused/feature/2026-11-22_设备组合保存不完整配置与已配置状态/log.md`
20. `.agents/features/archive/paused/bugfix/2026-11-27_单选适配保留单项禁用/log.md`
21. `.agents/features/archive/paused/research/2026-11-27_导入模式单选无现行载体/log.md`（只追加关键变化：记录保留未拆的判定与理由）
22. `.agents/features/2026-12-05_存储生命周期单一所有者/log.md`
23. `.agents/features/2026-12-05_开库失败只通知一次/log.md`

其他：

24. 新增本报告 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-splits-b.md`。
25. 未删除任何目录、未移动或删除任何证据文件、未改动 `docs/`、`AGENTS.md`、`.agents/skills/`、代码、测试、翻译、依赖或锁文件。

## 5. 测试结果

| 场景组 | 命令 | 退出码 | 结果 | 证据类别 |
| --- | --- | --- | --- | --- |
| 校准主帧角色、互转现状、设备删除影响、五类设备与组合回读 | M1 | 0 | 5 passed | 合成集成用例（`tmp_path`，非真实宿主） |
| 证据冲突保现场与接受缺记录 | M2 | 0 | 1 passed | 后端用例（合成数据根） |
| 子帧组整组单目录 | M3 | 0 | 1 passed | 集成用例（`host` 夹具，非真实 8188 宿主） |
| 日志结构与本地链接 | M4 | 0 | 缺章节 0、零场景 0、多场景 130、失效本地链接 0 | 静态检查 |
| 全仓引用 | M5 | 0 | 相对链接 1456、失效 0、无效锚点 0 | 静态检查 |

未执行且未写成通过：`frontend/tests/components/StorageLifecycle.test.ts`、`SidebarNavigation.test.ts`、`SourceSync.test.ts`（前端组件用例）、`test_removed_optical_devices_preserve_master_history_and_compare`（快照保留）、真实 8188 宿主、真实前端界面与中英文切换、真实双物理盘。相应场景保持原验证状态。

## 6. 未处理项与阻碍

### 6.1 第 10 份「导入模式单选无现行载体」未拆

保留 S1、S2 两个场景在原目录，状态「活动 / 待决定候选」，理由：

1. S1 的「预期结果」标的是「现状核对口径」——页面没有导入模式单选——而 R1 本身就是无用户确认的历史设计系统组件表残留，因此 S1 没有已确认需求可供独立验收，只是这条待裁决记录的现状证据。
2. S2 的前置是「用户决定恢复该控件」，当前不成立、也不可实现；按 `phase-07-lane-brief.md`「不要为拆分而创建空壳场景」，单独建档会得到一个无法执行的新目录。
3. 两者共享同一个主题级待决定项（恢复该界面或确认废止），拆分会把同一决定分散到两个目录。

若主 Agent 要求严格「一场景一 Feature」，需同时决定 S2 的去向（并入方案与决策，或随决定作废），本 lane 未擅自改动其场景结构。

### 6.2 保留日志中的 `docs/domains/*` 旧路径（14 处）

`docs/domains/` 已不存在，现行文档在 `docs/modules/`。12 份原日志中共 14 处引用旧路径：

| 日志 | 处数 |
| --- | ---: |
| `2026-11-22_主帧与图像结果类型入库后固定` | 3（`assets.md:61`） |
| `2026-11-22_删除被引用设备前的影响确认与引用解除` | 2（`equipment.md:43`、`assets.md:35`） |
| `2026-11-22_子帧组跨盘并行直写` | 3（`{assets,storage}.md`、`assets.md:11`、`storage.md:39`、影响文件行） |
| `2026-11-22_组合删除版本重放与幂等` | 1（`equipment.md:43`） |
| `2026-11-22_设备五类档案新增与编辑保存` | 1（`equipment.md:43`） |
| `2026-11-22_设备组合保存不完整配置与已配置状态` | 2（R2 的 `equipment.md:12`） |

未在本 lane 改写：重组后的 `docs/modules/*.md` 行号已整体漂移（例如「归档记录继续占用名称」现位于 `equipment.md:16`、「一个组合包括最多一台相机……」现位于 `:14`，旧引用记 `:12`；`storage.md` 已不再重复「整组写入同一目录」口径，该口径现只在 `assets.md:11`），逐条改写需要按章节重新定位并核对语义，属工作五的 docs 独立复核范围。本 lane 对新增日志中自己新写的两处引用已按现行文档核对修正（`assets.md:11`；`equipment.md:14`），其余保留原样、不写成已对齐。

### 6.3 代码行号引用抽查

保留场景的代码引用按当前源码抽查，命中或仅有 1–5 行漂移，未改动这些历史数值：`assets/library/service.py:143-145`（校准主帧角色校验）✓、`equipment/devices/service.py:32-44`、`:52-60` ✓、`equipment/devices/queries.py:34-35` ✓、`equipment/trains/queries.py:21-22` ✓、`:44-53`（`status` 推导实际在 `:49-53`）、`equipment/trains/service.py:23-31`、`:49-56`、`:58-64` ✓、`equipment/impact.py:72-74`（`verify` 在 `:72-73`）、`storage/locations.py:117-124` ✓、`storage/runtime.py:199-249` ✓、`assets/direct_imports/service.py:167-168` ✓、`:172`（组标识）。未逐行复核全部历史引用。

### 6.4 其他

1. 未启动真实宿主与前端监听，未运行前端组件用例；界面类场景（文案、迁移、通知、单选触发器、生命周期顺序）全部保持「未验证/未执行」，未提升状态。
2. 未复核、未修改第六阶段列出的 `tests/packaging` 恒真断言与 `describe()` 分类键问题；不在本 lane 范围。
3. 未改动 5 处目录名（§3.2 末尾），因此他属日志与本调研历史报告对这些目录的引用仍可解析，无需改写链接。
4. 本次没有目录被整体迁出，故不存在需要更新的 Markdown 入链；`check-06-inventory.py` 的失效本地链接为 0 可作旁证。

## 7. 执行披露

- 模型与推理等级：运行环境未向本 lane 暴露可自证的模型或提供商标识，不作自证声明；如需登记，请以主 Agent 的派发记录为准。
- 并发：单条子 Agent，未再派发下级。写入前逐个确认 11 个目标目录不存在；工作树有大量其他 lane 的未提交删除与未跟踪新增，本 lane 只操作清单内路径，未发现目标被他人改写。
- 失败与重试：无 provider 失败、无 429、无测试失败、无命令非零退出（除一次 `sed` 组合命令的退出码 1 由 `git check-ignore`/`ls-files` 探测引起，不影响文件），无重试。
- 写入方式：全部为工作树文件写入（`write`/文本替换），未使用 `git add/commit/push/reset/stash/clean/checkout`；收工 `git diff --cached --name-only` 为 0 行。
- 验证边界：M1–M3 为合成用例；真实宿主、真实前端界面、真实双物理盘、真实旧数据根样本均未执行，相应场景未标通过。
