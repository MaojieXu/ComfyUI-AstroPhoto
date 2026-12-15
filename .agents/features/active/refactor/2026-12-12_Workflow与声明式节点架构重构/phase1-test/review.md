# Phase1 Test · 独立审查与复核

## 人工验收后的第二次独立审查

用户反馈人工验收基本通过后，由 GPT-6.3 Astra Xhigh 独立只读审查并复核。用户授权修复全部五项并提交。以下编号独立于首轮。未报告 P0，五项均已复核通过。

| 级别 | 复现、修复与回归 |
| --- | --- |
| P1-01 | A 的 x.fit 损坏并跳过，B、C 各有同名文件。选 x_2.fit 时预览像素 2，修复前正式执行为 3。正式结果在输出目录外保留未交付名称，先分配后缀再移除缺帧。test_skipped_collision_preserves_selected_file_through_aggregation 核对 B 仍为 2，C 仍使用 x_3.fit |
| P1-02 | Multiply(skip) → Crop → Average 原先在 Crop 预检遇坏帧失败。按上游实际交付检查，保留失败清单。test_skip_before_strict_batch_checks_only_delivered_frames 验证一张正常一张损坏，另加非等宽正常帧仍阻断 |
| P2-01 | 改倍率导致序列退回第一张。独立记录成员来源和接线，DeclaredPreview.test.ts 的 switching resolution 核对切倍率、工作流切回并重挂 |
| P2-02 | 同一 Split RGGB 从红改接蓝时仍显示红图。现在比较来源节点和输出槽，rewiring 测试用延迟回包检查蓝色请求发出时旧图已清除 |
| P2-03 | 8×8 和 9×8 在半倍率下均为 4×4。Add、Average 声明本次调用的原图尺寸约束，test_original_grid_conflict_hidden_by_rounding 分别验证预览和正式均拒绝 |

主 Agent 在修改前复现四个 Python 参数化用例失败及两个 Chromium 用例失败。复核者按源码独立复查，工作流重挂的附加用例随后由主 Agent 执行。以下为首轮记录。

审查范围为 9320b5ca 到 580407d0 的 Feature 已交付内容及本轮工作树，未包含 Step 2.4 和后续需求。独立审查者 phase1test_review 只读审查，主 Agent 负责复现、测试和修复。未报告 P0，1 项 P1 和 2 项 P2 已处理。实际发生频率未知。

## P1-01 · 批量裁剪后筛选绕过尺寸要求

`src/astrophoto/workflow/preview/compute.py` 的 Planner._members 按输出选集过滤。原 check_sequence_dimensions 仅从该选集回溯，漏掉 Batch Crop 收到的其他帧。正式执行在 `execution/batch.py` 对整个输入组检查。

主 Agent 用 8 × 8 和 9 × 8 两帧复现，记录在 .artifact/phase1-test/crop.log。裁剪区域 2 × 2，两帧都放得下。用户确认本轮修复，保留单帧按需预览。

| 链路 | 修复前 | 修复后 |
| --- | --- | --- |
| FolderSource → 筛选第一张 → Batch Crop → Average | 预览和裁剪通过 | 保持通过 |
| FolderSource → Batch Crop → 筛选第一张 → Average | 预览成功，正式裁剪报宽度不同 | 整组预览和正式裁剪均拒绝，指明冲突帧和两组尺寸 |
| 单看 Batch Crop 第一帧 | 正常 | 仍可按需取图 |

Planner 按生产节点记录原输入列表，PreviewService 在实际请求包含整组消费者时、读取缓存前校验。每个批次只检查一次，不把整组引用放入缓存版本。test_uniform_dimensions_follow_producer_before_or_after_selection 先用同尺寸预热缓存，再改变被筛掉帧的宽度。改前 1 失败、1 通过，改后两个方向均通过。独立复核通过。

## P2-01 · 新版单选多选候选入口

旧 SourceSync 的两处文件选择仍走 files 配置，不能覆盖声明式选择器。新增 DeclaredPreview.test.ts 的 declared selection 参数化测试。单选和多选分别通过 relative_to 解析输入端口，核对实际 POST 的 members_only、上游值和目录边。失效名称保留并显示提示，不修改图。旧路径另保留。定向 2 项通过，独立复核通过。

## P2-02 · 跨显示模式共享计算

原相同参数请求在 pending 就可合并，无法验证不同显示模式之间是否共享底层计算。新增 test_cross_stretch_readers_share_compute_after_first_cancel。Normal 与 Strong 形成两项请求，等待实际计算需求均登记后取消 Normal，Strong 成功且算法只执行一次。验证需求、读者和待处理项归零。定向通过，独立复核通过。

## 全量复跑时发现的时间戳问题

素材及其分类记录原本分别给创建时间和更新时间调用 utc_now。连续读时钟可能得到不同微秒。主 Agent 用递增时钟复现，初次插入 Video 两字段相差 1 微秒。修复 database/models.py 和 database/catalog_models.py，初次插入未传更新时间时复用当前行创建时间，显式传值和后续编辑仍走原逻辑。test_asset_timestamps.py 使用递增时钟同时验证素材和分类行。该文件 9 项通过，独立复核通过。
