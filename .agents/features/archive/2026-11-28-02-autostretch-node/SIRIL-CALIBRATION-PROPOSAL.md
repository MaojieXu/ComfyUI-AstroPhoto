# 校准与坏像素：节点设计草案

@chat1：待用户确认。已读取本机 Siril 1.4.5 CLI 对 `find_cosme`、`find_cosme_cfa`、`seqfind_cosme`、`calibrate`、`calibrate_single`、`fix_xtrans`、`grey_flat` 的 `help`，并对照仓库命令表。帮助没有说明坏像素阈值的上下限；不能据此推断取值范围。

## 校准图像

- 将 `calibrate_single` 和 `calibrate` 设计为一个业务节点。输入端口：文件路径 `IMAGE_PATH` 和文件夹路径 `FOLDER_PATH`，一次使用其中一个；可选偏置、暗场、平场主帧路径，以及偏置常数或表达式（与偏置主帧二选一）。输出端口：文件路径和文件夹路径，分别对应单张与批量结果。
- UI 复用宿主路径端口、字符串和开关控件。主帧未连接时省略对应 CLI 选项。单张调用 `calibrate_single`，批量将目录中的输入组织为 Siril 序列后调用 `calibrate`，用户不需要操作序列；输出写入节点当前缓存，成功替换旧结果，失败保留旧结果。
- Siril 1.4.5 帮助确认提供去马赛克、CFA 平场均衡、暗场优化及 X-Trans 选项；暗场优化需要偏置和暗场主帧，支持自动系数或按曝光计算。`-all` 和单文件 FITS 序列 `-fitseq` 仅出现在批量语法中；文件夹输出下是否暴露仍待决定。建议对有明确用途的选项使用宿主开关或下拉控件，未启用时省略 CLI 选项。
- 既有产品决定为单独坏像素修复节点且不提供坏像素图流程；因此是否暴露校准命令内的 `-cc` 及 `-fix_xtrans` 仍是待确认取舍，不因 CLI 提供这些功能就直接增加界面。

## 坏像素修复

- 保留一个节点：输入文件路径或文件夹路径、普通/CFA 图像类型、暗/亮阈值，输出相应文件或文件夹。用户无需坏像素图。
- 对应 `find_cosme`、`find_cosme_cfa`、`seqfind_cosme`、`seqfind_cosme_cfa`；批量使用 Siril 原生命令。两个阈值是 CLI 必填项，目前 UI 使用 3.0/3.0；3.0 是现有产品值，不等于证明 CLI 默认值。
- 现有代码的 `min=0` 和后端非负校验需要核对 1.4.5 真实契约；此前 `find_hot` 的 -1 结论不自动适用于这四条命令。未经确认不新增限制，也不预先断言移除哪一项校验。
- 处理文件写入统一节点当前结果目录，工作流执行、用户调参和取消的实际范围按节点能力确定；本节点不假定需要 AutoStretch 的实时图像比较界面。

## 修正 X-Trans 伪影与均衡 CFA 平场通道

- 分别保留两个单张业务节点，输入文件路径，输出处理后的文件路径，无额外数值参数。内部加载输入、运行对应 `fix_xtrans` 或 `grey_flat`、保存结果。
- 1.4.5 CLI 帮助将 `fix_xtrans` 和 `grey_flat` 描述为处理当前载入图像；直接查询 `seqfix_xtrans`、`seqgrey_flat` 返回命令不可用。仓库命令表对前者标注 image/sequence/mono，但该标注尚不足以证明存在其他适合目录的原生批量方式；不自行循环单文件命令。
- `fix_xtrans` 的成功状态需要保留当前已知错误日志识别；真实相机适用性仍待验证。

## 共享执行和验证

- 普通工作流执行由 ComfyUI 调度上下游，不额外设计单节点启动按钮；有需求时另行确认交互。出错时向宿主报告，不伪造成功结果。
- 复用 `NodeResultStore` 管理作用域与结果发布；批量转换和必须的工作文件是实现细节。输出节点不修改来源文件。
- 首批验证聚焦 schema/输入选择、CLI 参数拼接、文件/文件夹产物与失败状态；使用替身和合成数据，暂不做真实性能测试或真实宿主预览。用户后续自行查看界面。

## 参考

- 仓库命令表：`extension/siril/command_table.py`。
- 本机 `C:\Program Files\Siril\bin\siril-cli.exe` 1.4.5，在隔离临时目录中通过脚本执行 `help`；仅查询帮助，没有处理真实图像。
- 官方 1.4.4 命令说明：https://siril.readthedocs.io/en/stable/Commands.html 。
- 官方 1.4.5 版本标签：https://gitlab.com/free-astro/siril/-/tags 。
