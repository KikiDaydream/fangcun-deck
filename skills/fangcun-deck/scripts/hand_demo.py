"""Build a two-page, editable mechanism example with no external assets."""
import argparse
import colorsys
import math
from pathlib import Path

from native_drawing import Canvas, rgb, save

WHITE = "F2FAFF"
MUTED = "ABC7D9"
EDGE = "477494"
DIM = "1B405C"
DARK = "071628"
CONTACT_COLOR = "FF879A"
PLATE = ("F4FBFF", "A5C3D7", "6B90AA")
STEEL = ("506B83", "233D55", "122438")


def polar(x, y, r, deg):
    a = math.radians(deg)
    return x + r * math.cos(a), y + r * math.sin(a)


def arc(x, y, r, start, end):
    n = max(3, math.ceil(abs(end - start) / 3))
    return [polar(x, y, r, start + (end - start)*i/n) for i in range(n+1)]


def point_map(start, end):
    """Map a link's longitudinal and transverse coordinates onto the canvas."""
    x, y = start
    dx, dy = end[0] - x, end[1] - y
    length = math.hypot(dx, dy)
    if length == 0:
        raise ValueError("连杆的两个铰点不能重合")

    def point(u, v):
        return x + (dx*u - dy*v)/length, y + (dy*u + dx*v)/length

    return length, point


def hinge(c, center, r, accent):
    for name, factor, fill, edge in [
        ("外套", 1, STEEL, "91B0C9"), ("轴承", .79, "0A192A", "081727"),
        ("内圈", .57, STEEL, accent), ("销轴", .27, PLATE, "C8DFEF"),
    ]:
        c.circle(name, *center, r*factor, fill, edge, max(.8, r*.05))
    c.path("轴槽", [polar(*center, r*.19, a) for a in (135, 315)], DARK, max(.8, r*.08))
    if r >= 24:
        for a in range(0, 360, 60):
            c.circle("紧固件", *polar(*center, .88*r, a), .042*r, MUTED)


def link(c, name, start, end, width, accent, tip=False):
    """Joint-to-joint plate with independent shell, tendon, guide and pins."""
    length, p = point_map(start, end)
    w = width / 2
    with c.group(name):
        def plate(label, xy, fill, outline=None, weight=1):
            c.path(label, [p(u, v*w) for u, v in xy], outline, weight, fill)

        shoulder = min(w*.55, length*.17)
        far = length - shoulder
        plate("指节侧壁", [(0, -.52), (shoulder, -1), (far, -1), (length, -.5),
                         (length, .6), (far, 1), (shoulder, 1), (0, .55)], STEEL, EDGE)
        plate("金属护板", [(shoulder*.5, -.6), (shoulder*1.5, -.97), (far, -.97),
                         (length, -.4), (length, .15), (far, .63), (shoulder, .63)],
              PLATE, WHITE, .85)
        plate("侧面倒角", [(shoulder, .63), (far, .63), (length, .15), (far, .91),
                         (shoulder*1.4, .91)], "5A7992")
        plate("腱绳槽", [(shoulder, -.11), (shoulder*1.45, -.49), (far, -.49),
                       (length, -.08), (far, .25), (shoulder*1.15, .25)], DARK, EDGE)
        c.path("牵引线", [p(0, 0), p(shoulder*1.6, -w*.12), p(far, -w*.12), p(length, 0)],
               accent, max(2, width*.06))
        c.path("迎光面", [p(shoulder*1.5, -.84*w), p(far, -.84*w)], WHITE, 1.5)
        for i in range(3):
            mid = length*.45 + i*.095*length
            c.path("防滑纹", [p(mid, w*.7), p(mid+width*.08, w*.95)], DARK, width*.048)
        if tip:
            c.circle("末端软垫", *end, w*.65, STEEL, MUTED, 1)
            c.path("指尖轮廓", arc(*end, w*.45, -85, 62), accent, 2)
        hinge(c, start, .88*w, accent)


def ticks(c, center, radius, a, b, step, color):
    for angle in range(a, b, step):
        size = 13 if angle % (step*5) == 0 else 5
        c.path("弧形刻线", [polar(*center, r, angle) for r in (radius, radius+size)], color, 1.5)


def frame(c, accent, detail, center, radius):
    if not detail:
        return
    x, y = center
    with c.group("装饰.定位"):
        if radius > 200:
            for r in (167, 214, 277):
                c.circle("辅助圆", x, y, r, None, "12314D")
            for a in range(0, 360, 30):
                c.path("分度线", [polar(x, y, r, a) for r in (139, radius-20)], "12314D")
                u, v = polar(x, y, 277, a)
                c.path("十字横", [(u-4, v), (u+4, v)], EDGE)
                c.path("十字纵", [(u, v-4), (u, v+4)], EDGE)
        for i in range(12):
            a = i*30
            c.path("缺口环", arc(x, y, radius, a+1, a+27), DIM, 1.5)
        ticks(c, center, radius-12, 0, 360, 3, "295373")
        for a in (15, 109, 228, 305):
            c.path("轮廓高光", arc(x, y, radius+6, a, a+12), EDGE, 3)
        for sx, sy in [(1, 1), (-1, 1), (1, -1), (-1, -1)]:
            ox, oy = 640-sx*614, 360-sy*335
            c.path("框角", [(ox, oy+24*sy), (ox, oy+9*sy),
                           (ox+9*sx, oy), (ox+55*sx, oy)], EDGE, 1.7)
            c.path("角标", [(ox+12*sx, oy+5*sy), (ox+29*sx, oy+5*sy)], accent, 2.4)
        for x0 in (30, 1249):
            for y0 in range(300, 437, 17):
                c.path("定位栅", [(x0-3, y0), (x0+3, y0)], EDGE, 1.3)


def leader(c, name, points, color):
    c.path("引线." + name, points, color, 1.7)
    c.circle("定位." + name, *points[-1], 6, DARK, color, 1.7)
    c.circle("中心." + name, *points[-1], 2.5, color)


def annotation(c, title, body, x, y, width, align="l"):
    c.label("标注." + title, title, x, y, width, 19, WHITE, True, align)
    c.label("说明." + title, body, x, y+43, width, 14, MUTED, align=align)


def palm(c, accent):
    with c.group("机构.腕部"):
        c.path("腕座", [(551, 517), (727, 517), (746, 607), (721, 671), (566, 671),
                      (542, 608)], EDGE, 2, STEEL)
        for i in range(4):
            y = 601 + i * 16
            c.path("伸缩节", [(551, y), (574, y+6), (713, y+6), (735, y)],
                   "85A7BD" if i == 0 else EDGE, 4)
        for x in (565, 592, 621, 650, 679):
            c.path("腕部传力", [(x, 655), (x, 573)], DARK, 13)
            c.path("腕部腱绳", [(x, 655), (x, 573)], accent, 3)
    with c.group("机构.掌板"):
        c.path("掌部外壳", [(473, 354), (498, 311), (707, 295), (794, 332),
                         (795, 460), (737, 565), (704, 589), (564, 589),
                         (489, 500)], "8DADCA", 2, STEEL)
        for poly in [
            [(473, 357), (493, 333), (532, 384), (546, 527), (500, 492)],
            [(730, 389), (792, 345), (788, 456), (742, 537), (707, 534)],
            [(547, 542), (727, 542), (699, 578), (576, 578)],
        ]:
            c.path("掌缘护板", poly, WHITE, 1, PLATE)
        c.path("透明检修窗", [(536, 355), (727, 354), (714, 459),
                           (685, 527), (579, 527), (546, 465)], EDGE, 2, DARK)
        thumb = [(512, 481), (565, 516), (565, 569)]
        c.path("拇指导槽", thumb, DARK, 12)
        c.path("拇指腱绳", thumb, accent, 3)
        hinge(c, (565, 516), 10, accent)
        for i, (x, y) in enumerate([(514, 338), (599, 317), (683, 322), (759, 350)]):
            dest = 592 + i*29
            pts = [(x, y), (x, 369), (dest, 460), (dest, 535)]
            c.path("导槽", pts, "365873", 13)
            c.path("牵引束", pts, accent, 3)
            hinge(c, (dest, 460), 12, accent)
            c.circle("导向孔", dest, 510, 5, DIM, MUTED)
        for x, y in [(510, 416), (757, 441), (585, 557), (687, 557)]:
            hinge(c, (x, y), 10, MUTED)


def overview(accent, detail):
    c = Canvas()
    frame(c, accent, detail, (633, 356), 308)
    c.label("Title", "腱绳驱动灵巧手", 56, 38, 413, 35, WHITE, True)
    c.label("视图", "掌侧结构示意", 58, 115, 240, 15, accent, True)
    c.label("视角", "从腕部沿腱绳追踪到指尖", 871, 61, 348, 16, MUTED, align="r")
    palm(c, accent)
    fingers = [
        ("食指", [(514, 338), (494, 248), (476, 179), (463, 128)], 55),
        ("中指", [(599, 317), (591, 210), (586, 129), (582, 68)], 59),
        ("无名指", [(683, 322), (700, 222), (710, 147), (719, 94)], 55),
        ("小指", [(759, 350), (791, 272), (815, 214), (830, 173)], 46),
        ("拇指", [(512, 481), (431, 421), (379, 355), (348, 305)], 68),
    ]
    for name, pts, width in fingers:
        with c.group("机构." + name):
            parts = ("掌骨", "近节", "末节") if name == "拇指" else ("近节", "中节", "末节")
            for i, part in enumerate(parts):
                link(c, name + part, pts[i], pts[i+1], width*(1-.105*i), accent, tip=i == 2)
    annotation(c, "指节铰链", "相邻指节绕销轴转动", 60, 200, 230)
    leader(c, "铰链", [(61, 242), (301, 242), (404, 179), (477, 179)], accent)
    annotation(c, "拇指", "从掌侧向其余四指合拢", 60, 430, 243)
    leader(c, "拇指", [(61, 472), (305, 472), (357, 422), (426, 422)], accent)
    annotation(c, "指尖软垫", "与物体表面接触", 981, 165, 236)
    leader(c, "软垫", [(1218, 207), (961, 207), (904, 173), (830, 173)], accent)
    annotation(c, "掌内导向", "让各条腱绳分开走线", 960, 350, 252)
    leader(c, "掌板", [(1218, 392), (917, 392), (836, 464), (679, 464)], accent)
    annotation(c, "腕部牵引", "收紧腱绳，带动手指弯曲", 936, 541, 285)
    leader(c, "腕座", [(1218, 583), (899, 583), (830, 630), (677, 630)], accent)
    return c



def contact(accent, detail, bend=82):
    c = Canvas()
    pivot = (818, 305)
    frame(c, accent, detail, (636, 515), 173)
    c.label("Title", "近端接触后，指尖还能继续弯曲吗？", 62, 41, 916, 32, WHITE, True)
    c.label("视图", "单指侧视示意", 1005, 54, 208, 16, accent, True, "r")
    with c.group("机构.测试物"):
        c.circle("截面", 636, 515, 157, ("29435C", "122B41", "0A1C30"), EDGE, 2)
        for radius in (145, 103):
            c.circle("截面轮廓", 636, 515, radius, None, "385772", 1)
        for a in range(0, 360, 5):
            c.path("截面剖线", [polar(636, 515, r, a+d) for r, d in ((121, 0), (144, 5))],
                   "385772", 1.2)
        c.label("标注.物体", "圆柱截面", 530, 492, 212, 18, MUTED, True, "ctr")
    with c.group("机构.牵引端"):
        c.path("致动器", [(94, 267), (110, 250), (276, 250), (308, 279),
                       (308, 331), (276, 360), (110, 360), (94, 343)], EDGE, 2, STEEL)
        for i in range(7):
            x = 116 + i*19
            c.path("电机散热槽", [(x, 261), (x, 349)], DARK, 9)
        c.path("腱绳", [(111, 305), (350, 305)], accent, 5)
        c.path("牵引方向", [(93, 305), (121, 291), (121, 319)], None, fill=accent)
    with c.group("轨迹.初始轮廓"):
        for y in (259, 351):
            for x in range(844, 1088, 26):
                c.path("初始虚线", [(x, y), (x+14, y)], EDGE, 2)
        c.path("初始指腹", arc(1091, 305, 46, -90, 90), EDGE, 2)
    with c.group("轨迹.预期转动"):
        c.path("转动弧", arc(*pivot, 316, 9, 69), accent, 3.5)
        c.path("弧线箭头", [polar(*pivot, r, a) for r, a in [(316, 73), (306, 68), (326, 68)]],
               None, fill=accent)
        if detail:
            ticks(c, pivot, 326, 10, 69, 2, EDGE)
    link(c, "机构.近端指节", (319, 305), pivot, 106, accent)
    link(c, "机构.远端指节", pivot, polar(*pivot, 273, bend), 92, accent, True)
    with c.group("约束.首次接触"):
        c.path("接触区", arc(636, 515, 157, 252, 288), CONTACT_COLOR, 5)
        c.circle("首次接触", 636, 358, 11, DARK, CONTACT_COLOR, 3)
        c.circle("触点", 636, 358, 5, CONTACT_COLOR)
    annotation(c, "近端指节", "接触物体后，转动受限", 179, 132, 304)
    leader(c, "近端", [(180, 174), (424, 174), (497, 253)], accent)
    annotation(c, "远端指节", "虚线表示初始位置", 940, 130, 275)
    leader(c, "初始", [(941, 172), (1155, 172), (1155, 236), (1101, 260)], accent)
    c.label("标注.接触点", "首次接触点", 109, 432, 183, 19, CONTACT_COLOR, True)
    c.path("引线.接触", [(110, 475), (342, 475), (440, 389), (584, 389), (626, 364)], CONTACT_COLOR, 1.7)
    c.label("说明.观测", "固定机位，逐帧对比指尖位置。", 82, 575, 370, 16, WHITE)
    c.label("说明.边界", "抓持稳定性还需单独测试。", 82, 616, 350, 15, MUTED)
    c.label("标注.动作", "预期包覆方向", 1000, 612, 228, 18, accent, True)
    leader(c, "动作", [(1195, 608), (1053, 608), polar(*pivot, 316, 54)], accent)
    return c


def main():
    parser = argparse.ArgumentParser(description="生成可编辑的灵巧手原理示例，保留已有文件")
    parser.add_argument("output", type=Path)
    parser.add_argument("--plain", action="store_true", help="省去外围刻线和定位框")
    parser.add_argument("--bend", type=int, default=82, help="远端示意角度，30 至 82 度")
    parser.add_argument("--accent", default="47EBE3", help="科创主路径颜色，六位 RGB 十六进制，避开金色")
    args = parser.parse_args()
    if not 30 <= args.bend <= 82:
        parser.error("--bend 限 30 至 82 的整数")
    try:
        color = rgb(args.accent)
    except ValueError as exc:
        parser.error(f"--accent {exc}")
    # This example is an engineering deck. Keep the general drawing utilities neutral.
    h, s, v = colorsys.rgb_to_hsv(*(ch / 255 for ch in bytes.fromhex(color)))
    if 31 <= h * 360 <= 53 and s >= 0.20 and v >= 0.45:
        parser.error("科创示例不使用金色或近金色，建议使用冷青 47EBE3 或浅蓝 85C8FF")
    if args.output.suffix.lower() != ".pptx":
        parser.error("输出文件名需以 .pptx 结尾")
    try:
        save([overview(color, not args.plain), contact(color, not args.plain, args.bend)], args.output)
    except FileExistsError:
        parser.error("文件已存在，请选择新文件名")
    except OSError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
