"""Unit tests for the deterministic 八宅 / 玄空飞星 calculators.

Run:  cd server && python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fengshui_calc as fc  # noqa: E402


def _cell(chart: dict, palace: str) -> dict:
    for c in chart["grid"]:
        if c["palace"] == palace:
            return c
    raise KeyError(palace)


class FeixingChartTest(unittest.TestCase):
    def test_known_patterns(self):
        cases = [
            ("qian", 8, "旺山旺向"),
            ("xun", 8, "旺山旺向"),
            ("chou", 8, "旺山旺向"),
            ("wei", 8, "旺山旺向"),
            ("zi", 8, "双星到向"),
            ("wu", 8, "双星到坐"),
            ("kun", 8, "上山下水"),
            ("gen", 8, "上山下水"),
            ("zi", 9, "双星到坐"),
            ("wu", 9, "双星到向"),
            ("zi", 7, "双星到坐"),
        ]
        for sitting, period, expected in cases:
            with self.subTest(sitting=sitting, period=period):
                chart = fc.feixing_chart(sitting, period)
                self.assertEqual(chart["pattern"], expected)

    def test_eight_yun_zi_shan_wu_xiang(self):
        """八运子山午向：双星到向（山星8、向星8同聚离宫）。"""
        chart = fc.feixing_chart("zi", 8)
        li = _cell(chart, "离")
        self.assertEqual((li["yun"], li["shan"], li["xiang"]), (3, 8, 8))
        self.assertEqual(li["shan_phase"], "当旺")
        self.assertEqual(li["xiang_phase"], "当旺")
        self.assertTrue(li["is_facing"])
        self.assertEqual(chart["flying"]["shan"], {"base": 4, "forward": True})
        self.assertEqual(chart["flying"]["xiang"], {"base": 3, "forward": False})

    def test_nine_yun_zi_shan_wu_xiang(self):
        """九运子山午向：双星到坐（山星9、向星9同聚坎宫）。"""
        chart = fc.feixing_chart("zi", 9)
        kan = _cell(chart, "坎")
        self.assertEqual((kan["yun"], kan["shan"], kan["xiang"]), (5, 9, 9))
        self.assertTrue(kan["is_sitting"])
        self.assertEqual(chart["pattern"], "双星到坐")
        # 五黄入中规则：运盘坎宫为5，以坐山子（阴）逆飞
        self.assertEqual(chart["flying"]["shan"], {"base": 5, "forward": False})

    def test_all_24_by_9_charts_are_valid(self):
        self.assertEqual(len(fc.MOUNTAINS), 24)
        for m in fc.MOUNTAINS:
            for period in range(1, 10):
                chart = fc.feixing_chart(m["code"], period)
                self.assertEqual(len(chart["grid"]), 9)
                self.assertEqual(sorted(c["shan"] for c in chart["grid"]), list(range(1, 10)))
                self.assertEqual(sorted(c["xiang"] for c in chart["grid"]), list(range(1, 10)))
                self.assertEqual(sorted(c["yun"] for c in chart["grid"]), list(range(1, 10)))
                self.assertIn(chart["pattern"], ("旺山旺向", "双星到向", "双星到坐", "上山下水", "其他格局"))
                self.assertEqual(chart["wang"]["star"], period)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            fc.feixing_chart("zi", 10)
        with self.assertRaises(ValueError):
            fc.feixing_chart("nope", 9)
        with self.assertRaises(ValueError):
            fc.feixing_chart("zi", "abc")


class BazhaiChartTest(unittest.TestCase):
    def test_kan_zhai(self):
        """坎宅（坐北朝南）：巽生气、震天医、离延年、坎伏位；坤绝命、兑祸害、艮五鬼、乾六煞。"""
        chart = fc.bazhai_chart("N")
        self.assertEqual(chart["zhai"], "坎")
        self.assertEqual(chart["group"], "东四宅")
        expected = {
            "巽": ("生气", "吉"), "离": ("延年", "吉"), "震": ("天医", "吉"), "坎": ("伏位", "吉"),
            "坤": ("绝命", "凶"), "兑": ("祸害", "凶"), "艮": ("五鬼", "凶"), "乾": ("六煞", "凶"),
        }
        for palace, (star, luck) in expected.items():
            cell = _cell(chart, palace)
            self.assertEqual(cell["star"], star, palace)
            self.assertEqual(cell["luck"], luck, palace)
        self.assertTrue(_cell(chart, "坎")["is_zhai"])

    def test_qian_zhai(self):
        """乾宅（坐西北朝东南）：兑生气、艮天医、坤延年、乾伏位；离绝命、震五鬼、坎六煞、巽祸害。"""
        chart = fc.bazhai_chart("NW")
        self.assertEqual(chart["zhai"], "乾")
        self.assertEqual(chart["group"], "西四宅")
        expected = {
            "兑": "生气", "艮": "天医", "坤": "延年", "乾": "伏位",
            "离": "绝命", "震": "五鬼", "坎": "六煞", "巽": "祸害",
        }
        for palace, star in expected.items():
            self.assertEqual(_cell(chart, palace)["star"], star, palace)

    def test_all_sitting_directions(self):
        for code in fc.BAZHAI_SITTING:
            chart = fc.bazhai_chart(code)
            stars = sorted(c["star"] for c in chart["grid"] if not c.get("is_center"))
            self.assertEqual(stars, sorted(["伏位", "生气", "天医", "延年", "绝命", "五鬼", "六煞", "祸害"]))
            self.assertEqual(len(chart["auspicious"]), 4)
            self.assertEqual(len(chart["inauspicious"]), 4)


class ValidationTest(unittest.TestCase):
    def test_modern(self):
        self.assertIsNone(fc.build_chart("modern", {}))
        self.assertEqual(fc.validate_params("modern", {"sitting": "x"}), {})

    def test_bazhai_requires_sitting(self):
        self.assertEqual(fc.validate_params("bazhai", {"sitting": "N"}), {"sitting": "N"})
        with self.assertRaises(ValueError):
            fc.validate_params("bazhai", {})
        with self.assertRaises(ValueError):
            fc.validate_params("bazhai", {"sitting": "zi"})

    def test_feixing_requires_sitting_and_period(self):
        self.assertEqual(
            fc.validate_params("feixing", {"sitting": "zi", "period": "9"}),
            {"sitting": "zi", "period": 9},
        )
        with self.assertRaises(ValueError):
            fc.validate_params("feixing", {"sitting": "zi"})
        with self.assertRaises(ValueError):
            fc.validate_params("feixing", {"period": 9})

    def test_unknown_style(self):
        with self.assertRaises(ValueError):
            fc.validate_params("liuyao", {})


if __name__ == "__main__":
    unittest.main()
