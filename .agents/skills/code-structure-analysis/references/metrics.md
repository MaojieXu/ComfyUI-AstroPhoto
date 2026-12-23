# 统计口径

## 规则与分类

- [rules.json](../scripts/rules.json) 是数值唯一来源。files 和 functions 三列依次为建议下限、建议上限、常规最大值。其余双列为建议上限和常规最大值。严格超过才升级，建议下限只作参照。L2 超限、L1 评估、L0 缺少职责说明，等级与业务缺陷优先级无关。
- [roles.py](../scripts/roles.py) 先识别测试、探针和纯导出，再区分节点、声明、注册、软件适配、流程、页面和前端运行时。剩余 Python 和 Web 分别走 business、web。职责是静态推断，人工核对误分类。测试组回调仅作容器，内部用例单独统计。
- 函数按 self_length 评估。Composable 顶层 use、provide 入口及具名子函数超过普通建议数的前端或宿主工厂按容器检查，另查完整跨度。匿名回调独立分析，不占具名子函数名额。Vue 同时看整文件和各分段。short 只筛独立定义少、已解析业务消费者少的小文件，及单次调用项目目标的短函数。零个已知消费者仍须核实动态入口。
- 文件说明识别 Python 模块 Docstring、Web 文件开头的 `/** @file ... */` 或 Vue 的 `<!-- @file ... -->`。类和函数读首行说明。覆盖率分母剔除匿名函数、简单 getter 和可识别的测试用例，含义由人核实。
- Fast 对比起点。行号移动或单改子函数正文不重查父级自身，容器跨度增长单独检查。新增、增长、职责或顶层内容改变、整体替换声明时核对整文件，Vue 只重查有改动的分段。旧快照缺少符号摘要时对变化文件保守全查。基线只看当前结构，排除历史增长。

## 调用树和快照

- 单函数的 total 是本方向以该函数为根的去重跨度，包含自身。共享目标在各分支单独计算，父级合并去重。both 取两侧并集，不追调用者的其他依赖。up 的 sites 仅指已解析的反向边，不能推断反向覆盖率。模块与模板作为零跨度入口。
- doc 只取 Python docstring 或 JSDoc 首行，缺失显示 missing。逻辑块按函数体第一层语句列出，签名、装饰器及间隔不强行分配，多语句共行时不得累加。guard 为末尾直接返回或抛错的条件分支。重复名字仅提示核对输入和时序。
- 部分 pathlib.Path 类型注解、resolve 赋值和正则编译结果用于标准库推断，无法代替运行时类型验证。Python 关键字传入的已定位函数仅作为 Reference only 提示，不能证明实际执行。索引提示可能含常量或类型引用。

- 扫描 Git 跟踪及未忽略的新文件，跳过根 js 构建产物、.artifact、.agents/notes 和符号链接。Markdown、CSS、PowerShell 只记规模。源码 SHA-256 仅用于变更检测。不会读取媒体像素。
- 物理行含空行和注释。有效代码为物理行减空白、识别的纯注释与 Python 文档字符串行。导入行是辅助指标。TS 前导注释、混合行、Vue 模板和样式的有效行数仅为估计。Vue blocks 按标签内容所在行跨度分段，可能共享行。
- start/end 使用原文件 1 起始闭区间。Python 含装饰器，箭头函数从表达式起计。length 为跨度，self_length 扣除子声明独占行，含父级语句的混合行保留。depth 为控制结构嵌套深度，params 排除绑定方法的 self、cls，fanout 只统计不同的已定位项目目标。
- file/project 从选定函数出发，未指定时以文件全部函数为根，模块及模板调用另列。reachable_length 按文件与行号并集计数，外层跨度已含内部定义。definition 仅看词法包含。xN 为静态位置数。cycle 包含自递归，reference 为共享展开。resolved/sites 表示定位到项目函数的位置数和总位置数，分母含外部调用。unresolved 单列，均非运行次数。
- Python 按限定名、相对导入、别名及简单方法定位。TS Compiler 使用前端路径配置和工作树源码，不加载第三方声明。Vue 解析内联脚本及简单模板事件。装饰器、动态分派、重导出、遮蔽、复杂模板及跨语言协议可能漏报或误匹配。CodeGraph 只对单个入口按路径、名称和起始行匹配，最多 100 条提示，不计入静态长度。
- 本地 .artifact/code-structure 保留首次 baseline.json、before.json、latest.json 和 snapshots/时间戳.json。--against 指定对照，默认与上次比较。删除计入净增量，重命名按删增统计。reports/ 下 inventory、changes、fast、ranking 和方向调用树分别更新。fast.json 与 rotation.json 隔离，起点、内容、规则或发现变化时重新核对。
