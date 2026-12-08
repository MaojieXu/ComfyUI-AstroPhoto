# STARNET星点分离真实引擎

## 当前状态

- 状态：活动 Feature，命令构造与进程树替身成立、真实引擎未验证（2026-12-06 建档）。
- 目标：本机安装 StarNet 程序与权重后，单张与序列星点分离产出星点图与无星图；失败或取消时不发布。
- 当前进度：静态核对 `extension/siril/nodes/star_separation.py:29` 的 `starnet_command(*, stretch, upscale, starmask, stride=256, batch)`、`:33` 的单张/序列命令选择、`:45-46` 的设置复用宿主环境变量；`extension/siril/process_tree.py` 负责进程树终止。
- 剩余工作：在装有 StarNet 的机器上跑单张与序列各一次，确认产物与失败/取消不发布；确认默认输出为星点图而非无星图。
- 待决定事项：无。

## 当前需求

- R1：单张与序列都能调用本地 StarNet，参数含是否拉伸、是否上采样、是否输出星点掩版与 stride（来源历史 PRD 的 StarNet 需求，无单独用户确认记录）。
- R2：StarNet 不自动生成预览；默认输出星点图（决策记录见归档）。
- R3：失败或用户取消时不发布结果。

## 方案与决策

- 程序与权重路径复用宿主已配置的环境变量，不在节点里另填路径，避免两处配置漂移。
- stride 默认 256 且限定 Siril 可接受的偶数范围，提示写明只在安装版本与图像需要时修改。
- 上采样只是临时放大，结果恢复原始尺寸，避免把放大尺寸写进结果。
- 取消与失败通过进程树终止并抑制发布，不保留半成品。
- 来源：历史归档 Feature「节点双语与本地化跟进」的 R5/R14 与 StarNet 验收行，属历史记录。

## 验收场景

### S1：真实引擎单张分离

- 前置条件：本机已安装 StarNet 程序与权重，节点已加载一张可读 FITS。
- 操作与输入：执行单张星点分离。
- 预期结果：产出星点图与无星图两类结果，尺寸与输入一致（上采样开启时恢复原尺寸）；失败时报错且不发布。
- 当前验证：未执行。2026-12-06 运行 `uv run pytest tests/backend/test_siril_star_separation.py`（与 8 个用例文件合并）得 41 passed / 10 skipped；本机无 StarNet，替身只覆盖命令构造与进程树，不覆盖真实引擎。
- 未覆盖项：真实分离质量、失败/取消的发布抑制、宿主环境变量缺失时的错误文案。
- 变体场景：前置 一个可读序列文件夹；操作 执行序列星点分离；预期 逐帧产出结果；中途取消时停止并保留已完成帧的状态说明，不发布未完成帧。当前验证：未执行，原因同上。
- 变体未覆盖项：序列进度与取消可观察行为。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-29_STARNET星点分离真实引擎/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一场景并建档。
- 相关实现与测试：`extension/siril/nodes/star_separation.py`、`extension/siril/process_tree.py`；`tests/backend/test_siril_star_separation.py`、`tests/backend/test_siril_process_tree.py`。

## 关键变化

- 2026-12-06：从历史归档 Feature 中拆出 StarNet 场景独立建档；命令面与进程管理有替身用例，真实引擎链路完全未验证。
