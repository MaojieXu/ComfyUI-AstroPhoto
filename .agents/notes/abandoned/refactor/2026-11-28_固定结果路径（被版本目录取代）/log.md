# 固定结果路径（被版本目录取代）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R16 与 R19、`DEV.md` 结果存储段、`TEST.md` R16 验证）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-b.md`。

## 当前状态
- 状态：已放弃（abandoned-refactor，2026-12-06 整理）。R16 的固定文件名方案被同一 PRD 的 R19 当场改写为通用节点结果目录。
- 目标（原）：移除结果版本 UUID 目录，每个节点直接在自身目录写 `result.fit` 与 `preview.png`，替换旧结果，不维护旧版本供下游读取。
- 取代关系：R19 明确「本项更新 R16 的具体存储路径」，改为按端口组织产物、预览另存，并把交付队列的版本与当前结果分开。
- 现状：`astrophoto/storage/node_results.py` 提供 `publish()`（当前结果）与 `publish_version()`/`mark_formal_version()`（`versions/<版本>`）；FITS 与 PNG 写在 `versions/<版本>` 下。

## 当前需求
- R1（原，已确认 2026-11-28 @chat1，已被取代）：固定结果路径，删除版本目录。
- R2（现行，已确认）：AutoStretch 使用节点结果目录，在节点作用域 `versions/<版本>` 下发布 FITS 与 PNG；队列交付版本保留到作用域清理或队列结束（`docs/domains/siril.md:68`）。
- R3（现行）：下游通过 `IMAGE_PATH` 接收结果文件绝对路径，结果入库通过 `ASTROPHOTO_FORMAL_RESULT` 接收本次队列确认的版本。

## 方案与决策
- 原方案的动机：版本目录让下游读到旧版本，用户不清楚哪份是当前结果。
- 被取代原因：同一 PRD 的 R19 需要队列与调参共用当前结果、又要把交给队列的版本保留到队列结束；单一固定文件名无法同时满足这两点。
- 影响：当前结果与队列交付版本分离，由 `NodeResultStore` 记录身份；删除节点时撤销结果并阻止再次发布。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1（已撤销）：固定 `result.fit` 与 `preview.png`
- 原前置条件：AutoStretch 节点已运行一次。
- 原操作与输入：再次运行并让下游读取结果。
- 原预期结果：节点目录只有一份 `result.fit` 与 `preview.png`，无版本子目录。
- 当前验证：不适用（需求已取代）。静态核对：`astrophoto/storage/node_results.py:172-179,191,203-235` 使用 `versions/<版本>` 目录；`docs/domains/siril.md:68` 已把该结构写成现行契约。本轮未运行 pytest、未启动宿主。
- 未覆盖：无（固定文件名形态已无载体）。

### S2：当前结果与队列交付版本并存（关联 R2、R3）
- 前置条件：存储已初始化，AutoStretch 已产出结果。
- 操作与输入：连续两次运行同一节点，随后让下游与结果入库分别读取。
- 预期结果：当前结果被完整新结果替换；交付给队列的版本保留到队列结束；下游拿到绝对路径。
- 当前验证：未执行。静态依据为 `node_results.py` 的 `publish`/`publish_version`/`mark_formal_version` 三个入口与 `docs/domains/siril.md:68`；`tests/backend/test_node_results.py` 有对应断言，本轮未运行。
- 未覆盖：队列借用期间版本回收的真实时序；用户对「当前结果 + 交付版本」并存形态的确认（另见 `2026-11-28_节点当前结果单一来源` 的 Q1）。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/abandoned/refactor/2026-11-28_固定结果路径（被版本目录取代）/log.md`｜记录被 R19 改写的存储路径需求。
- 未改动：`astrophoto/storage/node_results.py`、`docs/domains/siril.md`、`tests/backend/test_node_results.py`、历史源目录。

## 关键变化
- 2026-11-28：用户先确认固定结果路径，删除版本 UUID 目录（R16）。
- 2026-11-28：同一 PRD 的 R19 改写 R16，改为 `versions/<版本>` 并拆出队列交付版本。
- 2026-12-06：从归档提取并判 abandoned-refactor；不判 completed，因为原方案从未按「固定文件名」验收。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
