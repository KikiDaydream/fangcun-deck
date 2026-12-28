"""Small DrawingML drawing surface for reusable competition diagrams.

Units are pixels on a 1280 by 720 canvas. Groups keep the same local coordinate
system as their children, so that PowerPoint can resize them without flattening.
"""
from contextlib import contextmanager
import math
from pathlib import Path
import re
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZipFile, ZIP_DEFLATED

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"'
EMPTY = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'


def emu(value):
    return round(9525 * value)


def rgb(color):
    if not isinstance(color, str) or not re.fullmatch(r"#?[0-9A-Fa-f]{6}", color):
        raise ValueError("需为六位 RGB 十六进制色值，可带前导 #")
    return color.removeprefix("#").upper()


def paint(color):
    if color is None:
        return "<a:noFill/>"
    if isinstance(color, str):
        return f'<a:solidFill><a:srgbClr val="{rgb(color)}"/></a:solidFill>'
    if len(color) < 2:
        raise ValueError("渐变需要至少两个色值")
    stops = "".join(f'<a:gs pos="{round(i*100000/(len(color)-1))}">'
                    f'<a:srgbClr val="{rgb(c)}"/></a:gs>' for i, c in enumerate(color))
    return (f'<a:gradFill><a:gsLst>{stops}</a:gsLst>'
            '<a:lin ang="5400000" scaled="1"/></a:gradFill>')


def xfrm(bounds, group=False):
    l, t, r, b = bounds
    off = f'x="{emu(l)}" y="{emu(t)}"'
    ext = f'cx="{max(1, emu(r-l))}" cy="{max(1, emu(b-t))}"'
    child = f'<a:chOff {off}/><a:chExt {ext}/>' if group else ""
    return f'<a:xfrm><a:off {off}/><a:ext {ext}/>{child}</a:xfrm>'


class Canvas:
    def __init__(self, background="061527"):
        self.background = background
        self.items = []
        self.next_id = 2

    def _id(self, name):
        key = self.next_id
        self.next_id += 1
        return f'<p:cNvPr id="{key}" name={quoteattr(name)}/>'

    @contextmanager
    def group(self, name):
        parent, self.items = self.items, []
        try:
            yield
            children = self.items
        finally:
            self.items = parent
        if children:
            x, y, r, b = zip(*(box for box, _ in children))
            bounds = (min(x), min(y), max(r), max(b))
            body = "".join(xml for _, xml in children)
            self.items.append((bounds, f'<p:grpSp><p:nvGrpSpPr>{self._id(name)}'
                               f'<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
                               f'{xfrm(bounds, True)}</p:grpSpPr>{body}</p:grpSp>'))

    def _shape(self, name, box, geometry, fill, stroke, width, text=""):
        kind = ' txBox="1"' if text else ""
        line = f'<a:ln w="{emu(width)}" cap="rnd">{paint(stroke)}<a:round/></a:ln>'
        xml = (f'<p:sp><p:nvSpPr>{self._id(name)}<p:cNvSpPr{kind}/><p:nvPr/></p:nvSpPr>'
               f'<p:spPr>{xfrm(box)}{geometry}{paint(fill)}{line}</p:spPr>{text}</p:sp>')
        self.items.append((box, xml))

    def circle(self, name, x, y, radius, fill, stroke=None, width=1):
        self._shape(name, (x-radius, y-radius, x+radius, y+radius),
                    '<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>',
                    fill, stroke, width)

    def path(self, name, points, stroke, width=1, fill=None):
        points = list(points)
        xs, ys = zip(*points)
        l, t, r, b = min(xs), min(ys), max(xs), max(ys)
        commands = []
        for i, (x, y) in enumerate(points):
            op = "lnTo" if i else "moveTo"
            commands.append(f'<a:{op}><a:pt x="{emu(x-l)}" y="{emu(y-t)}"/></a:{op}>')
        if fill:
            commands.append("<a:close/>")
        mode = "norm" if fill else "none"
        geom = ('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
                '<a:rect l="l" t="t" r="r" b="b"/><a:pathLst>'
                f'<a:path w="{max(1, emu(r-l))}" h="{max(1, emu(b-t))}" fill="{mode}">'
                + "".join(commands) + '</a:path></a:pathLst></a:custGeom>')
        self._shape(name, (l, t, r, b), geom, fill, stroke, width)

    def label(self, name, text, x, y, width, size, color, bold=False, align="l"):
        """Draw one editable line. The caller reserves its width; size is in pt."""
        height = size * 2.1
        props = (f'<a:rPr lang="zh-CN" sz="{round(size*100)}" b="{int(bold)}">'
                 f'{paint(color)}<a:latin typeface="Microsoft YaHei"/>'
                 '<a:ea typeface="微软雅黑"/></a:rPr>')
        body = ('<p:txBody><a:bodyPr wrap="none" anchor="ctr" lIns="0" tIns="0" '
                'rIns="0" bIns="0"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
                f'<a:p><a:pPr algn="{align}"><a:buNone/></a:pPr><a:r>{props}'
                f'<a:t>{escape(text)}</a:t></a:r></a:p></p:txBody>')
        self._shape(name, (x, y, x+width, y+height),
                    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>', None, None, 0, body)

    def xml(self):
        shapes = "".join(xml for _, xml in self.items)
        return (f'<p:sld {NS}><p:cSld><p:bg><p:bgPr>{paint(self.background)}'
                f'</p:bgPr></p:bg><p:spTree>{EMPTY}{shapes}</p:spTree></p:cSld>'
                '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def theme():
    colors = dict(dk1="081525", lt1="FFFFFF", dk2="142C46", lt2="EDF5FF", accent1="36E5E9",
                  accent2="FF879A", accent3="587FA3", accent4="5B72B0", accent5="999999",
                  accent6="6BAE98", hlink="1581CA", folHlink="7878CC")
    palette = "".join(f'<a:{k}><a:srgbClr val="{c}"/></a:{k}>' for k, c in colors.items())
    fonts = "".join(f'<a:{k}Font><a:latin typeface="Microsoft YaHei"/>'
                    f'<a:ea typeface="微软雅黑"/><a:cs typeface="Arial"/></a:{k}Font>'
                    for k in ("major", "minor"))
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines = "".join(f'<a:ln w="{w}">{fill}</a:ln>' for w in [9525, 19050, 28575])
    effects = "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
    return (f'<a:theme xmlns:a="{A}" name="Fangcun"><a:themeElements>'
            f'<a:clrScheme name="Fangcun">{palette}</a:clrScheme>'
            f'<a:fontScheme name="Fangcun">{fonts}</a:fontScheme>'
            f'<a:fmtScheme name="Fangcun"><a:fillStyleLst>{fill*3}</a:fillStyleLst>'
            f'<a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def relationships(*entries):
    nodes = "".join(f'<Relationship Id="rId{i}" Type="{R}/{kind}" Target="{path}"/>'
                    for i, (kind, path) in enumerate(entries, 1))
    return ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + nodes + "</Relationships>")


def save(slides, output):
    """Create a new presentation at a path. Open streams are not supported."""
    # ZipFile's exclusive mode does not guard data in a caller-provided stream.
    output = Path(output)
    if not slides:
        raise ValueError("需要至少一页")
    ids = "".join(f'<p:sldId id="{255+i}" r:id="rId{i+1}"/>' for i in range(1, len(slides)+1))
    presentation = (f'<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" '
                    f'r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst>'
                    '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>'
                    '</p:presentation>')
    master = (f'<p:sldMaster {NS}><p:cSld><p:spTree>{EMPTY}</p:spTree></p:cSld>'
              '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
              'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
              'accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst>'
              '<p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    layout = (f'<p:sldLayout {NS} type="blank" preserve="1"><p:cSld name="Blank">'
              f'<p:spTree>{EMPTY}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/>'
              '</p:clrMapOvr></p:sldLayout>')
    types = {"presentation.xml": "presentation.main", "slideMasters/slideMaster1.xml": "slideMaster",
             "slideLayouts/slideLayout1.xml": "slideLayout", "theme/theme1.xml": "theme"}
    links = [("slideMaster", "slideMasters/slideMaster1.xml")]
    parts = {
        "_rels/.rels": relationships(("officeDocument", "ppt/presentation.xml")),
        "ppt/presentation.xml": presentation,
        "ppt/slideMasters/slideMaster1.xml": master,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": relationships(
            ("slideLayout", "../slideLayouts/slideLayout1.xml"), ("theme", "../theme/theme1.xml")),
        "ppt/slideLayouts/slideLayout1.xml": layout,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": relationships(
            ("slideMaster", "../slideMasters/slideMaster1.xml")),
        "ppt/theme/theme1.xml": theme(),
    }
    for i, slide in enumerate(slides, 1):
        path = f"slides/slide{i}.xml"
        links.append(("slide", path))
        types[path] = "slide"
        parts["ppt/" + path] = slide.xml()
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = relationships(
            ("slideLayout", "../slideLayouts/slideLayout1.xml"))
    parts["ppt/_rels/presentation.xml.rels"] = relationships(*links)
    overrides = []
    for path, kind in types.items():
        suffix = kind if kind == "theme" else "presentationml." + kind
        overrides.append(f'<Override PartName="/ppt/{path}" '
                         f'ContentType="application/vnd.openxmlformats-officedocument.{suffix}+xml"/>')
    parts["[Content_Types].xml"] = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>' + "".join(overrides) + '</Types>')
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as package:
        for part, body in parts.items():
            package.writestr(part, body.encode("utf-8"))
