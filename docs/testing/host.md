# 真实宿主验证

[选择验证范围](../testing.md#选择验证范围) · [操作授权](../../AGENTS.md#沟通与协作) · [执行命令](execution.md#验证命令)

## 实例与数据隔离

跨进程共享数据时，在 `.artifact/tests/integration/` 或 `.artifact/tests/e2e/` 下为本轮创建独立目录。

真实宿主测试启动前，将隔离宿主的 `ASTROPHOTO_DATA_HOME` 指向本轮专用数据根，按脚本要求设置目录名。按启动参数和状态中的实例身份核对实际数据根，禁止清空日常 `dev-home/`。结束时先关闭本轮进程，再清理本轮目录。需要保留的报告与截图按[开发产物管理](../development.md#开发产物管理)写入 `.artifact/reports/`。

- [测试环境](../../tests/conftest.py)隔离开发机 MCP 端口与关闭超时。配置用例自行注入目标值，独立宿主也从子进程环境中清除这两个继承值后再按场景指定端口。
- [根入口测试](../../tests/integration/host/test_entrypoint.py)使用宿主替身加载项目入口，核对前端目录、重复加载、同端口时 HTTP 优先和 Probe 缺席。它不能证明实际 ComfyUI 已加载工作树。

获准后优先复用现有可确认样本和标签，刷新可能影响工作流时另开验证页。按真实区域、角色和业务身份定位，区分同名树行、浮层与弹窗。用相邻行边界、实际宽度和视口余量判断遮挡。能用局部证据回答时停止。无需局部样式重复执行跨端流程。

普通 MCP 监听测试用 [listener.py](../../tests/support/listener.py) 向系统申请候选端口，实际绑定仍需独占。端口冲突场景显式保留套接字。内存协议样本不实际监听。真实宿主由 [environment.py](../../tests/support/host/environment.py) 统一准备隔离目录、端口组与子进程命令，不修改宿主依赖。

8188 和 8765 用于新版日常展示及用户验收。自动化写入、画布、故障注入及 Probe 使用专用宿主与数据根，HTTP 与 MCP 均不得占用开发端口。18188 与 8766 可在空闲时用于隔离验证。不停止开发宿主为测试让路。

- 正式装配排除测试入口时，用 [verify_isolation.py](../../tests/support/host/verify_isolation.py) 的 `production` 模式核对开发根身份、PostgreSQL、两种 HTTP 前缀、MCP 分类与直接及间接调用。该模式发送无正文 PATCH 和无有效写入参数的工具请求，不提交业务修改。ComfyUI 根静态路由可能对未知 PATCH 返回 405，须与随机不存在的路径及 Allow 头对照，不能只认 404。
- 双实例使用同一入口的 `pair` 模式。运行前确认 18188/8766 和 18189/18766 均空闲。按两个独立根、相同记录 ID 核对跨库拒绝、同库重开和最终值。区分受控关闭与原生中断，见[关闭限制](../backend/runtime.md#取消与关闭)。
- [Probe](../../tests/support/probe.py) 的表、HTTP 路由和 MCP 目录只由[测试装配](../../tests/support/host/extension/__init__.py)注入。正式产品不导入测试包。只有前端、宿主事件与数据库共同参与才能证明页面自动刷新。

[宿主测试配置](../../src/frontend/vitest.host.config.mts) 通过 `ASTROPHOTO_JOINT_RUN` 选择用例。未设置时只收集[状态测试](../../src/frontend/tests/e2e/runtimeStatus.spec.ts)，要求显式传入隔离实例参数，预期 MCP 为 `stopped`。设置后只收集 [Probe](../../src/frontend/tests/e2e/probe.spec.ts)，要求本轮监听为 `running`。两者使用不同装配，不在同一窗口串跑。

## 设备宿主验收

[双协议集成](../../tests/integration/runtime/test_equipment.py)使用真实 aiohttp、Streamable HTTP MCP 和临时 PostgreSQL，替换宿主事件接收端。覆盖双向回读、各协议的游标与确认编号、同版本竞争、删除与建组、历史保护标记及回执丢失。它不能验证工作台是否显示了结果。

真实 ComfyUI 验收从仓库根运行 [verify_equipment](../../tests/support/host/verify_equipment.py)。两种模式的证据分别保存在 `.artifact/tests/e2e/equipment-<模式>-<运行编号>/result.json`。

- `uv run --no-sync python -m tests.support.host.verify_equipment isolated` 使用空闲的 18188 和 8766、原宿主解释器和独立数据根。正式服务创建八件设备、建组、调序、验证冲突与删除范围，检查 WebSocket 资源事件。受控关闭后重开同库，比较两端结果、端口及锁释放。
- `uv run --no-sync python -m tests.support.host.verify_equipment production` 核对已运行的 8188 和 8765、实际库身份、能力、业务发现及两端列表一致性。检查 Probe 缺席，不提交有效业务修改。

## 媒体导入宿主验收

可复用的真实宿主验收首次就放入所属测试目录。公共后端宿主验证复用 `tests/support/host/` 的实例与清理机制，避免先维护一次性脚本。合成图像复用 [image_samples.py](../../tests/support/image_samples.py)，预期像素和业务断言由各层测试确定。

[媒体导入宿主验证](../../tests/support/host/verify_media_imports.py)覆盖 FITS 原始样本与 `BLANK`、TIFF float16、调色板 RGB/RGBA、16 位 PNG 多模式与首帧、合成 DNG，并核对预检、任务完成、素材与文件元数据、输出大小、FITS 像素、删除清理及删除前后原件不变。证据写入 `.artifact/tests/e2e/media-imports-<模式>-<运行编号>/result.json`。

- `uv run --no-sync python -m tests.support.host.verify_media_imports isolated` 使用空闲的 18188 和 8766、原宿主解释器和独立数据根，创建专属素材并完成导入、回读与删除；同时检查无效 `.x3f` 被 rawpy 拒绝、`.heic` 仍被阻断。
- `uv run --no-sync python -m tests.support.host.verify_media_imports production` 只读核对已运行的 8188 和 8765、实际库身份、导入能力和媒体能力声明，不提交业务写入。需要验证写入、转换和清理时使用 `isolated`。

## 可选 RAW 相机回归

从 [raw.pixls.us 目录](https://raw.pixls.us/) 选取逐项标注 [CC0](https://creativecommons.org/publicdomain/zero/1.0/) 的下列文件，按链接文字保存到仓库的 `.artifact/tests/raw-cc0/`。样本不入 Git，测试不联网，缺失时按文件跳过。

- 通过临时库实际导入并逐像素对照 rawpy 有效区域的样本包括 [1230.cr2](https://raw.pixls.us/getfile.php/1230/nice/Canon%20-%20EOS%20Digital%20Rebel%20XT%20-%20RAW%20%283:2%29.CR2)、[4659.cr3](https://raw.pixls.us/getfile.php/4659/nice/Canon%20-%20EOS%20R6%20-%203:2.CR3)、[5227.nef](https://raw.pixls.us/getfile.php/5227/nice/Nikon%20-%20D2H%20-%2012bit%2012bit%20compressed%20%28Lossy%20%28type%201%29%29%20%283:2%29.NEF)、[1582.arw](https://raw.pixls.us/getfile.php/1582/nice/Sony%20-%20ILCE-7S%20-%2014bit%2014bit%20compressed%20%283:2%29.ARW)、[2726.raf](https://raw.pixls.us/getfile.php/2726/nice/Fujifilm%20-%20FinePix%20S5000%20-%204:3.RAF)、[7317.dng](https://raw.pixls.us/getfile.php/7317/nice/Blackmagic%20-%20Micro%20Cinema%20Camera%20-%2012bit%20%2816:9%29.dng)、[7795.mrw](https://raw.pixls.us/getfile.php/7795/nice/Minolta%20-%20DiMAGE%205%20-%204:3.MRW)、[2680.erf](https://raw.pixls.us/getfile.php/2680/nice/Epson%20-%20R-D1%20-%2012bit%20%283:2%29.ERF)。
- [1116.x3f](https://raw.pixls.us/getfile.php/1116/nice/Sigma%20-%20DP1%20-%203:2.X3F) 可解包出三通道，预期在复制前拒绝。该反例不代表其他机型或全部 X3F。
- 默认不加载真实素材。仅在明确选择实拍验证时，将 `ASTROPHOTO_RAW_SAMPLES` 设为上述目录的绝对路径，再运行 `uv run --no-sync python -m pytest tests/integration/services/media/test_fits_conversion.py -k camera_raw_import -q -rs`。结束后清除该环境变量。缺失样本单列跳过。

## Probe 双向联调

1. 从仓库根按需执行 `pnpm -C src/frontend exec vite build --config vite.mcp.config.mts`。测试产物写入 `.artifact/tests/e2e/frontend-mcp/`，不覆盖 `js/`。
2. 在独立终端运行 `uv run --no-sync python tests/support/host/verify_lifecycle.py joint`。等本轮 `.artifact/tests/e2e/joint-<id>/ready.json` 生成，核对端口、双身份、初值和资源指纹。不要复用历史运行编号。
3. 在另一终端将 `$env:ASTROPHOTO_JOINT_RUN` 设为本轮目录名，运行 `pnpm -C src/frontend exec vitest run --config vitest.host.config.mts`。该用例会修改专用库，重测写入链路使用新窗口。
4. 核对 MCP 写入后浏览器收到匹配的 WebSocket 事件、自动 GET、页面版本更新且草稿保留。再从页面 PATCH，由 MCP 和 PostgreSQL 回读最终结果。事件帧和写入回执各自不能代替重读。证据保存在本轮目录的 `frontend.json` 和后端操作记录中。
5. 成功或失败均执行 `uv run --no-sync python tests/support/host/joint.py $env:ASTROPHOTO_JOINT_RUN close`，等待启动器退出并核对 `joint.json`、端口和根锁。最后执行 `Remove-Item Env:ASTROPHOTO_JOINT_RUN`，避免下次误选写入套件。
