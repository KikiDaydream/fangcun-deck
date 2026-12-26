import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "fangcun-deck"
sys.path.insert(0, str(SKILL / "scripts"))
import plan_deck


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.brief = json.loads((SKILL / "examples/brief.json").read_text(encoding="utf8"))

    def test_exact_budget_and_input_preservation(self):
        original = json.dumps(self.brief)
        result = plan_deck.plan(self.brief)
        self.assertEqual([p["seconds"] for p in result["pages"]], [27, 52, 26])
        self.assertEqual(json.dumps(self.brief), original)
        self.assertEqual(result, plan_deck.plan(self.brief))

    def test_repeated_tasks_change_silhouette(self):
        for task in plan_deck.LAYOUTS:
            self.brief["pages"] = [dict(self.brief["pages"][0], task=task)] * 8
            pages = plan_deck.plan(self.brief)["pages"]
            for i, p in enumerate(pages):
                self.assertNotIn(p["layout"], [q["layout"] for q in pages[max(0, i-2):i]])
                self.assertNotEqual(p["draw"], p["alternative"])

    def test_sources_required_and_limits_retained(self):
        for evidence in ("视频", "仿真", "实测"):
            page = self.brief["pages"][1]
            page["evidence"] = evidence
            with self.assertRaisesRegex(ValueError, "source"):
                plan_deck.plan(self.brief)
            page["source"] = "样例记录 A"
            out = plan_deck.render(plan_deck.plan(self.brief))
            self.assertIn(plan_deck.LIMITS[evidence], out)
            self.assertIn(page.pop("source"), out)

    def test_invalid_inputs(self):
        for bad in [dict(seconds=True), dict(reserve=118), dict(pages=[]),
                    dict(detail=[]), dict(pages=[None]), dict(typo=3)]:
            with self.assertRaises(ValueError):
                plan_deck.plan({**self.brief, **bad})
        for bad in [dict(weight=0), dict(evidence="新闻"), dict(question=" "),
                    dict(subject="a\nb"), dict(task="")]:
            with self.assertRaises(ValueError):
                plan_deck.plan({**self.brief, "pages": [{**self.brief["pages"][0], **bad}]})

    def test_cli_outside_repo_with_bom(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "材料 甲.json"
            for data, code in [(json.dumps(self.brief), 0), ("{}", 2)]:
                path.write_text(data, encoding="utf-8-sig")
                result = subprocess.run([sys.executable, "-X", "utf8", "-B",
                                         str(SKILL / "scripts/plan_deck.py"), path.name, "--json"],
                                        cwd=folder, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, code, result.stderr)
                if not code:
                    self.assertEqual(json.loads(result.stdout), plan_deck.plan(self.brief))
                else:
                    self.assertFalse(result.stdout)
