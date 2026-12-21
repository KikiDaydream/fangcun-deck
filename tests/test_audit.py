import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "fangcun-deck" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_pptx as audit


def page(contents):
    return ET.fromstring(
        '<p:sld xmlns:p="urn:p" xmlns:a="urn:a" xmlns:c="urn:c" xmlns:mc="urn:mc">'
        '<p:cSld><p:spTree>' + contents + '</p:spTree></p:cSld></p:sld>')


def part(number, name):
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{number}" name="{name}"/></p:nvSpPr>'
            '<p:spPr><a:prstGeom prst="rect"/></p:spPr>'
            '<p:txBody><a:p><a:r><a:t>部件</a:t></a:r></a:p></p:txBody></p:sp>')


def wire(target):
    return ('<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="8" name="反馈"/><p:cNvCxnSpPr>'
            f'<a:stCxn id="2" idx="1"/><a:endCxn id="{target}" idx="3"/>'
            '</p:cNvCxnSpPr></p:nvCxnSpPr></p:cxnSp>')


def photo():
    return ('<p:pic><p:nvPicPr><p:cNvPr id="5" name="整页"/></p:nvPicPr>'
            '<p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="160" cy="90"/>'
            '</a:xfrm></p:spPr></p:pic>')


class AuditTests(unittest.TestCase):
    def test_nested_editable_objects_and_binding(self):
        group = ('<p:grpSp><p:nvGrpSpPr><p:cNvPr id="6" name="结构"/></p:nvGrpSpPr>'
                 + part(2, "传感器") + part(3, "执行器") + wire(3) + '</p:grpSp>')
        data = audit.inspect_slide(page(group), 1, 160, 90)
        self.assertEqual(data["counts"]["group"], 1)
        self.assertEqual(data["counts"]["text"], 2)
        self.assertEqual(data["counts"]["shape"], 2)
        self.assertEqual(audit.check([data], [{"slide": 1, "name": "反馈", "kind": "bound_connector"}]), [])

    def test_invalid_endpoints_and_duplicate_names(self):
        for endpoint in (2, 404):
            data = audit.inspect_slide(page(part(2, "图") + part(3, "图") + wire(endpoint)), 1, 160, 90)
            self.assertEqual(data["counts"]["connector"], 1)
            self.assertEqual(data["counts"]["bound_connector"], 0)
            self.assertEqual(len(audit.check([data], [{"slide": 1, "name": "图", "kind": "text"}])), 1)

    def test_placeholder_and_photo_are_not_text(self):
        xml = '<p:sp><p:txBody><a:p/></p:txBody></p:sp>' + photo()
        data = audit.inspect_slide(page(xml), 1, 160, 90)
        self.assertEqual(data["largest_picture_fraction"], 1)
        self.assertEqual(data["counts"]["text"], 0)
        self.assertEqual(data["counts"]["picture"], 1)
        self.assertEqual(audit.inspect_slide(page(photo().replace('x="0"', 'x="80"')), 1, 160, 90)
                         ["largest_picture_fraction"], .5)

    def test_alternate_picture_not_counted_twice(self):
        xml = ('<mc:AlternateContent><mc:Choice>' + part(5, "测点") + '</mc:Choice>'
               '<mc:Fallback>' + photo() + '</mc:Fallback></mc:AlternateContent>')
        data = audit.inspect_slide(page(xml), 1, 160, 90)
        self.assertEqual(data["counts"]["text"], 1)
        self.assertEqual(data["counts"]["picture"], 0)

    def test_chart_and_table(self):
        frame = '<p:graphicFrame><a:graphic><a:graphicData>{}</a:graphicData></a:graphic></p:graphicFrame>'
        data = audit.inspect_slide(page(frame.format('<c:chart/>') + frame.format('<a:tbl/>')), 1, 160, 90)
        self.assertEqual((data["counts"]["chart"], data["counts"]["table"]), (1, 1))

    def test_order_and_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "fixture.zip"
            expected = Path(folder) / "expected.json"
            with zipfile.ZipFile(sample, "w") as z:
                z.writestr("ppt/presentation.xml",
                           '<presentation xmlns:r="urn:r"><sldIdLst><sldId r:id="b"/>'
                           '<sldId r:id="a"/></sldIdLst><sldSz cx="160" cy="90"/></presentation>')
                z.writestr("ppt/_rels/presentation.xml.rels",
                           '<Relationships><Relationship Id="a" Type="test/slide" Target="slides/slide1.xml"/>'
                           '<Relationship Id="b" Type="test/slide" Target="/ppt/slides/slide2.xml"/></Relationships>')
                z.writestr("ppt/slides/slide1.xml", ET.tostring(page(photo())))
                z.writestr("ppt/slides/slide2.xml", ET.tostring(page(part(3, "节点"))))
            original = sample.read_bytes()
            for spec, status in [([{"slide": 1, "name": "节点", "kind": "text"}], 0),
                                 ([{"slide": 2, "name": "节点", "kind": "text"}], 1), ([], 2)]:
                expected.write_text(json.dumps(spec), encoding="utf-8")
                result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "audit_pptx.py"),
                                         str(sample), "--json", "--expect", str(expected)],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
                self.assertEqual(result.returncode, status, result.stderr)
                if status != 2:
                    self.assertEqual(json.loads(result.stdout)["summary"]["native_text_pages"], 1)
            self.assertEqual(original, sample.read_bytes())


if __name__ == "__main__":
    unittest.main()
