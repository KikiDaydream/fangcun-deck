"""Inspect the native objects in an OOXML presentation without changing the file."""
import argparse
import json
import math
import posixpath
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

KINDS = ("text", "shape", "group", "connector", "bound_connector",
         "chart", "table", "picture")
MAX_XML = 32 * 1024 * 1024


def xml(archive, part):
    if archive.getinfo(part).file_size > MAX_XML:
        raise ValueError(f"XML 部件超过 32 MiB，未读取 {part}")
    return ET.fromstring(archive.read(part))


def local(tag):
    return tag.rsplit("}", 1)[-1]


def objects(tree, parents=()):
    for item in tree:
        tag = local(item.tag)
        if tag in {"sp", "pic", "grpSp", "graphicFrame", "cxnSp"}:
            yield item, parents
            if tag == "grpSp":
                yield from objects(item, (item.find("{*}grpSpPr/{*}xfrm"),) + parents)
        elif tag == "AlternateContent":
            # The fallback often repeats the same artwork as a bitmap.
            choice = item.find("{*}Choice")
            if choice is None:
                choice = item.find("{*}Fallback")
            if choice is not None:
                yield from objects(choice, parents)


def rectangle(xf, child=False):
    if xf is None:
        raise ValueError("缺少变换")
    offset = xf.find("{*}chOff" if child else "{*}off")
    size = xf.find("{*}chExt" if child else "{*}ext")
    if offset is None or size is None:
        raise ValueError("缺少偏移或尺寸")
    w, h = int(size.get("cx")), int(size.get("cy"))
    if min(w, h) <= 0:
        raise ValueError("尺寸无效")
    return int(offset.get("x")), int(offset.get("y")), w, h


def transform(points, xf, box):
    """Flip, then rotate clockwise in the slide's downward-positive y axis."""
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    angle = math.radians((int(xf.get("rot", "0")) % 21600000) / 60000)
    c, s = math.cos(angle), math.sin(angle)
    fx, fy = (-1 if xf.get(k) in {"true", "1"} else 1 for k in ("flipH", "flipV"))
    result = []
    for a, b in points:
        u, v = fx * (a - cx), fy * (b - cy)
        result.append((cx + u*c - v*s, cy + u*s + v*c))
    return result


def clip(points, axis, edge, direction):
    """Clip against one half-plane, retaining intersections in polygon order."""
    out = []
    for a, b in zip(points[-1:] + points[:-1], points):
        inside = (b[axis] - edge) * direction >= 0
        if inside != ((a[axis] - edge) * direction >= 0):
            t = (edge - a[axis]) / (b[axis] - a[axis])
            out.append(tuple(x + (y - x) * t for x, y in zip(a, b)))
        if inside:
            out.append(b)
    return out


def picture_fraction(item, width, height, parents=()):
    xf = item.find("{*}spPr/{*}xfrm")
    try:
        x, y, w, h = box = rectangle(xf)
        pts = transform([(x, y), (x+w, y), (x+w, y+h), (x, y+h)], xf, box)
        for group in parents:  # innermost first
            a, b, cw, ch = rectangle(group, child=True)
            x, y, w, h = box = rectangle(group)
            pts = transform([(x + (u-a)*w/cw, y + (v-b)*h/ch) for u, v in pts], group, box)
        if not all(math.isfinite(v) for pt in pts for v in pt):
            return None
        for axis, size in enumerate((width, height)):
            pts = clip(clip(pts, axis, 0, 1), axis, size, -1)
        twice_area = sum(x*v - y*u for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1]))
        ratio = abs(twice_area) / (2 * width * height)
        return min(ratio, 1.0) if math.isfinite(ratio) else None
    except (ValueError, TypeError, ArithmeticError):
        return None


def classify(item, ids):
    tag = local(item.tag)
    kinds = set()
    if tag == "sp":
        if any((t.text or "").strip() for t in item.findall("{*}txBody//{*}t")):
            kinds.add("text")
        nv = item.find("{*}nvSpPr/{*}cNvSpPr")
        box = nv is not None and nv.get("txBox") in {"1", "true"}
        if not box and any(item.find("{*}spPr/{*}"+name) is not None
                           for name in ("prstGeom", "custGeom")):
            kinds.add("shape")
    elif tag == "cxnSp":
        kinds.add("connector")
        ends = [item.find(f"{{*}}nvCxnSpPr/{{*}}cNvCxnSpPr/{{*}}{end}")
                for end in ("stCxn", "endCxn")]
        dest = {end.get("id") for end in ends if end is not None}
        if len(dest) == 2 and dest <= ids:
            kinds.add("bound_connector")
    elif tag == "graphicFrame":
        for name, kind in (("tbl", "table"), ("chart", "chart")):
            if item.find("{*}graphic/{*}graphicData/{*}"+name) is not None:
                kinds.add(kind)
    elif tag == "grpSp":
        kinds.add("group")
    elif tag == "pic":
        kinds.add("picture")
    return kinds


def inspect_slide(slide, number, width, height):
    tree = slide.find("{*}cSld/{*}spTree")
    if tree is None:
        raise ValueError(f"第 {number} 页缺少对象树")
    items = [(item, group, item.find("*/{*}cNvPr")) for item, group in objects(tree)]
    ids = {nv.get("id") for _, _, nv in items if nv is not None and nv.get("id")}
    counts = Counter()
    names = defaultdict(list)
    max_area = 0
    unmeasured = 0
    for item, parents, nv in items:
        kinds = classify(item, ids)
        counts.update(kinds)
        if nv is not None and nv.get("name"):
            names[nv.get("name")].append(sorted(kinds))
        if "picture" in kinds:
            area = picture_fraction(item, width, height, parents)
            if area is None:
                unmeasured += 1
            else:
                max_area = max(max_area, area)
    flags = []
    if max_area >= .9 or math.isclose(max_area, .9, rel_tol=1e-12):
        flags.append("单图覆盖至少九成页面")
    if unmeasured:
        flags.append(f"{unmeasured} 张图片无法估算覆盖面积")
    if not counts["text"] and not counts["chart"] and not counts["table"]:
        flags.append("未发现原生文字、图表或表格")
    if counts["connector"] > counts["bound_connector"]:
        flags.append("存在未确认双端绑定的连接符")
    return {"slide": number, "counts": {k: counts[k] for k in KINDS},
            "largest_picture_fraction": round(max_area, 4),
            "unmeasured_pictures": unmeasured,
            "flags": flags, "objects": dict(names)}


def inspect(path):
    with zipfile.ZipFile(path) as z:
        doc = xml(z, "ppt/presentation.xml")
        size = doc.find("{*}sldSz")
        if size is None:
            raise ValueError("未找到页面尺寸")
        width, height = int(size.get("cx", 0)), int(size.get("cy", 0))
        if width <= 0 or height <= 0:
            raise ValueError("页面尺寸无效")
        rels = xml(z, "ppt/_rels/presentation.xml.rels")
        targets = {r.get("Id"): r.get("Target") for r in rels
                   if r.get("Type", "").endswith("/slide") and r.get("TargetMode") != "External"}
        pages = []
        for n, entry in enumerate(doc.findall("{*}sldIdLst/{*}sldId"), 1):
            ref = next((v for k, v in entry.attrib.items() if k.endswith("}id")), None)
            if ref not in targets:
                raise ValueError(f"第 {n} 页缺少内部关系")
            part = posixpath.normpath(posixpath.join("ppt", targets[ref])).lstrip("/")
            pages.append(inspect_slide(xml(z, part), n, width, height))
        if not pages:
            raise ValueError("文稿没有可检查的幻灯片")
        return pages


def check(pages, requirements):
    if not isinstance(requirements, list) or not requirements:
        raise ValueError("请提供非空的对象清单数组")
    failures = []
    for spec in requirements:
        if not isinstance(spec, dict) or set(spec) != {"slide", "name", "kind"}:
            raise ValueError("每一项需要 slide、name 和 kind")
        n, name, kind = spec["slide"], spec["name"], spec["kind"]
        if type(n) is not int or n < 1 or not isinstance(name, str) or not name.strip() or kind not in KINDS:
            raise ValueError(f"清单项无效 {spec}")
        hits = pages[n-1]["objects"].get(name, []) if n <= len(pages) else []
        if len(hits) != 1 or kind not in hits[0]:
            failures.append(f"第 {n} 页「{name}」应唯一且为 {kind}，找到 {hits}")
    return failures


def main():
    parser = argparse.ArgumentParser(description="只读检查 PPTX 页面中的原生对象")
    parser.add_argument("pptx", type=Path)
    parser.add_argument("--expect", type=Path, help="关键对象清单 JSON")
    parser.add_argument("--json", action="store_true", help="输出逐页明细和对象名称")
    args = parser.parse_args()
    try:
        pages = inspect(args.pptx)
        failures = check(pages, json.loads(args.expect.read_text(encoding="utf-8-sig"))) if args.expect else []
    except (OSError, KeyError, ValueError, TypeError, zipfile.BadZipFile, ET.ParseError, RuntimeError) as err:
        parser.error(str(err))
    summary = {"slides": len(pages), "native_text_pages": sum(p["counts"]["text"] > 0 for p in pages),
               "large_picture_pages": sum("单图覆盖至少九成页面" in p["flags"] for p in pages)}
    if args.json:
        print(json.dumps({"summary": summary, "pages": pages, "failures": failures}, ensure_ascii=False, indent=2))
    else:
        print(f"共 {len(pages)} 页，含原生文字对象 {summary['native_text_pages']} 页，"
              f"单图覆盖至少九成页面 {summary['large_picture_pages']} 页。")
        for page in pages:
            c = page["counts"]
            print(f"第 {page['slide']:>2} 页  文字 {c['text']}  形状 {c['shape']}  "
                  f"组合 {c['group']}  双端绑定 {c['bound_connector']}/{c['connector']}  "
                  f"图表 {c['chart']}  表格 {c['table']}  图片 {c['picture']}  " + "，".join(page["flags"]))
        for message in failures:
            print(message, file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
