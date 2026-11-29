# 前端宿主能力对齐 — TEST

- R2：typecheck、构建、eslint、SirilSettings 浏览器组件回归 7 项通过；其中开关覆盖服务端成功与失败后保值。浏览器通过宿主环境 Playwright 运行，沙箱内找不到浏览器，未将首次失败当作通过。
- 真实隔离宿主 8188（0.46.0 / 1.59.6）：扩展资源 HTTP 200，队列为空；独立浏览器中文暗色截图，模拟 Siril 已连接状态，检查开关 aria-checked、加载完成后尺寸 40×24、轨道颜色和滑块 14px、路径表单及无页面错误。未修改 Siril 配置；这是模拟数据下的真实宿主渲染，不是实机软件验证。截图 .artifact/frontend-preview/siril-switch-review.png、siril-form-review.png。
- 待复测：亮色、中英文、窄尺寸、长路径、开关键盘与焦点、失败/忙碌可视状态、原生参照并排对照。完整视觉验收未完成。

- 追加真实宿主验收：浏览器拦截设置得到英文浅色，700×600 窗口；中文暗色及英文浅色均检查长路径无水平溢出、Space 模拟请求失败后保留原状态并恢复焦点。数据及失败由浏览器拦截模拟；截图 siril-switch-light-en.png、siril-form-light-en.png。宽度为浏览器窗口，侧栏宽度仍需另测；原生参照并排对照、更多忙碌状态尚未完成。

- R3：typecheck、构建通过；Siril 与侧栏浏览器组件回归 13 项通过。真实宿主英文浅色模拟数据下验证 PixInsight switch disabled=true、aria-checked=false，列表截图 siril-switch-light-en.png；中文暗色、窄侧栏和原生参照仍需复核。

- R4：typecheck、build 通过；素材库浏览器组件测试 54 项通过，覆盖跨筛选选择和已添加禁用。真实宿主英文浅色、模拟项目素材：整行点击选择、Space 取消及恢复、焦点保留、已添加 disabled、长名称无横向溢出；选中图标和颜色目视检查，截图 project-picker-light.png。100 项上限、中文暗色、极窄侧栏和宿主原生参照并排对照待验证。

- R4 追加：真实宿主中文暗色模拟数据下，整行、Space、焦点、已添加禁用、长名称和选中图标复核通过（project-picker-dark-zh.png）；用 101 条模拟素材验证选满 100 条后第 101 条禁用、已选项仍可操作。极窄侧栏和运行时原生参照并排仍未验证。

- R5：typecheck、build 通过；素材和直传组件回归 55 项通过。真实宿主模拟存储及测试文件，英文浅色、中文暗色检查并行复选与三位置选中、Space 操作和焦点；截图 import-checkbox-light.png / import-checkbox-dark-zh.png。发现浅色操作区原有深色背景与复选行间距问题，修复后复验。校准主帧、提交中禁用、窄侧栏及运行时原生参照对照尚待验证。

- R5 追加：主操作及取消使用设计系统 Button 后 typecheck、build、55 项素材和直传测试通过；宿主浅色英文、暗色中文截图复核主操作。

- R6：typecheck、build 通过；ScientificNodes / CanvasReview 浏览器组件测试 25 项通过，覆盖数值边界、画布变更与单色禁用。真实宿主临时无输入节点中英文浅/暗截图检查参数控件（inspector-light-en.png、inspector-dark-zh.png）；Space 后焦点保留但值未改变，宿主提示 getCanvas: canvas is null，Classic 与 Nodes 2.0 临时图均出现。此运行场景的交互未通过，需定位宿主画布条件；无真实 Siril 或图像结果，不宣称真实软件验证。

- R6 复测更正：getCanvas 提示的堆栈指向预览脚本画布就绪前的 Escape 宿主快捷键，与参数修改无关。等待 Vue 状态更新后，Classic 和 Nodes 2.0 临时节点均验证 Space 从 true 切换为 false 且保留焦点；前述宿主交互未通过的判断已解除。单色真实图、结果收录与窄屏仍未实测。

- R7：typecheck、build 通过；DrawingApp / serialization 浏览器组件 12 项通过，含真实 Canvas 像素和颜色/笔刷/清除。真实宿主 Classic 临时图：英文浅色、中文暗色 80% 缩放截图（drawing-light-en.png、drawing-dark-zh.png），范围控件有标签、方向键更新 5→6 且焦点保留；Nodes 2.0、极窄节点和真实画布持久化仍需复测。

- R8：typecheck、build 与 ScientificNodes / registration 17 项通过；真实宿主 Classic 模拟素材列表，在英文浅色和中文暗色检查长名截断、选择、路径展示、Escape 焦点恢复；英文临时节点检查手动路径 Enter 更新 Widget 值。截图 source-light-en.png / source-dark-zh.png。文件夹、缺失素材、Nodes 2.0、窄节点和原生选择参照对照待验。

- R8 追加：真实宿主 Nodes 2.0 模拟素材组检查文件夹选择、长名、Escape 焦点恢复与手动路径 Widget 值（source-folder-nodes2.png）；缺失项、极窄节点仍待验。

- R9：typecheck、build 通过；素材/直传/恢复浏览器回归 57 项通过。真实宿主模拟暂停任务，英文浅色和中文暗色检查 Enter 展开、焦点、待处理和失败折叠，长文件名初测溢出，修正后无水平溢出；截图 recovery-light-en.png / recovery-dark-zh.png。模拟数据未实际上传或取消；窄侧栏与宿主原生任务界面对照待验。

- R8 追加：Classic 临时节点用模拟 404 验证不存在的素材仍显示不可用和重新选择提示（source-missing.png）。

- R10：typecheck、build、素材组件浏览器回归 54 项通过，包含校准候选差异与未知；目标宿主实际重定位及校准交互/主题未验证。

- R10 追加：真实宿主模拟离线引用，英文浅色和中文暗色验证重定位输入标签、长路径及无横向溢出（relocate-light-en.png、relocate-dark-zh.png）；未实际改路径，校准动作真实宿主仍待验。

- R11：typecheck、build、设备与侧栏浏览器组件回归 22 项通过。真实宿主英文浅色以无匹配查询检查空状态与重置按钮，点击后输入清空（equipment-search-light.png）；分页、刷新失败状态、中文暗色和窄栏待验。

- R12：typecheck、build、ScientificNodes / CanvasReview 25 项通过；真实宿主 Classic 临时节点 70% 缩放检查工具栏并打开比较面板，Nodes 2.0 亦打开，Space 操作参数开关及焦点通过（node-preview-classic.png）。预览为空且无真实 Siril，主题、窄节点与带图像状态待验。

- R13：typecheck、build、素材/节点/直传浏览器回归 69 项通过；真实宿主英文浅色模拟导入检查文件移除图标、列表与操作区（import-files-light.png）。分页、节点添加、中文暗色与窄栏的宿主实际渲染待验。

- R14：typecheck、build、素材浏览器回归 54 项通过；真实宿主模拟项目素材，英文浅色及中文暗色检查 portal、选中颜色/aria-pressed、Escape 焦点恢复（filter-light.png、filter-dark-zh.png）。未覆盖极窄侧栏与上游同场景并排运行。

- R15：typecheck、build、Siril 节点和设置组件测试 22 项通过。真实宿主 Classic 临时节点 70% 缩放，Enter 展开、焦点与命令用法内容检查通过（node-preview-classic.png）；上屏宿主 getCanvas 提示来自启动时脚本 Escape，非此控件。中文暗色及 Nodes 2.0 待验。

- R16：typecheck、build 通过；存储浏览器组件 30 项通过，覆盖取消、外部点击、部分保存重试、删除和保存中禁止关闭及焦点恢复。真实宿主模拟存储数据，英文浅色和中文暗色检查位置编辑与 Escape 焦点（storage-popover-light.png、storage-popover-dark-zh.png）；420×430 窗口首测顶部裁切，按 Reka 可用高度限高后复测，浮层在视口内且聚焦取消时可滚动到可见位置（storage-popover-narrow.png）。未写入真实存储，真实磁盘迁移未执行。

- R17：typecheck、build、存储和素材浏览器回归 84 项通过；真实宿主英文浅色模拟目录选择，超长目录名面包屑换行且无横向溢出（storage-directory-light.png）。素材来源弹窗、中文暗色和短窗口待验，未进行真实目录选择。

- R18：typecheck、build、比较与科学节点组件回归 25 项通过；真实宿主临时无图像节点，英文浅色与中文暗色观察操作条布局，初始焦点落在关闭按钮，Space 可切参数开关。带真实图像的缩放/擦除、极窄窗口与并排原生参照未覆盖。

- R19：typecheck、build、设备与素材组件浏览器回归 70 项通过；关联组合长名、项目子帧分页的真实宿主渲染与交互尚未执行。

- R18 追加：真实宿主 Classic 临时画布，拦截预览服务返回模拟 PNG 和已对齐元数据，检查比较面板两张图，方向键将擦除位置 50→52 且焦点保留，放大后图像变换为 1.25（inspector-image-light.png）。这是模拟图像/服务，不代表真实 Siril CLI 处理。

- R20：typecheck、build、节点目录和侧栏组件 20 项通过；真实宿主英文浅色只读检查未收藏图标与焦点（node-bookmark-light.png），模拟书签设置检查实心图标和焦点（node-bookmark-filled.png）。未写入实际书签设置，中文暗色、窄栏与宿主原生节点列表并排待验。

- R21：typecheck、build、存储与任务浏览器回归 38 项通过；首次新增 Badge 动态预优化导致 Vitest 重载并中止，补充预优化后复测通过。真实宿主英文浅色模拟在线状态检查文字、圆点和首选徽章（storage-before.png）；离线、完成和中文暗色实际渲染待验。

- R22：typecheck、build、ScientificNodes / CanvasReview 25 项通过；新增 InspectorLayout 浏览器测试覆盖纵向 Home/End/方向键边界。初次测试由于 Vitest 动态依赖优化重载失败，加入预优化后复测通过；窄视口首次误找隐藏横向分隔器，修正为测试可见纵向分隔器。真实宿主模拟图像：横向 73→76、Home 40、End 80、拖动到 75；纵向 50→53；520px 宽下可见竖排、宽→窄→宽恢复 76%，无横向溢出（inspector-resize.png）。真实 Siril 图像尚未执行。

- R8 追加：SourceSync 测试由旧原生 select DOM 断言改为可见组合框名称及 Widget 值；首次复测暴露异步文字不更新，修复后 SourceSync / Library 共 18 项通过。真实宿主模拟已保存素材的异步名称正确显示。首次并行构建因 Windows 文件映射占用失败，待占用释放后重试通过。

- R23：typecheck、build、素材/设备/Siril 浏览器组件 85 项通过，包含折叠后筛选保留；真实宿主模拟数据复测素材筛选 Escape 焦点、恢复列表 Enter 展开与长名、Siril 命令 Enter 展开及焦点。主题与窄栏的全调用点未逐一视觉验收。

- 综合回归：R23 后完整前端浏览器测试 27 文件、240 项通过；typecheck、lint 通过，构建通过。素材来源目录弹窗用模拟目录复核超长面包屑换行且无横向溢出（source-directory-light.png），对齐修正后复测通过。代理检查曾因沙箱浏览器缺失失败，在宿主现有 Playwright 重跑通过。

- R15 追加：真实宿主 Nodes 2.0 中文暗色临时节点，命令用法 Enter 展开且焦点保留（node-preview-dark-zh.png）。

- R19 追加：真实宿主英文浅色模拟设备和关联组合，长组合名换行、入口无横向溢出（equipment-related-light.png）；未执行真实设备写入。

- R24：build 通过；目标宿主模拟数据复查中文暗色筛选浮层、文件来源节点与英文浅色存储浮层、Escape 焦点和选中状态，未发现异常。其余界面、主题组合及宿主自定义主题未逐一视觉复核。

- R25：typecheck、build、存储组件回归 30 项通过（含拖放及方向键重排）；真实宿主模拟存储英文浅色目视检查手柄图标（storage-before.png），未修改真实顺序。

- R26：typecheck、build、科学节点和分隔器组件 16 项通过。初次 Vitest 动态预优化重载失败，补充 Tooltip 预优化后复测通过；真实宿主英文浅色、中文暗色通过键盘聚焦显示相应说明并目视检查 portal 层级（inspector-tooltip-light.png、inspector-tooltip-dark.png），无真实图像依赖。

- R27：typecheck、build、Siril 与素材组件 62 项通过；目标宿主英文浅色检查两个软件图标实际渲染（siril-switch-light-en.png）；素材所属组链接真实宿主、中文暗色待验。

- R10 追加：真实宿主模拟子帧与校准候选，在英文浅色及中文暗色检查选择、未知参数说明与绑定按钮（calibration-light.png、calibration-dark-zh.png），未提交真实绑定。

- R16 追加：真实宿主模拟存储，帮助 Tooltip 以键盘聚焦显示在 Popover 之上；第一次 Escape 关闭提示，第二次关闭位置编辑并恢复触发器焦点。

- 最终前端回归：typecheck、lint、build、构建结构和代理路径检查通过；浏览器测试 28 文件、245 项通过。

- R13/R19/R20/R21/R27 补充：真实宿主临时画布点击节点详情添加后节点数 10→11；模拟项目子帧点击加载更多出现第二页（project-pagination-light.png）；中文暗色模拟长设备组合名称无横向溢出、节点实心书签图标及焦点正常、离线徽章文字与红点可见、软件图标可见。所有模拟数据均未写入真实业务库。

- R28：typecheck、build、错误边界/存储/素材/设备浏览器组件 106 项通过；真实宿主模拟直传错误检查英文浅色与中文暗色的文字、错误码、role=alert/aria-atomic、宿主 toast 与可见重试（error-message-light.png、error-message-dark-zh.png）。真实服务错误及窄侧栏下长结构化详情未覆盖。

- 真实 Siril 补充：2026-11-28 在 Program Files 发现 siril-cli 1.4.5；新启动隔离 8191 实例，确认 data_root 位于 frontend-audit/data，使用生成的 64×64 单色 FITS。首次预览后台清理临时目录时 Windows WinError 32，重试成功；再次真实运行显示前后两图、单色 RGB 联动禁用、目标背景 0.25→0.3 后生成新图、擦除方向键 50→52，浏览器无 pageerror（frontend-audit/real-siril-inspector.png）。这是实际 Siril 预览；首次临时目录占用属后端偶发故障，尚未定位或修复，不能称真实处理全部稳定。测试完成队列为空，已停止本次创建的 8191 实例；8188/8190 未重启。

- R29：typecheck、lint、build 通过；NodeCatalog / SidebarNavigation 浏览器回归 22 项通过，含方向键、详情返回、收藏取消焦点。隔离 8192 真实宿主中文暗色检查分类展开、方向键、详情返回和收藏增删焦点；空队列后关闭隔离实例。真实宿主浅色、英文、窄栏、长名称、实际画布拖放及原生参照对照尚待验证；此前原型拖放验证不等同正式实现验证。
