# 上游结果收录前后下游预览稳定

## 当前状态

- 状态：已完成（completed／refactor）。串联两个 Siril 节点时，上游结果是否已收录都不改变下游预览的来源身份。
- 目标：同一 IMAGE_PATH 与下游正式标识在收录前后指向同一正式结果。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-06-v1-legacy-remediation 的 FR-chat1-001 AC-03、AC-04）：真实运行时错误处理、fail-fast 与跨节点链路保持可用，删除旧数据回退。
- R2（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-003 AC-03）：现行引用导入、受管文件与任务恢复继续按现行需求验证。

## 方案与决策

- 正式执行与预览复用已登记输出的稳定标识，传输仍用 IMAGE_PATH，保留版次与哈希校验。
- 收录只新增素材登记，不改变 FITS 内容与参数，因此不得让同一预览变成过期。
- 评审用「复制 FITS 代替 CLI」的替身复现，前端 Inspector 的视觉行为不在自动化范围。

## 验收场景

### S1：收录前后下游正式预览均可显示

- 前置条件：数据根可写，两个 Siril 节点可串联执行（处理用替身）。
- 操作与输入：运行 `tests/integration/test_siril_api.py::test_formal_output_feeds_downstream_previews_before_and_after_collection`。
- 预期结果：收录前下游候选与正式预览可用；通过真实 HTTP 收录上游后，同一 IMAGE_PATH 与下游正式标识重新请求仍显示同一正式结果。
- 当前验证：本轮实际运行，与搬迁用例合并 2 passed，本用例通过。未覆盖项：真实 Siril CLI 执行、真实宿主 Inspector 界面。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -v tests/integration/test_siril_api.py -p no:cacheprovider` 退出码 0，3 passed / 1 skipped；本用例 PASSED。原文「与搬迁用例合并 2 passed」的计数口径不成立：该文件现有 4 例（3 passed，skip 为 `test_autostretch_v3_shares_full_size_result_with_collection_and_export`，因未设 `ASTROPHOTO_SIRIL_TEST_CLI`），本用例单独通过。断言包括收录前下游候选与正式预览均 `ready`、`POST /library/assets` 收录上游后同一 `image_path` + `formal_id` 重试仍 `ready`。处理链仍为 `copyfile` 傅身（`monkeypatch.setattr(processing, "stretch", copy_frame)`），未调真实 Siril CLI；未覆盖项不变。

## 影响文件

- 2026-11-25｜修改｜`astrophoto/assets/{fits,service}.py`、`extension/siril/{processing,previews}.py`、`extension/siril/frontend/SirilNodes.tsx`｜来源身份与预览解析。
- 2026-11-25｜修改｜`tests/integration/test_siril_api.py`、`frontend/tests/components/ScientificNodes.test.ts`、`docs/domains/siril.md`｜串联预览回归与契约。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_上游结果收录前后下游预览稳定/log.md`｜承接 chat4-F02、chat6-F01 与 TC-chat1-007。

## 关键变化

- 2026-11-25：评审两次复现「收录后同一预览过期」，改为复用登记输出标识。
- 2026-11-25：补 aiohttp 回归覆盖收录前后两条路径，处理用 FITS 复制替身。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮定向用例通过。
