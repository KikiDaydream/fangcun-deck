# 方寸 · 科创答辩 | Fangcun Deck

把项目材料整理成评委看得懂、队友改得动的科创答辩 PPT。

## 先试一份能修改的机构图

两页原创灵巧手示意，分别展示整机走线和接触后的预期动作。文字、指节、引线、轨迹和外围装饰可以分开调整。下图是 PowerPoint 导出的预览，生成的 PPTX 保留原生对象。

![掌侧整机与指节定位](docs/hand-overview.png)

![接触后的转动方向和初始轮廓](docs/hand-contact.png)

在仓库根目录运行以下命令，无需安装第三方包。可用 `--bend 30` 切换到较早的姿态，或用 `--plain` 关闭外围装饰。详见[部件复用示例](skills/fangcun-deck/references/parts.md)。

```bash
python -X utf8 skills/fangcun-deck/scripts/hand_demo.py hand.pptx
python -X utf8 skills/fangcun-deck/scripts/audit_pptx.py hand.pptx --expect skills/fangcun-deck/examples/hand-objects.json
```

**第一次试用，先选一个最难解释的部件。** 给出样机照片或结构图、原来的方案、团队改动和一次测试记录。让智能体围绕同一张图，分别讲清原方案遇到了什么问题、改动在哪里、用什么现象或测量来验证。

## 可以这样用

将 [skills/fangcun-deck](skills/fangcun-deck) 整个目录放入支持 `SKILL.md` 的智能体的技能目录。在 Codex 中可使用 `$CODEX_HOME/skills/fangcun-deck`。所在环境需能读写演示文稿，生成能力取决于实际使用的工具。

默认采用[高细节的科创竞赛展板风](skills/fangcun-deck/references/competition-style.md)。可直接指定“更华丽”“降低装饰密度”或“严格沿用赛事模板”。要调整每次调用时的默认行为，编辑 [SKILL.md 中的默认视觉指令](skills/fangcun-deck/SKILL.md#默认视觉指令)。[openai.yaml](skills/fangcun-deck/agents/openai.yaml) 提供界面里的起始提示。

> 用 $fangcun-deck 做两页灵巧手竞赛样稿。第一页面向评委展示整机，第二页放大手指第一次接触物体之后的动作。两页轮廓明显不同，装饰和结构分组，能单独改指节、标注和轨迹。暂时没有实测数据。

> 用 $fangcun-deck 帮我做 5 分钟机器人竞赛答辩。先按评分表指出我们缺什么材料，再做最关键的一页原理图。评委要能看清第一个指节接触后，第二个指节为何还能动作。原型用我给的照片，指节、转轴、箭头、名称都要能单独修改。没有传感器记录的地方只讲观察结果。最后给我一份可编辑对象检查报告。

已有文稿也可以只做诊断。

> 用 $fangcun-deck 对照评分表检查这份答辩 PPT，选出最影响理解的三页。每页写出评委容易误解的地方、保留什么证据、哪些图要重画，以及你建议的标题。先不要改原文件。

## 第一版包含什么

- [计时分镜](skills/fangcun-deck/references/storyboard.md) 根据材料类型、演示预留和各页权重分配讲述时间，为每页提供两种构图，提醒哪些结论仍缺证据。

- [核心流程](skills/fangcun-deck/SKILL.md) 从评委要判断的问题出发，关联主张、原理、证据、讲述时间和备查页。
- [图解规则](skills/fangcun-deck/references/diagrams.md) 覆盖局部放大、机构运动、控制回路、算法对照、数据图和演示时间轴，说明每种图要保留哪些可编辑对象。
- [五分钟灵巧手示例](skills/fangcun-deck/references/robot-hand.md) 展示怎样把视频能观察到的现象和需要数据才能验证的性能分开。
- [检查脚本](skills/fangcun-deck/scripts/audit_pptx.py) 只读扫描本地 PPTX，查找被整页图片覆盖的页面、缺少的原生对象和未确认端点绑定的连接符。只需 Python 3.10 或更高版本，无需上传文稿。

## 检查自己的文稿

在仓库根目录运行以下命令。将路径换成你的文件。

```bash
python skills/fangcun-deck/scripts/audit_pptx.py "答辩.pptx"
python skills/fangcun-deck/scripts/audit_pptx.py "答辩.pptx" --json
```

若某页的背景图很大，文字和技术图仍可能可以修改。若原生形状很多，也可能全是装饰。建议对照[对象清单示例](skills/fangcun-deck/references/diagrams.md#按名称核对关键对象)，把项目里最重要的零件名、连接线和数据图写成自己的验收清单。

```bash
python skills/fangcun-deck/scripts/audit_pptx.py "答辩.pptx" --expect "清单.json"
```

脚本按文稿顺序读取页面，包含隐藏页。它统计幻灯片对象树中的文字、原生几何、组合、连接符、图表、表格和图片，忽略母版及备注。检查不会判断文字是否被遮挡、图表数据源是否可改、图形是否被锁定，也不会替你验证科学结论。对象名称可能包含内部信息，分享 JSON 前请先检查。

单图覆盖率按图片框与页面相交的面积估算。组合内的图片会逐层应用偏移、缩放、翻转和旋转。缺少变换信息的图片单独计入 `unmeasured_pictures`。若该值大于零，`largest_picture_fraction` 只代表能量出的图片。单图统计不合并拼图，不扣除透明像素，也不考虑裁剪蒙版、三维变形和前景遮挡。请结合技术部件清单判断哪些对象值得重画。

## 下一步最值得做的演示

挑一份有权公开的项目材料，把一张原理图做成可复用组件。录一段连续操作，展示改长部件名称、拖动节点后连接线跟随、修改源数据后图表刷新。用同一批材料比较原图和改稿，让没参与项目的同学在十秒内指出创新发生在哪里。

当前组件支持按几何参数生成机构示意。跨软件试改和面向不同项目的自动排版仍需验证。

## 开发验证

```bash
python -B -m unittest discover -s tests -v
```
