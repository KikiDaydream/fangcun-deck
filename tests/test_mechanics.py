import json
from pathlib import Path
import posixpath
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[1] / "skills" / "fangcun-deck"
sys.path.insert(0, str(SKILL / "scripts"))
import audit_pptx
from hand_demo import overview, contact
from native_drawing import Canvas, save, emu


class MechanicsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / "原理 样例.pptx"

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SKILL / "scripts/hand_demo.py"),
                               self.output.name, *args], cwd=self.output.parent,
                              capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)

    def test_editable_contract_and_no_overwrite(self):
        self.cli()
        pages = audit_pptx.inspect(self.output)
        self.assertEqual(len(pages), 2)
        needs = json.loads((SKILL / "examples/hand-objects.json").read_text(encoding="utf-8"))
        self.assertEqual(audit_pptx.check(pages, needs), [])
        for page in pages:
            self.assertEqual(page["counts"]["picture"], 0)
            self.assertIn("装饰.定位", page["objects"])
        before = self.output.read_bytes()
        self.cli(code=2)
        self.assertEqual(before, self.output.read_bytes())

    def test_opc_links_and_unique_shape_ids(self):
        self.cli("--plain", "--accent", "#85C8FF", "--bend", "30")
        with ZipFile(self.output) as archive:
            for part in archive.namelist():
                root = ET.fromstring(archive.read(part))
                if part.endswith(".rels"):
                    for rel in root:
                        folder = posixpath.dirname(posixpath.dirname(part))
                        target = posixpath.normpath(posixpath.join(folder, rel.get("Target")))
                        self.assertIn(target, archive.namelist())
                elif part.startswith("ppt/slides/"):
                    ids = [n.get("id") for n in root.findall(".//{*}cNvPr")]
                    self.assertEqual(len(ids), len(set(ids)))
                    self.assertNotIn("装饰.定位".encode(), archive.read(part))
                    self.assertIn(b"85C8FF", archive.read(part))

    def test_bend_only_moves_the_distal_link(self):
        def parts(angle):
            slide = ET.fromstring(contact("FFFFFF", True, angle).xml())
            return {g.find("*/{*}cNvPr").get("name"): ET.tostring(g)
                    for g in slide.findall("{*}cSld/{*}spTree/{*}grpSp")}
        first, last = parts(30), parts(82)
        self.assertEqual([k for k in first if first[k] != last[k]], ["机构.远端指节"])

    def test_components_fit_canvas_at_both_extremes(self):
        for slide in [overview("FFFFFF", True), contact("FFFFFF", True, 30),
                      contact("FFFFFF", True, 82)]:
            for xfrm in ET.fromstring(slide.xml()).findall(".//{*}xfrm"):
                off, ext = xfrm.find("{*}off"), xfrm.find("{*}ext")
                for axis, limit in [("x", 1280), ("y", 720)]:
                    start = int(off.get(axis))
                    self.assertGreaterEqual(start, 0)
                    self.assertLessEqual(start + int(ext.get("c" + axis)), emu(limit))

    def test_invalid_input_is_not_written(self):
        for bad in [("--accent", "blue"), ("--bend", "83"), ("--bend", "29")]:
            self.cli(*bad, code=2)
            self.assertFalse(self.output.exists())

    def test_reusable_group_and_label_escape_xml(self):
        c = Canvas()
        with c.group('机构 "A"'):
            c.label("标注", "A&B < C", 20, 20, 150, 17, "FFFFFF")
        save([c], self.output)
        with ZipFile(self.output) as package:
            slide = ET.fromstring(package.read("ppt/slides/slide1.xml"))
            self.assertEqual(slide.find(".//{*}t").text, "A&B < C")
            self.assertIn('机构 "A"', [n.get("name") for n in slide.findall(".//{*}cNvPr")])
