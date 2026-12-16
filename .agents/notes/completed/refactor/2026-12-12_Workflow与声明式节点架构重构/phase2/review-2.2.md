# Step 2.2 · 独立代码审查

2026-12-14，用户确认 [Step 2.2](step-2.2.md) 验收通过。以本地 main 的 `7a8a393229cdd6fda1b431fa52e8190310bcd8e6` 为基线，包含未跟踪的节点和组件源码。下方保留修复前的审查依据和原行号。

## 修复与复测

两轮累计修复 11 项，P1-06 接受降采样限制，P1-02 留给 Step 2.3。以下是隔离演示结果，未执行全量回归或修复后的真实界面验收。

| 编号 | 处置与证据 |
| --- | --- |
| P1-01 | 绑定本次图快照，浏览器发送递增序号。并发系数 2、3 时旧请求取消，新图匹配串行 3 的 PNG。迟到序号不能回写旧图 |
| P1-03、P2-04 | 图像失败保留清单、帧号和已知原因。坏首帧后可取第二帧。空点集提示、尺寸差异、浏览器显示原因和请求号通过隔离检查 |
| P1-04 | 规划与计算线程退出前保持租约。模拟慢计算断连，单读者退出后作用域清零，双读者中另一方仍能收到图片 |
| P1-05 | 整组消费前沿逐帧链核对原始尺寸。32×24 和 33×24 经批量裁剪、乘法后求均值时拒绝整个请求，单帧仍可查看 |
| P1-07 | 点击已有点只选中，拖动按相对位移提交。Chromium 验证点击、拖动一次提交和 Esc 取消 |
| P2-01 | 单图请求不再携带上次选帧标识，折叠重开验证通过。序列保留按身份选帧 |
| P2-03 | 以各输入端口最大单帧字节数之和估算输出。16×12 三路 FITS 预留 23040 字节，包含文件和头部余量。任意扩图算法仍属估算 |
| P2-06 | 聚合结果与单一输入可并排查看，异通道使用独立曲线，禁用滑动对照。直接单图与均值图两种 RGB 输入均返回双图 |
| P1-06 | 接受缩略预览误差。示例在 1/2 下连续裁剪宽 3 列、直接裁剪宽 1 列。切到全局原图倍率后两者逐像素一致，正确取到第 2、3 列（从 0 计） |
| P2-02 | uint16 输入二值结果 FITS 仍为 0/1，未拉伸 PNG 为 0/255。keep 继承 0–65535。双输出同版像素 -1、0、1 用两个量程分别显示为 0/128/255 和 0/0/255。三种拉伸模式共享计算，正式输出与下游像素核对通过 |
| P2-05 | 隔离 aiohttp 调用旧接口，带 TestAdd 缓存定位返回 404 PREVIEW_NOT_FOUND，FileSource 仍返回 200 和可解码 PNG。旧消费者清零后再删路由 |
| 后续 | P1-02 随 Step 2.3 处理 |

GPT-6.3 Astra（xhigh）独立静态审查发现 5 项 P1 和 5 项 P2。主 Agent 复核并补充 P1-06、P1-07、P2-06。合计 P0 为 0，P1 为 7，P2 为 6。实测指主 Agent 的隔离探针或只读接口核对，不代表浏览器端到端复测。侧栏开库已排入 [Step 2.4](step-2.4.md)，未重复计入。此前暂缓的目录新增帧和测试样例 WCS 不在本轮内。

## P1 · 影响主要流程或结果正确性

### P1-01 · 同一标签交错取图，两次成功回执可能返回同一张错误版本

- 新增，隔离复现。`src/astrophoto/workflow/preview/routes.py:223–245` 先更新共享图再调度 render。`service.py:123–134,141–156,166–172` 规划时才读当前图。请求自身的快照在此之前已可被覆盖。
- 对同一节点分别请求乘数 2、3，关闭显示拉伸。串行 PNG 可区分。并发调用同一路由处理函数时，两次成功回执的版本号相同，像素均对应 3。一个用户快速调参就可能触发。
- 建议提交时绑定计算快照，规划和发布沿用同一份。过期请求可取消，不可冒领新图。测试覆盖请求先后顺序与回包顺序相反，无需引入多实例机制。

### P1-02 · FolderSource 连线丢失目录值

- 新增，实测。读取 8188 的组件和 object_info 元数据，再用模拟连线调用真实 `src/frontend/src/node_components/preview/graph.ts:25–26`。输出端口为 folder_path，控件名为 source，生成的 TestAverage 快照为 `{"type":"TestAverage","inputs":{}}`。后端 `src/astrophoto/workflow/preview/compute.py:131–135` 缺少目录。
- 影响 FolderSource → Average、批量乘法等。此前直接传入目录的 Python 演示绕过了这段代码。复用 `src/frontend/src/host/runFileNode.ts:11` 的 sourceWidget 或显式区分输入控件和输出槽。实测本地路径及素材库 UUID 两条连线。2.3 的迁移另计。

### P1-03 · 坏帧会让用户无法选择同一序列的正常帧

- 新增，后端复现，前端静态核验。`src/astrophoto/workflow/preview/service.py:141–157` 已列帧，解码失败却抛出 FITS_INVALID，实测没有帧清单。`src/frontend/src/node_components/preview/DeclaredPreview.tsx:118–122,202–213,234–240` 清空 data 后翻页和选帧一起消失，刷新又定位坏帧。
- 保留按来源区分的候选列表，首帧就坏时也须提供其他帧入口。维持所选帧的错误提示，不自动改选。验证首帧、居中帧损坏后可主动切至好帧。

### P1-04 · 浏览器取消请求时存储租约可能早于工作线程释放

- 新入口暴露已有取消风险。`src/astrophoto/workflow/preview/routes.py:245–255`、`service.py:172–187` 取消异步等待后，`src/astrophoto/api/dispatch.py:407–411` 的存储租约结束，工作线程可能仍在执行。用受控等待模拟慢处理和断连，处理函数返回 OPERATION_CANCELLED 时仍有 1 个作用域在用，线程退出后为 0。
- `src/astrophoto/storage/node_results.py:332–336` 在此窗口关闭可报 STORAGE_BUSY。未对实际数据根执行重置。最后一个读者结束时发出停止信号，确保线程退出前仍有有效租约。验证单读者断连与两个读者取消其中一个。

### P1-05 · 整组预览与正式批处理的尺寸约束不一致

- 新增，隔离复现。32 × 24 与 33 × 24 输入 → 相同 12 × 12 的 Batch Crop → Average。1/2 预览返回 6 × 6，正式 Crop 在首帧前拒绝，报 INVALID_REQUEST。
- `src/astrophoto/workflow/execution/batch.py:48–57` 检查原尺寸，`src/astrophoto/workflow/preview/service.py:398–439`、`compute.py:214–216` 对整组逐张调用，跳过批级检查。整组依赖应沿用同一检查，保留单帧按需预览。覆盖仅差一列、默认 False、开启 True 和 skip。

### P1-06 · 连续裁剪丢失上游取整带来的偏移

**用户接受已知限制。** 需要精确核对时使用全局 1/1 倍率。放大已缩小的 PNG 无法还原边界。下述映射建议不纳入本期，见[职责边界](step-2.2.md#查看局部与改变图像)。

- 新增，隔离复现。宽 32，倍率 1/2。先裁 X=1、宽 4，再裁局部 X=1、宽 2。正式选区等价于直接裁 X=2、宽 2。两次预览实际宽 3 列，直接裁剪为 1 列。下游可能看到范围外像素。
- `src/astrophoto/workflow/preview/service.py:431,443–449` 只传递原尺寸和预览尺寸，`compute.py:189–204` 再按尺寸比例推算。应保留从原始坐标到实际采样网格的偏移和缩放。用带列序号的像素核对两条等价链及下游采样点，保留 Q15.2 向外取整。

### P1-07 · 点击已存在的采样点可能悄悄改写坐标

- 新增，静态核验。`src/frontend/src/node_components/selectors.tsx:39–55,78,112–116,127–128` 按下已有点时将指针坐标写入草稿，松开无条件提交。6000 像素宽的图上命中半径为 100 个原图像素，点击圆边仅想选中也可能移动采样位置。整批共享的点集随之改变。
- 区分选中与拖动，记录点击时相对点中心的偏移。验证点击圆边不写参数，拖动只写一次，Esc 不写回，节点与大图行为一致。

## P2 · 局部功能和诊断

| 编号 | 触发条件、证据与影响 | 修复与验证建议 |
| --- | --- | --- |
| P2-01 | 新增，静态。`src/frontend/src/node_components/preview/DeclaredPreview.tsx:104,115,155–168,194–202` 折叠时清空 data 却保留 frame。折叠期间更换单图，重开仍带旧帧 ID，服务返回缺帧 | 单图按新来源解析，序列才保留选帧。验证 A 文件换 B 文件及多通道同帧切换 |
| P2-02 | 新增，实测。`src/astrophoto_software/test/nodes/threshold.py:17–19` 输出 0/1，`src/astrophoto/workflow/preview/service.py:433–434,468` 继承 uint16 显示除数。恒值 1 输入的二值 FITS 为 1，未拉伸 PNG 为 0 | 允许输出定义显示量程，二值结果按 0/1 显示，保留原值模式沿用原量程 |
| P2-03 | 既有预算估算在新增 RGB 合成上暴露，静态。`service.py:432,440–442` 按最大单输入乘端口数预留。`src/astrophoto_software/test/nodes/merge_rgb.py:18–28` 的一个输出有三个平面。4096² float32 单色输入约 64 MiB，RGB 输出约 192 MiB | 将实际输出通道数纳入写前预算。用介于两者之间的剩余额度验证写前拒绝，保留既有版本 |
| P2-04 | 新增，静态。`DeclaredPreview.tsx:118–122,150–152` 展示 error.message，`src/frontend/src/api/client.ts:3–27` 将错误码作为 message。空点集、RGB 尺寸错误等具体原因可能只剩通用码 | 传递可展示的结构化原因、实际尺寸、阶段和请求编号，在节点及大图验证。避免直接外露内部堆栈 |
| P2-05 | 新增，静态。`src/astrophoto/host/extension.py:73–76` 将全部声明放入 previews。旧 `src/astrophoto/workflow/preview/routes.py:125–134` 仍无默认值地 next 查找 ASTRO_FILE_SOURCE。传入普通声明节点可抛 StopIteration 并产生 500 | 无来源时走 PREVIEW_NOT_FOUND。保留真实文件源成功用例，补普通声明节点反例 |
| P2-06 | 新增，隔离复现。`compute.py:175` 将聚合帧统一记为 group。`service.py:149–156` 仅凭 ID 相同配对。把 Average 输出接入 Merge RGB 的三个端口，比较 red 与结果时，单通道曲线传给三通道，`display.py:139` 报 FITS_INVALID | 比较前验证空间对应与通道兼容性。不能比较时保留正常单图，说明原因。覆盖聚合输入与 RGB 输出，不能误报源文件损坏 |

表中未写目录的 Python 文件位于 `src/astrophoto/workflow/preview/`，DeclaredPreview.tsx 位于 `src/frontend/src/node_components/preview/`。

## 回归覆盖与边界

- `tests/integration/test_status_api.py:61–64` 仍读取旧 FileSource 的 port、source_slot、cached。新 declared 模式已改变响应。应在 Closure 改为核对 definition、来源与默认项，同时保留开库前查询和注册次数断言。此为静态确认的测试失配，未计入产品问题。
- 临时探针调用真实 graphInputs、路由处理函数与独立临时库，未修改业务源码、未操作真实界面、未重跑全量套件。修复前建议先固定上述复现场景。用户验收与代码问题的处置分别记录。
