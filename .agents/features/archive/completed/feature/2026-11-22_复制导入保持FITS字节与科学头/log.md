# 复制导入保持 FITS 字节与科学头

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：复制导入 FITS 后文件摘要不变，`BITPIX/NAXIS*/BSCALE/BZERO/EXPTIME/GAIN/CCD-TEMP` 等科学头逐项保持，不被静默重写。
- 进度：复制路径按字节搬运并登记发布前后指纹，读取科学头只读原始字节；无重写或规范化步骤。
- 剩余工作：无。待决定：无。

## 当前需求
- R1：复制导入后文件 SHA-256 与来源一致（已确认，历史 AC-05、TC-115-R1）。
- R2：科学头字段逐项相同，不因导入做单位换算、缩放或压缩（已确认）。
- R3：发布前后指纹比对失败时报错，不发布损坏副本（已确认）。
- R4：FITS 头解析只读不写，未知或缺失字段按未知处理而不补默认值（已确认）。

## 方案与决策
- 头字段解析：`astrophoto/assets/fits.py:51-88` 按卡读取关键字段，缺失返回未知，不改写文件。
- 字节一致性：`astrophoto/storage/manager.py` 在发布前后计算并比对文件指纹。
- 历史取舍：不做「科学头规范化」，把解析与写入彻底分离，避免导入顺带改采集参数。

## 验收场景
### S1：16-bit 与 32-bit FITS 复制后字节与头一致（关联 R1、R2、R3）
- 前置条件：隔离数据根，一份 16-bit 与一份 32-bit FITS 样本，含曝光、增益、温度等头字段。
- 操作与输入：以复制方式导入两份文件，比对 SHA-256 与头字段。
- 预期结果：摘要一致；`BITPIX`、`NAXIS*`、`BSCALE`、`BZERO`、`EXPTIME`、`GAIN`、`CCD-TEMP` 逐项相同；无静默重写。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_photography_library.py::test_copy_import_preserves_fits_bytes_and_scientific_headers` → **1 passed**。
- 未覆盖项：多扩展 HDU 与压缩（`.fits.gz`、分块压缩）样本未覆盖；大文件（>2 GB）未验。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-22_复制导入保持FITS字节与科学头/log.md｜单一场景归档记录。
- 2026-12-06｜引用｜.agents/features/archive/abandoned/feature/2026-11-22_MCP待批导入提案有效期与队列上限/evidence/RUN-002/backend-integration.xml｜历史批次逐用例记录（共享，未复制）。

## 关键变化
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（AC-05、TC-115-R1）迁出（源场景 SC-L2-35）。判为已完成：当前版本用例本轮通过，摘要与七个头字段断言齐全；多 HDU 与压缩样本列入未覆盖项。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
