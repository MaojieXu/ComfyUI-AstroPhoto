# F09 RC Astro 双来源接入设计

[返回需求](feature.md) · [实施与验收记录](log.md) · 适用于 BXT、SXT、NXT。

## 1. 来源与工作流

用户在选节点时决定由哪个程序处理。同一产品保留两个固定节点类型，软件管理分别启停、检测和配置。独立 CLI 无需 PixInsight 或 Siril。PixInsight 插件无需安装独立 CLI。

| 产品 | PixInsight 节点 ID | RC Astro CLI 节点 ID | 输入 → 输出 |
|---|---|---|---|
| BlurXTerminator | `AstroPhotoPixInsightBlurXTerminator` | `AstroPhotoRcAstroBlurXTerminator` | 线性 `image` → 反卷积后的 `image` |
| StarXTerminator | `AstroPhotoPixInsightStarXTerminator` | `AstroPhotoRcAstroStarXTerminator` | `image` → `starless`、`stars` 固定双输出 |
| NoiseXTerminator | `AstroPhotoPixInsightNoiseXTerminator` | `AstroPhotoRcAstroNoiseXTerminator` | `image` → 降噪后的 `image` |

单图端口均为 `IMAGE_PATH`。批量入口按节点声明由 SDK 生成，逐帧关联输入和输出。两种来源不承诺参数、模型或像素结果等价。仅在原生入口能可靠区分两份结果时开放星点输出，不自行相减补图。

画布按「PixInsight → RC Astro」与「RC Astro」分组。标题带来源，英文全名与缩写用于搜索。MCP 复用节点声明，搜索 BXT 时区分两个候选，由明确的节点 ID 决定执行来源。工作流保存节点 ID、参数和用户明确选择的模型版本。指定版本不可用时提示重选，禁止静默换版本或切换程序。

## 2. 软件管理与安装

复用[软件管理声明](../../../../../src/astrophoto_software/pixinsight/bundle.py)中的程序检测、验证和运行设置回调。页面由声明生成，沿用现有公共控件、提示与任务进度。界面示意中的状态仅为示例。

```text
设置 → 软件管理
  PixInsight → 第三方插件
    StarXTerminator                     待核实
  RC Astro
    未检测到程序      [前往官网下载] [重新检测] [选择程序]

检测成功后
  RC Astro CLI                          版本号
  程序位置                              [选择程序]
  产品与授权
    BlurXTerminator                     已授权
    StarXTerminator                     试用剩余 7 天
    NoiseXTerminator                    未激活
  [管理许可证]                          [下载可用模型]
  计算设备                              自动 ▾
```

- 从[官方安装指南](https://www.rc-astro.com/stand-alone-rc-astro-tools-installation-instructions/)进入账户下载。用户自行安装和升级，项目不托管安装包。未安装时不展示无效的模型和设备选项。
- 优先读取用户指定路径，其次查系统 PATH，最后查官方默认位置。Windows 默认位置为 `C:\Program Files\RC-Astro\CLI\rc-astro.exe`。手动指定无效时提示重选，不能悄悄执行另一份程序。不遍历磁盘或自动使用下载目录。
- Settings 统一保存路径、启用状态和设备偏好。使用 CLI 调用参数传递设备选择，不改其他应用使用的全局偏好。设备列表来自实际发现结果，默认 `auto`，明确指定的设备缺失时提示重选。
- PixInsight 在自己的软件页展示插件状态，沿用后台实例和空闲退出配置。插件文件存在只证明发现文件，需独立核实宿主是否加载、参数、授权、模型和结果。不得使用 CLI 的状态推断插件可用性。

## 3. CLI 发现、授权与模型

以安装目录随附的 `README-DEVS.md` 第 1、10、13 至 17 节为协议依据。实际调用范围见实施记录。

| 触发 | 官方接口 | 项目处理 |
|---|---|---|
| 选择程序、重新检测、授权变更后 | `rc-astro --json` | 核对退出码和 JSON 结构，先读 `schemaVersion`，再取 `cliVersion`、`devices`、`products` |
| 获取某产品的参数 | `rc-astro <product> --json` | 仅允许 `bxt`、`sxt`、`nxt`，无图像输入时读取参数定义 |
| 用户主动管理授权 | `rc-astro license --json` | 处理官方授权事件，激活码只交给官方流程，操作完成后重新发现 |
| 用户下载模型 | `rc-astro download-models --json` | 交给官方工具下载，按任务显示各模型进度和失败原因 |
| 正式处理或试算 | `rc-astro <product> --json <输入文件> -o <输出文件> --depth 32F` | 追加已校验的产品选项、模型及设备参数，逐行读取事件 |

首次发现使用裸 `--json`。确认协议版本至少为 6 后，后续按官方要求附带 `--host AstroPhoto-<项目版本>`，只传产品名和版本。容忍新增字段，缺少关键字段时停用受影响的能力并说明原因。程序验证无需处理样图。

**授权。** 日常读取产品的 `license.valid`，按 `status` 显示永久授权、已激活、试用剩余天数、已过期、未激活、已停用、需联网、已撤销或检查失败。未知状态保留诊断，提示核实。仅当用户主动管理授权时发起实时查询或激活。激活码不写入偏好、数据库、工作流或日志，不经 MCP 传递。

**模型。** `mlVersions` 代表授权允许选择的版本，保留小数版本。默认使用官方默认项，显式选择通过 `--ml-version` 传递。授权列表不能证明模型已经下载。下载或运行期间监听 `modelDownload`，无新下载事件时结合退出码判断，不虚构已下载数量。授权成功但下载失败时保留授权，提示重试下载。模型由 CLI 自行保存，不进入素材库或节点缓存。

## 4. 节点声明与代码归属

采用稳定的 Python 节点声明。开发时依据官方 JSON 确认参数类型、范围、默认值、分组、模式和联动。运行时核对实际支持的能力，禁止根据 CLI 升级自动重写已有工作流。只映射支持的参数与标志，无 `flag` 的界面字段不直接传给命令行。参数标题、说明与调参建议在节点内维护中英文。

| 位置（相对 `src/astrophoto_software/`） | 职责 |
|---|---|
| `registry.py`、`rc_astro/bundle.py`、`rc_astro/registry.py` | 登记独立软件、设置和三个 CLI 节点 |
| `rc_astro/adapter/discovery.py` | 定位程序，读取产品、授权、设备与参数 |
| `rc_astro/adapter/driver.py`、`events.py` | 受管进程、参数白名单、取消、事件解析与退出处理 |
| `rc_astro/adapter/image_exchange.py` | 独立完成 NPY 与临时 Float32 FITS 交换，校验输出 |
| `rc_astro/nodes/`、`pixinsight/nodes/rc_astro/` | 各自维护 `blur_x_terminator.py`、`star_x_terminator.py`、`noise_x_terminator.py`，声明原生参数与调用 |
| `pixinsight/registry.py`、`pixinsight/adapter/` | 显式注册插件，通过受信 PJSR 过程调用并识别结果窗口 |
| `rc_astro/i18n/{en,zh-CN}/bundle.json` | 软件设置和产品状态文案 |

F09 负责两种来源的产品适配。F08 维护 PixInsight 通用宿主执行能力。CLI 直接启动官方程序，不经过 PJSR。两种来源都不接受自由命令或任意脚本。

**交换边界已确认。** Siril 的 FITS 实现保持原样。RC Astro 不导入 Siril Adapter，不抽取 Node SDK 公共 FITS 读写模块。SDK 继续负责已有路径、缓存与节点生命周期。

## 5. 执行、文件与资源

```mermaid
flowchart LR
    A[节点输入 NPY] --> B{已保存的节点来源}
    B -->|CLI| C[临时 Float32 FITS]
    C --> D[RC Astro CLI]
    D --> E[临时 Float32 FITS]
    B -->|PixInsight| F[既有后台实例与原生插件]
    E --> G[核实输出角色和像素结构]
    F --> G
    G --> H[发布节点输出 NPY]
```

- 素材库仍为 Zarr。CLI 在 F01 分配的节点缓存内使用本次请求独占的临时工作目录。输入和输出分开命名，禁止覆盖源文件。处理完成后按归属清理本次临时文件。
- CLI 输入采用主 HDU、灰度或 RGB、Float32，明确写入 `ROWORDER=TOP-DOWN`，输出按实际头读取方向。校验文件位于本次工作目录、可读、尺寸与输入一致、通道及精度符合声明。拒绝将透明通道静默丢弃。
- 官方指南注明超出 [0, 1] 的浮点 FITS 可能触发重缩放。保留并展示数值改变警告，不自行截断、归一化或承诺保留测光尺度。预览使用既有 Uint8 显示链路，不回写处理像素。
- CLI 按任务启动，由 F03 登记进程、内存和临时资源。标准输出按 NDJSON 逐行解析，错误同时检查标准错误和退出码。复用任务栏和预览状态，真实进度缺失时显示当前阶段。
- SXT 开启 `--stars` 时按每个文件的 `saving`、`complete` 事件及 `output` 路径匹配角色，不能按返回顺序猜测。PixInsight 独立识别目标窗口和新增结果。两者均需核对预期结果齐全后再发布。
- 单文件完成事件不代表整个任务完成。CLI 必须成功退出。取消、超时、角色不明、缺少星点图或写入失败时停止发布，保留已有结果，释放本次资源。未确认文件归属时停止删除并报告。重试使用新的工作目录。

## 6. 证据与验收边界

本机已读取 CLI 发现结果及 PixInsight 过程参数。软件页的插件文件检测仅供定位安装情况，不能证明授权或处理成功。

- 分别核实六个入口的名称、来源、版本、参数范围和输入输出约束。仅有一个来源或一项授权时，其他缺项不能阻断可用入口。
- 示例为单张 RGB 图请求去星和星点图。两份结果必须角色明确且尺寸一致。若只收到无星图，整次请求不得替换上一次成功结果。
- 每项分别记录文档依据、程序发现、授权状态、模型状态和实际输出证据。输入输出限制检查不证明算法执行成功。
- 本次仅做输入输出限制检查，不做节点实现、跨节点连接或兼容性测试。实际处理、安装、下载和激活另按授权执行。
