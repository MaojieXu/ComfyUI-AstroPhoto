# report-03 · lane「存储领域」迁移报告

## 0. 元信息

| 项目 | 实际值 |
| --- | --- |
| 任务 | 按 report-02 / report-02-a1 / report-02-a3 §3.1 / 归档 log 补齐 `docs/domains/storage.md` 的实现现状 |
| 允许修改 | `docs/domains/storage.md`（本报告另列） |
| 实际写入 | `docs/domains/storage.md`、本报告 |
| 未做 | 未改代码、测试、归档、其他 docs；无 git 写操作；未删除文件；未运行后端/集成测试 |
| 仓库其他改动 | 工作树已有他人改动（`.agents/features/2026-12-05-01-standardization/*` 删除、`docs/README.md`、`docs/architecture/*`、`tests/packaging/test_document_navigation.py` 等），不归因于本 lane |

## 1. 迁移条目表（源路径:行 → 目标章节）

| # | 源证据 | 事实 | 目标位置（新版行号） |
| --- | --- | --- | --- |
| 1 | `astrophoto/storage/lifecycle.py:29-31`（`StoragePhase`、`StorageStep`）；`:119-120`（`RETRY_SECONDS`、`USER_ERRORS`）；`:241-250`（`open()` 的 503/423/复用分支）；`:676-680`、`:723-741`（`_schedule_locked`、失败分派与 `_retry_source`）；`astrophoto/storage/runtime.py:107,125,134,148,158`、`lifecycle.py:700`（step 推进） | 9 个 phase + 5 个 step；`resetting` 期间 `POST /storage/open` 返回 423；`waiting_user` 与 `waiting_retry` 的差异（错误码集合、都写 `next_retry_at`、`waiting_user` 不保留恢复来源） | `### 生命周期状态`（19-33 行） |
| 2 | `astrophoto/storage/routes.py:205-209`；`astrophoto/storage/data_root.py:332-338`（`plan`）、`:412-415`（计划字段）；`astrophoto/storage/lifecycle.py:252-281`（`relocate` 与 `relocation` 字段）；`astrophoto/storage/schemas.py:54-62`、`:257-279` | preflight 入参 `target_path`，返回 `source/target/instance_id/copy_bytes/free_bytes/files/external_workspaces`；拒绝条件；`relocation.step` 取值 `preparing/copying/verifying/switching/failed` | `### 就绪检查与位置记录`，界面搬迁段后新增一段（151 行） |
| 3 | `astrophoto/storage/data_root.py:33`（`ROOT_LINK`）、`:54-56`（`config/roots.json`、`root-catalog.lock`）、`:215-217`、`:449-468`；`astrophoto/storage/initializer.py:131-134`、`:170-181`；`astrophoto/storage/config.py:79-92` | 四文件布局：`config/manifest.json`、`config/settings.json`、`config/roots.json`（初始配置根）、`config/root-link.json`（搬家后的根），含位置、字段与写入时机 | `### 数据根内协调`，登记段后新增表（119-124 行）；原文中「整库搬家后，目标根的 `config/root-link.json` 仍指向初始配置根」一句移入该表，避免重复 |
| 4 | `docs/domains/storage.md:81`（旧文「素材以引用方式导入……登记后的引用指向原始文件绝对路径」）；事实：`astrophoto/database/models.py:40-48`（`AssetLocation` 仅 `workspace_id` + `relative_key` + 唯一约束）、`astrophoto/assets/imports/service.py:248`（`originals_retained: True`） | 删除「引用/仅登记」残留，改为受管副本事实 | `### 任务历史与精简` 段内导入来源段（97 行，改写首句与末句） |

## 2. 改动文件与行数变化

| 文件 | 变化 | 说明 |
| --- | --- | --- |
| `docs/domains/storage.md` | 157 → 182 行；`git diff --numstat` = `27 2`（27 增 / 2 删） | 新增 `### 生命周期状态`（含 9 行表）、`### 数据根内协调` 下 4 行表、搬迁段后 1 段；改写引用导入段；删除 1 句与新表重复的 root-link 描述 |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-03-storage.md` | 新建 | 本报告 |

## 3. 未迁移及原因

| 项 | 原因 |
| --- | --- |
| a1 §A-2：`docs/domains/storage.md:168` 仍写「SQLite `VACUUM INTO`」，实现为 SQLite 在线备份 API（`astrophoto/database/manager.py:233-256`、`astrophoto/storage/recovery.py:91`） | 不在本 lane 列出的 4 项迁移内容内；属新增的事实修正，需授权后再改 |
| a1 §A-3：`docs/api/http/contracts.md:21` 缺少 503/423 分支 | 该文件不在允许修改范围；本文的 9 状态表已承载 `POST /storage/open` 的状态语义，契约页需另行同步 |
| a1 §A-4：`SCHEMA_REVISION = 1` + `create_all`、无迁移链 | 本页只有等价表述（180 行）；点明常量与已删除 Alembic 涉及 `docs/domains/equipment.md:31` 归属，超出本 lane |
| 条目 4「恢复保护与 sidecar 说明」 | `docs/domains/storage.md:168` 已包含 `database/.assets-recovery.json`、SQLite 辅助文件复核、扫描后出现的 sidecar → `RECOVERY_REQUIRED` 与「不保证阻止外部程序写入」的边界，无需补写 |
| D8 是否面向用户写全 9 状态 | 未决，未裁决。本次表按 report-02 的处置要求写成实现现状（字段取值与请求结果），不含用户侧文案或产品承诺 |
| D9 部分素材转移入口 | 未决，未改迁移与限额段 |
| D10 离线 `move`/`rollback` 命令去留 | 未决，未改离线命令与回滚段（153-166 行保持原样） |

## 4. 验证用只读命令与结果

| 命令 | 结果 |
| --- | --- |
| `git diff --numstat -- docs/domains/storage.md` | `27	2	docs/domains/storage.md` |
| `git diff -- docs/domains/storage.md` | 4 处改动均在允许文件内；工作树其他改动为他人未提交内容，本 lane 未触碰 |
| `grep -rn "引用方式\|仅登记" docs/domains/` | 零命中（残留表述已清除） |
| `sed -n 29,31p astrophoto/storage/lifecycle.py`、`sed -n 241,250p astrophoto/storage/lifecycle.py` | 与表中 phase/step 枚举、503/423 分支逐字对应 |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | `4 passed`（文档链接、归属入口、已退役路径、归档章节门槛） |
| `grep -n "^##\|^###" docs/domains/storage.md` | 新增 `### 生命周期状态` 为 19 行，其余标题顺序未变 |

## 5. 未覆盖

1. 未运行 `tests/backend`、`tests/integration` 的存储用例；本文所有实现描述来自源码静态阅读。
2. 未在真实宿主 8188 预览，界面文案与 9 状态展示未验收（D8 未决）。
3. `docs/api/inventory.json` 与 `docs/api/http/contracts.md` 未同步，二者与新表的措辞一致性未核对（不在允许范围）。
4. 搬迁恢复点（临时目录清理、转移标记、根登记写入、锁释放）沿用 160-166 行既有描述，本次未逐条复核对源码；`runtime/root-transfer.json` 的命名只在既有「转移标记」措辞中出现，未在本文展开。
5. `waiting_user`/`waiting_retry` 与前端 `frontend/src/features/storage/useStorageLifecycle.ts` 的映射只核了 `relocation.step === 'failed'` 与 `['waiting_retry','waiting_user']` 两处分支，未逐行比对整份状态处理。

SELFAUDIT: 读 `AGENTS.md`、`docs/README.md`、report-02 §4、report-02-a1 全篇、report-02-a3 §3.1、归档 `log.md`、`docs/domains/storage.md` 全文；核对 `lifecycle.py`、`routes.py`、`data_root.py`、`initializer.py`、`config.py`、`schemas.py`、`reset.py`、`database/models.py` 定点函数级；写入 2 个文件，其中允许文件 1 个（`docs/domains/storage.md`）；迁移条目 4/4 落地，未迁移 7 项均给出原因；未运行后端与集成测试，未在真实宿主预览。
