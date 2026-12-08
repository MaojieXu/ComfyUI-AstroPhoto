# 复制导入按可读路径落盘

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：复制导入的素材落在可读受管路径 `objects/<类型>/<素材名称>/<原文件名>`；同名、非法名不覆盖；改名同步移动目录且中断后可恢复。
- 当前进度：实现与用例存在，本轮复跑通过。
- 剩余工作与待决定：无。

## 当前需求

- R1（已确认，历史 PRD FR-01 素材结构）：复制模式默认工作区为 `storage/Local`，受管素材按 `objects/{subframes|videos|masters|images}/素材名称/原始文件名` 保存，长期目录与文件名不追加 UUID。
- R2（已确认，同一段）：冲突、非法名称或路径过长须明确报告，不覆盖文件、不静默改名；追加子帧保留原始文件名。
- R3（已确认，历史 TECH 可读受管存储路径）：改名按工作区租约，先在运行目录持久化旧路径、新路径与目录身份，正常退出或启动恢复时按数据库已提交路径完成或撤销移动。
- R4（现行，`docs/domains/storage.md`）：导入一律复制为受管副本，来源原文件不被修改。

## 方案与决策

- 分类目录由角色与文件类型决定：视频 `videos`、主帧与校准主帧 `masters`、子帧 `subframes`、其余 `images`（`astrophoto/assets/library/managed_paths.py:6-25`）；名称与素材名都先过 `validate_import_filename`，非法名转为 `INVALID_MANAGED_NAME`。
- 改名依赖 0010 引入的目录归属与恢复记录（`astrophoto/assets/library/managed_rename.py`）；空组改名失败时保留原归属（`tests/backend/test_managed_rename.py:80`）。
- 历史替代：源记录的 `storage_mode=external_reference|managed` 与 `external_path` 已删除，现行为 `AssetLocation(workspace_id, relative_key)`。
- 来源为 2026-11-24 源 Feature 的 DEV-103/104 与 PRD、TECH；属历史决策，本轮未新增决定。

## 验收场景

### S1：复制导入按可读路径落盘且同名不覆盖（关联 R1、R2）

- 前置条件：隔离数据根，一个含多帧的子帧文件夹。
- 操作与输入：以子帧组复制导入，再提交同名与非法名各一次，最后改组名。
- 预期结果：帧文件位于 `objects/subframes/<名称>/<原文件名>` 且整组只占一个目录；同名与非法名被拒绝；改名后目录随名称变化，失败可恢复。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_copied_subframe_group_stores_one_folder_and_frame_names tests/backend/test_managed_rename.py`，与同批 14 项一并 **passed**；改名用例覆盖正常与失败保留归属两种参数。
- 未覆盖项：真实宿主长路径与中文名视觉、真实双盘；`evidence/` 中的 RUN-001 实测（162 文件、源 SHA-256 不变）是 2026-11-23 旧版本的基线记录，只作环境与范围说明。

## 影响文件

- 2026-12-06｜移动｜`evidence/environment.txt`｜原 `assets/test-runs/RUN-001/environment.txt`，Windows 10.0.26200 / Node 26.13.1 / pnpm 11.25.0 / Python 3.12.16。
- 2026-12-06｜移动｜`evidence/head-RUN-001.txt`、`evidence/head-RUN-002.txt`｜原 RUN-001、RUN-002 的 HEAD `268d5682`。
- 2026-12-06｜移动｜`evidence/worktree.txt`｜RUN-001 时 108 行工作树改动清单（仅仓库相对路径）。
- 2026-12-06｜移动｜`evidence/snapshot-before.sha256`、`evidence/media-check-script.sha256`｜262 行源文件哈希与媒体校验脚本哈希。
- 2026-12-06｜新增｜`evidence/retest-scripts-RUN-002-redacted.json`、`evidence/equipment-integration-script-RUN-003-redacted.json`、`evidence/pagination-script-RUN-003-redacted.json`、`evidence/retest-scripts-RUN-003-redacted.json`｜由脚本 SHA-256 清单生成脱敏副本，把本机账户前缀替换为 `<repo>`；原件未复制。

## 关键变化

- 2026-12-06：本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S1 拆出，来源目录 `2026-11-24-03-asset-equipment-storage-integration`。
- 2026-12-06：本轮复跑判 completed。被脱敏的 4 份原件 SHA-256（前 16 位）：`18ef865cd8de59bf`、`3c0efe05f918890d`、`a4c922a4fe199a53`、`aa36597debd6a5ee`；原件保留在原目录，由主 Agent 统一处置。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
