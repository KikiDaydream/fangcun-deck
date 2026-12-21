"""Inspect the native objects in an OOXML presentation without changing the file."""
import argparse
import json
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


def objects(tree, nested=False):
    for item in tree:
        tag = local(item.tag)
        if tag in {"sp", "pic", "grpSp", "graphicFrame", "cxnSp"}:
            yield item, nested
            if tag == "grpSp":
                yield from objects(item, True)
        elif tag == "AlternateContent":
            # The fallback often repeats the same artwork as a bitmap.
            choice = item.find("{*}Choice")
            if choice is None:
                choice = item.find("{*}Fallback")
            if choice is not None:
                yield from objects(choice, nested)


def picture_fraction(item, width, height):
    xf = item.find("{*}spPr/{*}xfrm")
    if xf is None or xf.get("rot", "0") != "0":
        return 0
    offset, size = xf.find("{*}off"), xf.find("{*}ext")
    if offset is None or size is None:
        return 0
    x, y = int(offset.get("x")), int(offset.get("y"))
    w, h = int(size.get("cx")), int(size.get("cy"))
    dx = max(0, min(width, x+w) - max(0, x))
    dy = max(0, min(height, y+h) - max(0, y))
    return dx*dy/(width*height)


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
    for item, nested, nv in items:
        kinds = classify(item, ids)
        counts.update(kinds)
        if nv is not None and nv.get("name"):
            names[nv.get("name")].append(sorted(kinds))
        if "picture" in kinds and not nested:
            max_area = max(max_area, picture_fraction(item, width, height))
    flags = []
    if max_area >= .9:
        flags.append("单图覆盖至少九成页面")
    if not counts["text"] and not counts["chart"] and not counts["table"]:
        flags.append("未发现原生文字、图表或表格")
    if counts["connector"] > counts["bound_connector"]:
        flags.append("存在未确认双端绑定的连接符")
    return {"slide": number, "counts": {k: counts[k] for k in KINDS},
            "largest_picture_fraction": round(max_area, 4),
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
