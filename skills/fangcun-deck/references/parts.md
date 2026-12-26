# 可编辑机构图

在技能目录，用 Python 3.10 或以上版本运行。脚本使用标准库，全部离线生成，输出路径需为新文件。

```bash
python -X utf8 scripts/hand_demo.py hand.pptx
python -X utf8 scripts/audit_pptx.py hand.pptx --expect examples/hand-objects.json
python -X utf8 scripts/hand_demo.py early.pptx --bend 30 --accent 85C8FF --plain
```

第一张把掌板放在缺口环中心，沿腕部牵引线追踪到指尖。第二张切换为单指侧视，虚线保留初始轮廓，琥珀色标出首次接触。两页都是简化的原理示意，侧视图将结构抽象为两段连杆，不能用于推断真实接触力、关节限位或抓取成功率。

- `--bend` 控制第二张远端指节相对水平线的示意角度，整数 30 至 82，默认 82。用不同角度各出一份，复制第二页即可做同机位对照。箭头表示预期方向，长度固定。
- `--accent` 调整亮色路径，使用六位 RGB。换色后请自行检查投影对比度。
- `--plain` 省去外围装饰和第二页弧形刻线。只在选择窗格隐藏「装饰.定位」会保留弧形刻线。
- 移动「机构.远端指节」能整体移动内部护板、关节和导槽。双击组内对象可单独调整。标注和引线是独立对象，移动机构后需重新对齐。检查清单覆盖关键对象，未检测所有遮挡或所有软件中的编辑行为。

## 给自己的机构复用

将下面的脚本放在技能目录下运行。画布横向 1280、纵向 720，坐标从左上角算起，字号用磅。修改两个铰点的位置即可旋转和缩放连杆。每个组合采用不同名称，便于选择窗格定位。

两个铰点必须不同。色值支持六位十六进制和带前导 `#` 的写法。`save` 只接收新文件的路径，已有路径、打开的文件和内存流都会被拒绝。命令行示例依赖 Python 默认的同目录导入方式，启用 `-P` 或 `PYTHONSAFEPATH` 时可能找不到同目录模块。

```python
import sys
sys.path.insert(0, "scripts")
from hand_demo import link, leader
from native_drawing import Canvas, save

page = Canvas()
link(page, "机构.连杆", (260, 510), (890, 210), 90, "47EBE3")
leader(page, "支点", [(96, 355), (180, 355), (260, 510)], "47EBE3")
page.label("标注.支点", "固定支点", 96, 305, 180, 20, "F2FAFF", True)
save([page], "link.pptx")
```

`Canvas` 提供原生多段线、圆、单行文字和可嵌套组合。为文字预留实际宽度。复杂轮廓可用 `path` 传入顶点和填色。已有比赛母版时，只复制需要的图组到母版，核对缩放和字体。示例不读取私人课件，不提取图片，也不生成实测数据。
