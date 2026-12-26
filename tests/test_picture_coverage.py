import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/fangcun-deck/scripts"))
import audit_pptx as audit


def picture(x=0, y=0, w=160, h=90, rotation=0):
    return (f'<pic><spPr><xfrm rot="{rotation * 60000}"><off x="{x}" y="{y}"/>'
            f'<ext cx="{w}" cy="{h}"/></xfrm></spPr></pic>')


def group(content, attrs="", source=(10, 15, 80, 45), dest=(0, 0, 160, 90)):
    x, y, w, h = dest
    a, b, c, d = source
    return (f'<grpSp><grpSpPr><xfrm {attrs}><off x="{x}" y="{y}"/><ext cx="{w}" cy="{h}"/>'
            f'<chOff x="{a}" y="{b}"/><chExt cx="{c}" cy="{d}"/></xfrm></grpSpPr>'
            f'{content}</grpSp>')


def inspect(content):
    return audit.inspect_slide(ET.fromstring(f"<sld><cSld><spTree>{content}</spTree></cSld></sld>"),
                               1, 160, 90)


class CoverageTest(unittest.TestCase):
    def test_nested_transform_and_alternate(self):
        inner = group(picture(20, 30, 40, 15), source=(20, 30, 40, 15), dest=(10, 15, 80, 45))
        outer = group(f"<AlternateContent><Choice>{inner}</Choice><Fallback>{picture()}</Fallback></AlternateContent>")
        page = inspect(outer)
        self.assertEqual(page["counts"]["picture"], 1)
        self.assertEqual(page["largest_picture_fraction"], 1)
        self.assertIn("单图覆盖至少九成页面", page["flags"])

    def test_quarter_turn_on_picture_and_group(self):
        self.assertEqual(inspect(picture(35, -35, 90, 160, 90))["largest_picture_fraction"], 1)
        turned = group(picture(10, 15, 80, 45), 'rot="5400000"', dest=(35, -35, 90, 160))
        self.assertEqual(inspect(turned)["largest_picture_fraction"], 1)

    def test_clip_after_flip_about_group_center(self):
        # Before flipping, only 20 of 80 pixels are on the slide. After flipping all 80 are.
        for flip, fraction in [("", .125), ('flipH="1"', .5)]:
            art = group(picture(10, 15, 40, 45), flip, dest=(-60, 0, 160, 90))
            self.assertEqual(inspect(art)["largest_picture_fraction"], fraction)

    def test_diamond_is_not_its_bounding_box(self):
        self.assertAlmostEqual(inspect(picture(40, 5, 80, 80, 45))["largest_picture_fraction"],
                               (6400 - 2 * (40 * 2**.5 - 45)**2) / 14400, places=4)

    def test_threshold_and_disjoint_pictures(self):
        for w, flag in [(143, False), (144, True)]:
            self.assertEqual("单图覆盖至少九成页面" in inspect(picture(w=w))["flags"], flag)
        self.assertEqual(inspect(picture(w=80) + picture(80, w=80))["largest_picture_fraction"], .5)
        self.assertEqual(inspect(picture(400, 200))["largest_picture_fraction"], 0)

    def test_unmeasured_is_reported_separately(self):
        broken = group(picture(), source=(0, 0, 0, 90))
        for art in [broken, "<grpSp>" + picture() + "</grpSp>", "<pic/>"]:
            report = inspect(art + picture(w=40))
            self.assertEqual(report["unmeasured_pictures"], 1)
            self.assertEqual(report["largest_picture_fraction"], .25)
            self.assertTrue(any("无法估算" in flag for flag in report["flags"]))
