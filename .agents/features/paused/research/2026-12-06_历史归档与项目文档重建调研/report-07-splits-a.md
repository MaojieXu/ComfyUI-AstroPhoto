# 第七阶段 splits-a lane：14 份活动日志的场景拆分报告

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第七阶段 active-splits-A（`.artifact/splits-a.txt` 列出的 14 份活动日志） |
| 写入范围 | 清单内 14 份 `log.md`、其目录与证据、本报告 |
| 未写入 | `docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖与锁文件；未 `git add/commit/push/reset/stash/clean/checkout` |
| 仓库 HEAD | `d9807ba`；`git diff --cached --name-only` = 0（无暂存） |
| 解释器 | `.venv/Scripts/python.exe`（CPython 3.12.15） |
| 执行时间 | 2026-12-07 |
| 判定口径 | `phase-07-lane-brief.md`「场景粒度」与 `guide_prompt-phase-07.md` 工作二：一项可明确描述的独立验收场景对应一个 Feature；不同前置条件、操作或可观察结果分别建档；同一操作的多项断言、同一需求的互补证据不拆 |

## 1. 范围与读取清单

必读（全文）：`phase-07-lane-brief.md`、`guide_prompt-phase-07.md`、`.agents/skills/feature-lifespan/SKILL.md`、`report-07.md`、`report-07-nodes.md`（格式与判定口径参照）。

清单内 14 份日志（逐份全文阅读）：

| # | 日志 | 现有场景 |
| --- | --- | --- |
| 1 | `2026-11-22_删除存储位置时迁移受管文件` | S1、S2、S3 |
| 2 | `2026-11-22_同类型校准新绑定替换旧绑定` | S1、S2、S3（S3 自述与 S1/S2 同场景） |
| 3 | `2026-11-22_新增存储位置拒绝卷根与重叠路径` | S1、S2、S3 |
| 4 | `2026-11-22_重复导入同一来源以冲突拒绝` | S1、S2、S3（S3 为 S2 的运行证据） |
| 5 | `2026-11-28_业务节点显式注册与离线翻译` | S1、S2、S3 |
| 6 | `2026-11-28_坏像素修复单节点` | S1、S2、S3 |
| 7 | `2026-11-28_导入文件夹显示成员列表` | S1、S2、S3 |
| 8 | `2026-11-28_校准图像单张与批量合并节点` | S1、S2、S3 |
| 9 | `2026-11-28_节点结果作用域与删除撤销` | S1、S2、S3 |
| 10 | `2026-11-28_配准参考帧三策略` | S1、S2、S3 |
| 11 | `2026-11-28_阴影裁剪参数无业务上下限` | S1、S2、S3 |
| 12 | `2026-12-05_数据目录搬迁前端界面` | S1、S2、S3 |
| 13 | `2026-12-06_工作流历史版本` | S1、S2、S3（候选台账） |
| 14 | `2026-12-06_知识检索` | S1、S2、S3（候选台账） |

开工场景分母：**14 份日志 / 42 个场景**。

为核对引用与行号而读取的源码（未改动）：`astrophoto/core/paths.py`、`astrophoto/storage/paths.py`、`astrophoto/storage/locations.py`、`astrophoto/storage/node_results.py`、`astrophoto/assets/imports/service.py`、`astrophoto/assets/catalog/service.py`、`extension/siril/nodes/{bad_pixels,calibration,registration,autostretch}.py`、`scripts/{check_node,siril_locales}.py`、`frontend/src/features/storage/{DataRootSection,StoragePage}.vue`、`frontend/src/features/nodes/sources/fitsSource.tsx`、`docs/modules/{storage,assets,workflow}.md`（只读）。

## 2. 基线与命令

工作树基线：HEAD `d9807ba`，开工 `git status --porcelain` 含大量未提交删除（旧归档目录退出）与未跟踪活动目录；本 lane 的目标目录均为未跟踪目录，移动与改写为工作树操作，未暂存。

| # | 命令 | 退出码 | 结果 | 用途 |
| --- | --- | --- | --- | --- |
| M1 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_storage_api.py -k "delete_migrates_local_library_and_preserves_references or delete_collision_keeps_registered_source_and_can_retry or removal_migration_is_visible_before_delete_returns or http_active_migration_target_cannot_be_removed"` | 0 | **4 passed / 60 deselected** | 迁移三条场景（正常迁移、同名冲突、进行中可见与目标保护） |
| M2 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` | 0 | **19 passed** | 校准绑定替换/令牌复核的批量与提交期证据 |
| M3 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider "tests/integration/test_photography_library.py::test_copy_preview_snapshot_and_independent_identity"` | 0 | **1 passed** | 不同来源同内容文件独立入库 |
| M4 | `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-inventory.py` | 0 | 活动 **296** / 归档 154；缺章节 0、零场景 0、多场景 141、失效本地链接 0、证据 130 | 六章节、零场景与链接复核 |
| M5 | `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py` | 0 | 相对链接 1452，失效 0、无效锚点 0 | 引用于本 lane 改写后复核 |

M1–M3 中 0 failed、0 skipped。M1–M3 只证明被点名的用例通过，不代表未执行的真实宿主、真实 Siril 与前端界面已验收。

## 3. 逐日志判定

### 3.1 判定表

| # | 日志 | 场景数 | 判定 | 理由 |
| --- | --- | ---: | --- | --- |
| 1 | 删除存储位置时迁移受管文件 | 3 | 拆分 3 | 正常删除迁移（成功）、目标同名冲突（冲突态 + 重试）、迁移进行中状态/活动目标保护（进行中态）三者的前置与可观察结果不同 |
| 2 | 同类型校准新绑定替换旧绑定 | 3 | 拆分 2 | 预检回执（读）与确认提交（写 + 令牌复核）操作不同；S3 自述「与 S1/S2 同一场景」且是确认路径的批量入口运行证据，并入确认场景，不另建目录 |
| 3 | 新增存储位置拒绝卷根与重叠路径 | 3 | 拆分 3 | 卷根（`INVALID_STORAGE_PATH` + PNG 证据）、重叠（`STORAGE_PATH_CONFLICT` + 脱敏文字记录）、合法空目录登记成功（正向）各自独立；证据所有者不同 |
| 4 | 重复导入同一来源以冲突拒绝 | 3 | 拆分 2 | 同一来源重复提交被拒（失败态）与不同来源同内容独立入库（成功态）操作与结果不同；S3 是 S2 的运行证据，合并保留 |
| 5 | 业务节点显式注册与离线翻译 | 3 | 拆分 3 | `check_node <id>`、`siril_locales --check`、注册测试对 `/object_info` 三个入口的命令与结果不同 |
| 6 | 坏像素修复单节点 | 3 | 拆分 3 | 四种输入组合（正向路由/结果）、阈值与模式非法报错（异常）、无坏像素图输入端口（Schema/注册）可观察结果不同 |
| 7 | 导入文件夹显示成员列表 | 3 | 拆分 3 | 本地目录列举与子帧组成员 API 列举前置与数据来源不同；加载/空/失败三态是状态反馈而非内容列举 |
| 8 | 校准图像单张与批量合并节点 | 3 | 拆分 3（保留二选一为一场景） | 选项到 CLI 映射（命令行内容）与端口显示名（Schema 文案）可独立验收；单张/批量两入口共用同一节点、同一端口对与同一互斥校验，作为「二选一」契约整体保留，避免把同一契约拆到三个目录 |
| 9 | 节点结果作用域与删除撤销 | 3 | 拆分 3 | 本次运行内成功替换/失败保留、删除撤销（跨任务拒绝发布）、关闭存储跨会话清理三者的操作与生命周期不同 |
| 10 | 配准参考帧三策略 | 3 | 拆分 3 | 默认、手动、自动三策略的命令序列与核对对象不同（默认只 `register`；手动 `getref`+映射+`setref`；自动 `-2pass`+`seqapplyref` 两阶段计数） |
| 11 | 阴影裁剪参数无业务上下限 | 3 | 拆分 2（并入 1） | Node 2.0 加减按钮交互与 Schema/后端参数契约操作不同，拆出；`targetbg` 0–1（原 S3）是同一「读节点参数范围」操作的附加断言，并入 S1 |
| 12 | 数据目录搬迁前端界面 | 3 | 拆分 3 | 预检与阻断（只读检查）、确认/阶段/失败回执（写流程）、选择器不可用手动表单（降级输入）操作与可观察结果不同 |
| 13 | 工作流历史版本 | 3 | **保留候选台账，不拆** | 见 §6.1 |
| 14 | 知识检索 | 3 | **保留候选台账，不拆** | 见 §6.1 |

收工分母：**35 个活动目录 / 39 个场景**（33 个场景目录各 1 场景 + 2 个候选台账各 3 场景）。42 → 39 的差额来自 3 处合并（#2 S3 并入 S2、#4 S3 并入 S2、#11 S3 并入 S1），均属同一操作/Schema 读取的互补断言，不是删除内容。

### 3.2 新旧路径映射

| 原日志 | 原场景 | 新路径 | 状态（不变） |
| --- | --- | --- | --- |
| 删除存储位置时迁移受管文件 | S1 删除源位置迁移 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 同名冲突 | `2026-11-22_迁移同名冲突保留源与重试/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 可见性与活动目标保护 | `2026-11-22_迁移进行中状态可见与活动目标保护/log.md` 新增 | 活动 / 未验证 |
| 同类型校准新绑定替换旧绑定 | S1 预检回执 | `2026-11-22_校准绑定预检列出被替换主帧/log.md` 新增 | 活动 / 未验证 |
| 同上 | S2 确认替换与令牌 + S3 批量入口证据 | 原路径保留（合并为一个场景） | 活动 / 未验证 |
| 新增存储位置拒绝卷根与重叠路径 | S1 卷根拒绝 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 重叠拒绝 | `2026-11-22_新增存储位置拒绝重叠路径/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 合法空目录登记 | `2026-11-22_新增存储位置登记互不包含空目录/log.md` 新增 | 活动 / 未验证 |
| 重复导入同一来源以冲突拒绝 | S1 同一来源重复提交 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2+S3 不同来源同内容 | `2026-11-22_不同来源同内容文件各自独立入库/log.md` 新增 | 活动 / 未验证 |
| 业务节点显式注册与离线翻译 | S1 单节点定向检查 | `2026-11-28_单节点定向检查入口/log.md` 新增 | 活动 / 未验证 |
| 同上 | S2 翻译漂移检查 | `2026-11-28_离线翻译生成与漂移检查/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 注册一致性 | 原路径保留 | 活动 / 未验证 |
| 坏像素修复单节点 | S1 四种输入组合 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 阈值与非法模式 | `2026-11-28_坏像素修复阈值与非法模式报错/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 无坏像素图输入 | `2026-11-28_坏像素修复节点无坏像素图输入/log.md` 新增 | 活动 / 未验证 |
| 导入文件夹显示成员列表 | S1 本地文件夹列举 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 子帧组成员列举 | `2026-11-28_子帧组成员列表按登记分页/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 三态 | `2026-11-28_成员列表加载空与失败三态/log.md` 新增 | 活动 / 未验证 |
| 校准图像单张与批量合并节点 | S1 单张/批量二选一 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 选项到 CLI | `2026-11-28_校准节点选项到CLI映射/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 端口命名 | `2026-11-28_校准节点端口命名与输出槽/log.md` 新增 | 活动 / 未验证 |
| 节点结果作用域与删除撤销 | S1 成功替换/失败保留 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 删除撤销 | `2026-11-28_节点删除撤销结果并阻止再发布/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 关闭存储清缓存 | `2026-11-28_关闭存储清理节点结果缓存/log.md` 新增 | 活动 / 未验证 |
| 配准参考帧三策略 | S1 默认策略 | 原路径保留 | 活动 / 未验证 |
| 同上 | S2 手动策略 | `2026-11-28_配准参考帧手动指定与映射核对/log.md` 新增 | 活动 / 未验证 |
| 同上 | S3 自动策略 | `2026-11-28_配准参考帧自动两阶段选择/log.md` 新增 | 活动 / 未验证 |
| 阴影裁剪参数无业务上下限 | S1 参数范围 + S3 `targetbg` | 原路径保留（合并） | 活动 / 未验证（部分未执行） |
| 同上 | S2 Node 2.0 加减 | `2026-11-28_阴影裁剪加减不跳到零/log.md` 新增 | 活动 / 未验证 |
| 数据目录搬迁前端界面 | S1 预检与阻断 | `2026-12-05_数据目录搬迁预检与阻断/log.md` 新增 | 活动 / 需用户界面验收 |
| 同上 | S2 确认与阶段/失败回执 | 原路径保留 | 活动 / 需用户界面验收 |
| 同上 | S3 手动表单 | `2026-12-05_数据目录搬迁选择器不可用手动表单/log.md` 新增 | 活动 / 需用户界面验收 |
| 工作流历史版本 | S1–S3 | 原路径保留，未拆 | 候选、待决定 |
| 知识检索 | S1–S3 | 原路径保留，未拆 | 候选、待决定 |

保留目录名与实际场景不逐一对应的四处：`2026-11-22_新增存储位置拒绝卷根与重叠路径`（现只持卷根拒绝）、`2026-11-28_配准参考帧三策略`（现只持默认策略）、`2026-11-28_节点结果作用域与删除撤销`（现只持成功替换/失败保留）、`2026-11-28_业务节点显式注册与离线翻译`（现只持注册一致性）。改名会牵动历史报告中的纯文本引用与证据路径，本 lane 选择保留目录名，在各日志「当前状态」「关键变化」中写明迁出范围。四个目录均只存一个场景，不构成混合日志。

### 3.3 证据归属

| 证据 | 所有者 | 其他日志的引用方式 |
| --- | --- | --- |
| `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-drive-root.png` | 卷根拒绝（原路径保留） | 无 |
| `2026-11-22_新增存储位置拒绝重叠路径/evidence/storage-path-conflict-说明.md` | 重叠拒绝（本次移入） | 卷根拒绝日志以文字说明该分支见重叠目录，不复制内容 |
| `RUN-003/backend-integration.xml`（历史宿主批次） | `2026-11-22_设备五类档案新增与编辑保存` | 迁移三条场景按名引用，不复制 |
| `tests/integration/test_storage_api.py` 四条用例 | 迁移三条场景各自持有本场景断言 | 互不引用对方断言 |
| `tests/backend/test_calibration_rules.py` 等 19 passed | 校准绑定确认场景 | 预检场景只写「无用例断言回执内容」 |

## 4. 实际修改（路径级）

新增 21 个活动目录（各 1 个 `log.md`）：

1. `.agents/features/archive/paused/feature/2026-11-22_迁移同名冲突保留源与重试/log.md`
2. `.agents/features/archive/paused/feature/2026-11-22_迁移进行中状态可见与活动目标保护/log.md`
3. `.agents/features/archive/paused/feature/2026-11-22_校准绑定预检列出被替换主帧/log.md`
4. `.agents/features/archive/paused/feature/2026-11-22_新增存储位置拒绝重叠路径/log.md`
5. `.agents/features/archive/paused/feature/2026-11-22_新增存储位置登记互不包含空目录/log.md`
6. `.agents/features/archive/paused/feature/2026-11-22_不同来源同内容文件各自独立入库/log.md`
7. `.agents/features/archive/paused/refactor/2026-11-28_单节点定向检查入口/log.md`
8. `.agents/features/archive/paused/refactor/2026-11-28_离线翻译生成与漂移检查/log.md`
9. `.agents/features/archive/paused/bugfix/2026-11-28_坏像素修复阈值与非法模式报错/log.md`
10. `.agents/features/archive/paused/feature/2026-11-28_坏像素修复节点无坏像素图输入/log.md`
11. `.agents/features/archive/paused/feature/2026-11-28_子帧组成员列表按登记分页/log.md`
12. `.agents/features/archive/paused/feature/2026-11-28_成员列表加载空与失败三态/log.md`
13. `.agents/features/archive/paused/feature/2026-11-28_校准节点选项到CLI映射/log.md`
14. `.agents/features/archive/paused/feature/2026-11-28_校准节点端口命名与输出槽/log.md`
15. `.agents/features/archive/paused/bugfix/2026-11-28_节点删除撤销结果并阻止再发布/log.md`
16. `.agents/features/2026-11-28_关闭存储清理节点结果缓存/log.md`
17. `.agents/features/archive/paused/feature/2026-11-28_配准参考帧手动指定与映射核对/log.md`
18. `.agents/features/archive/paused/feature/2026-11-28_配准参考帧自动两阶段选择/log.md`
19. `.agents/features/archive/paused/bugfix/2026-11-28_阴影裁剪加减不跳到零/log.md`
20. `.agents/features/2026-12-05_数据目录搬迁预检与阻断/log.md`
21. `.agents/features/2026-12-05_数据目录搬迁选择器不可用手动表单/log.md`

修改 12 个（原路径保留，只留本场景，需求按场景重排，追加 2026-12-07 影响文件与关键变化）：

22. `.agents/features/archive/paused/feature/2026-11-22_删除存储位置时迁移受管文件/log.md`
23. `.agents/features/archive/paused/feature/2026-11-22_同类型校准新绑定替换旧绑定/log.md`
24. `.agents/features/archive/paused/feature/2026-11-22_新增存储位置拒绝卷根与重叠路径/log.md`
25. `.agents/features/archive/paused/feature/2026-11-22_重复导入同一来源以冲突拒绝/log.md`
26. `.agents/features/archive/paused/refactor/2026-11-28_业务节点显式注册与离线翻译/log.md`
27. `.agents/features/archive/paused/feature/2026-11-28_坏像素修复单节点/log.md`
28. `.agents/features/archive/paused/feature/2026-11-28_导入文件夹显示成员列表/log.md`
29. `.agents/features/archive/paused/feature/2026-11-28_校准图像单张与批量合并节点/log.md`
30. `.agents/features/archive/paused/feature/2026-11-28_节点结果作用域与删除撤销/log.md`
31. `.agents/features/archive/paused/feature/2026-11-28_配准参考帧三策略/log.md`
32. `.agents/features/archive/paused/feature/2026-11-28_阴影裁剪参数无业务上下限/log.md`
33. `.agents/features/2026-12-05_数据目录搬迁前端界面/log.md`

移动 1 个证据文件（目录内相对路径）：

34. `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-path-conflict-说明.md` → `2026-11-22_新增存储位置拒绝重叠路径/evidence/storage-path-conflict-说明.md`；文件内「对应的验收场景」行同步改为重叠拒绝（原路径标注为历史标识）。

未删除任何目录：12 份多场景日志全部有至少一个场景留在原目录，无全量迁出的目录。未改动 2 份候选台账（#13、#14）。

新增本报告：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-splits-a.md`。

## 5. 测试结果

| 场景组 | 命令 | 退出码 | 结果 | 证据类别 |
| --- | --- | --- | --- | --- |
| 迁移三条场景 | M1 | 0 | 4 passed / 60 deselected | 合成集成用例（临时目录，非真实卷） |
| 校准绑定确认场景 | M2 | 0 | 19 passed | 后端替身/服务层用例 |
| 不同来源同内容 | M3 | 0 | 1 passed | 合成集成用例 |
| 日志结构与链接 | M4、M5 | 0 | 缺章节 0、零场景 0、失效链接 0 | 静态检查 |

未执行且未写成通过：`tests/nodes/test_registration.py`（需宿主依赖，M4/M5 不覆盖）、`DataRootRelocation.test.ts`、`StorageLifecyclePanel.test.ts`、`tests/nodes/test_sources.py` 相关前端用例、真实宿主 8188、真实 Siril CLI、跨卷/崩溃中断现场。

## 6. 未处理项与阻碍

### 6.1 两份候选台账未拆

`2026-12-06_工作流历史版本`、`2026-12-06_知识检索` 保持原状（各 3 个场景，状态「候选、待决定」，未授权实施）。理由：

1. 两份日志的 R1–R3 均为候选需求，无实现、无接口，三个场景的「未执行」不因拆分产生新的可验收信息。
2. 两份日志的待决定清单是主题级的（留存期限、恢复默认行为、删除联动、未保存图关联 / 来源与许可、知识格式、审核标准、检索接口、评测指标），无法按场景分配给单一目录；拆分会让同一待决定项在多个目录重复或悬空。
3. `docs/README.md:64`、`docs/README.md:66`、`docs/modules/workflow.md:51` 以 Markdown 链接指向这两个目录；`docs/` 不在本 lane 写权内，删除或改名会立即产生失效链接。

若主 Agent 决定按「一场景一 Feature」拆这两份，需同时改写上述三处 docs 链接，并把主题级待决定清单保留在其中一个承接目录或本调研 Feature。本 lane 未执行。

### 6.2 其他未处理项

1. **单张/批量入口未再拆**：`2026-11-28_校准图像单张与批量合并节点` 的 S1 同时覆盖单张（文件→文件路径）、批量（文件夹→文件夹路径）与双输入拒绝。三者共用同一节点、同一端口对与同一互斥校验，且由同一条注册/执行断言覆盖，按「同一操作的多项断言」保留为一个「二选一」场景（见 §3.1 #8）。
2. **目录名未改**：四处保留目录名大于实际场景（§3.2 末尾），改名会牵动历史报告纯文本引用，未执行。
3. **历史纯文本路径**：`report-05.md:168`、`report-06-references.md:177` 等以纯文本记录 `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-path-conflict-说明.md` 旧路径；文件已移至重叠目录，历史报告不覆盖，标注为历史标识。`report-05-siril.md:205`、`report-06-siril.md:225`、`report-05-build-siril-a.md` 等处对 `2026-11-28_配准参考帧三策略`、`2026-11-28_业务节点显式注册与离线翻译` 等目录名的引用仍可解析（目录保留）。
4. **他属日志的文字引用**：`.agents/features/archive/paused/feature/2026-11-28_配准部分成功发布成功帧/log.md:53`、`2026-11-28_汇集文件到节点结果目录/log.md:17` 等以文字引用本 lane 保留目录（仍存在），无需改动；若后续重命名需同步，相关文件不在本 lane 写权内。
5. **行号漂移更正**（本 lane 改写时按现行源码核对，已在新旧日志中采用正确值）：`astrophoto/core/paths.py` 的 `checked_path` 在 `:56-79`（原记 `:52-79`）；`astrophoto/storage/paths.py` 的 `validate_no_overlap` 在 `:81-84`（原记 `:82-85`）；`extension/siril/nodes/bad_pixels.py` 的两个路径输入在 `:113-114`（原记 `:109-115`）。
6. **docs 路径重组**：日志中 `docs/domains/{storage,assets}.md` 的引用已改写为现行 `docs/modules/{storage,assets}.md`，原路径在同处以「原 …」标注为历史标识；未改 `docs/`。
7. **未复核项**：本 lane 未复核 `report-06-completed-core.md` 的 `test_registration.py:220` 恒真断言、16 条命令 `describe()` 分类键失效，也未修任何测试与实现。

## 7. 执行披露

- 模型与推理等级：本 lane 由主 Agent 派发；运行环境未暴露可自证的模型/提供商标识，不作自证声明。
- 并发：单条子 Agent，未再派发下级。写入前逐个确认目标目录不存在或为本 lane 目标；工作树存在其他 lane 的未提交删除与新增，本 lane 未触碰清单外文件，未发现目标被他人改写。
- 失败与重试：无 provider 失败、无 429、无测试失败、无命令非零退出。一次批量文本替换脚本的 `assert` 全部命中，未重试。
- 写入方式：全部为工作树文件写入与一次 `mv`；未使用 `git add/commit/push/reset/stash/clean/checkout`，`git diff --cached --name-only` 复核为 0。
- 验证边界：M1–M3 为合成用例；真实宿主、真实 Siril、前端界面、跨卷与中断现场均未执行，相应场景保持「活动 / 未验证」，未把任一条写成通过。
