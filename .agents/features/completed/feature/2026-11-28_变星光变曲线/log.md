# 变星光变曲线

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S47，行 1741-1792）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：stub）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为替身 CLI（无真实 Siril 调用）。源评审结论为暂缓（`GOAL-节点草图与规范.md` S47，行 1743），未见解除暂缓的用户决定；2026-12-07 用户决定「其他现存或待定节点相关内容先保留」只表示节点内容先保留，不等同暂缓解除或参数确认。状态保持活动、候选、待决定，不改为 completed。
- **目标**：用 `light_curve` 对序列中的目标星与比较星做孔径测光，输出相对光变数据。
- **实际结果**：像素与天球两种模式、时间映射、缺失帧与非有限值统计、发布前清理、在线比较星清单分支均已实现；PNG 只在 Siril 实际产出时随目录发布。
- **未完成事项**：真实观测序列的时间单位与缺失帧在真实素材上的表现；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S47，行 1741-1792）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S47，行 1741-1792 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：观测序列 `FOLDER_PATH` 必需，输出含已验证 `light_curve.dat` 的文件夹，PNG 存在时一并发布。
- R2（历史方案，同上）：帧、时间、测量通道与比较星来源必须保留映射；不得因 PNG 缺失判定失败，也不得把无数据的 DAT 当成功。

## 方案与决策

- `commands` 与 `measure_light_curve` 按模式显式配置 `setphot` 再调用 `light_curve`，坐标与 `-ninastars` 分支分开（`extension/siril/nodes/light_curve.py:62-94,227-311`）。
- `parse_curve` 校验 JD 唯一性并统计非有限行，`frame_information` 拒绝时间碰撞与曝光不一致（同文件 `:138-226`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：序列测光、时间映射与发布清理（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_light_curve`，有带 `DATE-OBS` 的已对齐序列。
- 操作与输入：以像素坐标模式运行；再以在线比较星模式运行；最后构造时间碰撞与变曝光序列。
- 预期结果：发布目录含校验后的 `light_curve.dat`，非有限行被计数剔除；时间碰撞与变曝光报错；发布前清理中间产物。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_light_curve.py` → **6 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 更正：上句「需真实 Siril 的用例因此实际执行而非跳过」不成立。`tests/backend/test_siril_light_curve.py` 的 6 项用例全部 monkeypatch 掉 `run_script` 或 `script_target`，没有一项调用真实 Siril；替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证。第七阶段复跑：设 `ASTROPHOTO_SIRIL_TEST_CLI` 时 **6 passed**，不设该变量时同为 **6 passed**，说明该文件的 6 项用例全部不触达真实 CLI。
- 未覆盖：真实观测序列上的光变曲线质量；真实宿主的曲线图展示。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_变星光变曲线/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/light_curve.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_变星光变曲线/` → `.agents/features/paused/feature/2026-11-28_变星光变曲线/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S47，行 1741-1792 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_light_curve.py` 实跑 6 passed（docs/domains/node-list.md:138 登记 `AstroPhotoSiril_light_curve`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：替身），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为替身 CLI，原有「真实 Siril 实际执行」表述不成立，已追加更正；状态保持活动、候选、待决定，不改为 completed。逐条判定与实际命令见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-107。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_变星光变曲线` → `completed/feature/2026-11-28_变星光变曲线`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/light_curve.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实光变曲线输出验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
