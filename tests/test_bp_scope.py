"""报表层/事实表只保留动态血压报告里的四类值。

单次实测、血压范围、四肢血压、入院查体血压、最大值和起床后清醒平均都不
进入 CSV、clinical_indicator 和 blood_pressure 事实表，只留在 output/json
的原始抽取结果里。
"""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from core.extraction.blood_pressure import (
    KEPT_BP_MEASUREMENT_TYPES,
    dynamic_bp_measurement_type_near,
    extract_blood_pressure_records,
    is_kept_bp_measurement_type,
)
from core.extraction.rules import extract_by_rules
from core.knowledge.facts import build_standardized_facts
from core.reporting.bp_rows import result_to_bp_rows


DYNAMIC_REPORT_TEXT = (
    "2026-05-01 08:00 动态血压监测："
    "24小时：收缩压和舒张压均值115/64mmHg；"
    "白天清醒时段：收缩压和舒张压均值117/65mmHg；"
    "夜间睡眠时段收缩压和舒张压均值105/58mmHg；"
    "起床后清醒时段：收缩压和舒张压均值114/63mmHg。"
)


def reported_pairs(text, file_name="case.pdf"):
    """Return {(systolic, diastolic): measurement_type} for report rows."""
    raw = extract_by_rules(text)
    rows = result_to_bp_rows({"file_name": file_name, "raw": raw})
    return {
        (row["收缩压"], row["舒张压"]): row["测量类型"]
        for row in rows
    }


def fact_pairs(text, file_name="case.pdf"):
    raw = extract_by_rules(text)
    facts = build_standardized_facts(text, raw, pdf_path=file_name)["blood_pressures"]
    return {
        (fact["systolic"], fact["diastolic"]): fact["measurement_type"]
        for fact in facts
    }


class ReportedBpScopeTests(unittest.TestCase):
    def test_kept_measurement_types_are_the_four_dynamic_values(self):
        for measurement_type in (
            "动态血压值",
            "全天血压平均值",
            "日间血压平均值",
            "夜间血压平均值",
        ):
            with self.subTest(measurement_type=measurement_type):
                self.assertTrue(is_kept_bp_measurement_type(measurement_type))
        self.assertEqual(
            len(KEPT_BP_MEASUREMENT_TYPES), 4
        )

    def test_other_measurement_types_are_out_of_scope(self):
        for measurement_type in (
            "",
            "   ",
            "患者实测值",
            "血压范围",
            "四肢血压（左上）",
            "入院查体血压",
            "白天血压最大值",
            "夜间血压最大值",
            "起床后清醒血压平均值",
            "医院建议/参考值",
            "收缩压单值/病史血压",
        ):
            with self.subTest(measurement_type=measurement_type):
                self.assertFalse(is_kept_bp_measurement_type(measurement_type))

    def test_compound_measurement_type_keeps_one_dynamic_value(self):
        self.assertTrue(
            is_kept_bp_measurement_type("全天血压平均值、日间血压平均值")
        )
        self.assertFalse(is_kept_bp_measurement_type("患者实测值、血压范围"))

    def test_period_label_comes_from_the_nearest_preceding_label(self):
        self.assertEqual(dynamic_bp_measurement_type_near("24小时血压均值", 8), "全天血压平均值")
        self.assertEqual(dynamic_bp_measurement_type_near("白天清醒时段均值", 8), "日间血压平均值")
        self.assertEqual(dynamic_bp_measurement_type_near("日间平均血压", 6), "日间血压平均值")
        self.assertEqual(dynamic_bp_measurement_type_near("夜间睡眠时段均值", 8), "夜间血压平均值")
        self.assertEqual(dynamic_bp_measurement_type_near("起床后清醒均值", 6), "起床后清醒血压平均值")
        self.assertEqual(dynamic_bp_measurement_type_near("未见血压标注", 4), "")

    def test_maxima_are_not_average_values(self):
        self.assertEqual(
            dynamic_bp_measurement_type_near("白天血压最大值", 7), "白天血压最大值"
        )
        self.assertEqual(
            dynamic_bp_measurement_type_near("夜间血压最大值", 7), "夜间血压最大值"
        )
        self.assertEqual(
            dynamic_bp_measurement_type_near("24小时最高值", 6), "全天血压最大值"
        )
        self.assertFalse(is_kept_bp_measurement_type("白天血压最大值"))

    def test_narrative_value_does_not_inherit_a_later_dynamic_label(self):
        """同一句里后文才提到"24小时动态血压"时，前面的数值不能被算成动态血压。"""
        text = (
            "2026-05-02 10:00 首次病程记录。"
            "患儿于入院2年余前自测血压发现升高，最高可达140/98mmHg，无头晕、头痛，"
            "就诊于当地医院，查24小时动态血压示白天血压最大值144/94mmHg，"
            "夜间血压最大值138/74mmHg。"
        )
        records = extract_blood_pressure_records(text)
        types = {
            (item["blood_pressure"]["systolic"], item["blood_pressure"]["diastolic"]):
            item["measurement_type"]
            for item in records
        }

        self.assertNotEqual(types[("140", "98")], "全天血压平均值")
        self.assertEqual(types[("144", "94")], "白天血压最大值")
        self.assertEqual(types[("138", "74")], "夜间血压最大值")
        self.assertEqual(reported_pairs(text), {})

    def test_dynamic_report_keeps_averages_and_drops_waking_average(self):
        pairs = reported_pairs(DYNAMIC_REPORT_TEXT)

        self.assertEqual(
            pairs,
            {
                ("115", "64"): "全天血压平均值",
                ("117", "65"): "日间血压平均值",
                ("105", "58"): "夜间血压平均值",
            },
        )

    def test_dynamic_value_without_period_label_is_kept(self):
        """报告只给一个均值、没分时段时，类型是「动态血压值」，仍然进两层。"""
        text = "2026-05-01 08:00 动态血压监测：血压均值115/64mmHg。"
        pairs = reported_pairs(text)

        self.assertEqual(pairs, {("115", "64"): "动态血压值"})
        self.assertEqual(fact_pairs(text), pairs)

    def test_same_value_keeps_its_two_period_labels(self):
        """同一天的全天和日间可能同值（test.pdf 的 163/80 就是这么写的）。

        事实表按抽取结果一行一条，两条都留；报表层把同值同时段的两条合成一行、
        测量类型用「、」连接。两层数值集合一致，行数可以不同。
        """
        text = (
            "2026-05-01 08:00 24小时动态血压监测：全天血压平均值163/80mmHg，"
            "日间血压平均值163/80mmHg，夜间血压平均值160/82mmHg。"
        )
        raw = extract_by_rules(text)
        facts = build_standardized_facts(text, raw, pdf_path="case.pdf")["blood_pressures"]

        self.assertEqual(
            sorted((f["systolic"], f["diastolic"], f["measurement_type"]) for f in facts),
            [
                ("160", "82", "夜间血压平均值"),
                ("163", "80", "全天血压平均值"),
                ("163", "80", "日间血压平均值"),
            ],
        )
        self.assertEqual(
            reported_pairs(text),
            {
                ("160", "82"): "夜间血压平均值",
                ("163", "80"): "全天血压平均值、日间血压平均值",
            },
        )

    def test_abpm_abbreviation_is_a_dynamic_value(self):
        """英文缩写 ABPM 也是动态血压的意思，不能当成普通实测值丢掉。"""
        text = "2026-05-01 08:00 ABPM：115/64mmHg。"
        pairs = reported_pairs(text)

        self.assertEqual(pairs, {("115", "64"): "动态血压值"})
        self.assertEqual(fact_pairs(text), pairs)

    def test_split_systolic_and_diastolic_averages_are_fused(self):
        """收缩压、舒张压分开写（没有 X/Y 对）时要合成一条动态血压记录。"""
        text = "2026-05-01 08:00 动态血压监测结果：收缩压平均115mmHg，舒张压平均64mmHg。"
        pairs = reported_pairs(text)

        self.assertEqual(pairs, {("115", "64"): "动态血压值"})
        self.assertEqual(fact_pairs(text), pairs)

    def test_split_pair_without_average_wording_is_fused(self):
        text = "2026-05-01 08:00 动态血压：收缩压115mmHg，舒张压64mmHg。"
        self.assertEqual(reported_pairs(text), {("115", "64"): "动态血压值"})

    def test_split_average_takes_the_period_of_the_report_header(self):
        """分句写的平均值跟着报告抬头定类型；mmHgs 这类 OCR 单位也要认。"""
        text = (
            "2026-05-01 08:00 24小时动态血压监测：血压负荷22%。"
            "收缩压平均125mmHg，波动于103-168mmHg；"
            "舒张压平均78mmHgs，波动于57-113mmHg。"
        )
        pairs = reported_pairs(text)

        self.assertEqual(pairs, {("125", "78"): "全天血压平均值"})
        self.assertEqual(fact_pairs(text), pairs)

    def test_narrative_systolic_and_diastolic_are_not_fused(self):
        """普通病程里分开提到的收缩压和舒张压不是一次动态血压测量。"""
        text = "2026-05-02 10:00 病程记录。患者诉收缩压160mmHg，服用降压药后舒张压90mmHg。"
        self.assertEqual(reported_pairs(text), {})
        self.assertEqual(fact_pairs(text), {})

    def test_manual_addition_wins_over_the_same_extracted_value(self):
        """抽取层新认出的值人工已经核对过时，以人工记录的日期为准，不重复入库。"""
        text = (
            "2026-05-01 08:00 24小时动态血压监测：血压负荷22%。"
            "收缩压平均125mmHg，波动于103-168mmHg；"
            "舒张压平均78mmHgs，波动于57-113mmHg。"
        )
        addition = {
            "blood_pressure": {"systolic": "125", "diastolic": "78"},
            "measurement_type": "全天血压平均值",
            "review_status": "人工确认",
            "date_time": "2024-05-09",
        }
        raw = extract_by_rules(text)
        with patch("core.knowledge.facts.load_bp_additions", return_value=[addition]), patch(
            "core.reporting.bp_rows.load_bp_additions", return_value=[addition]
        ):
            facts = build_standardized_facts(text, raw, pdf_path="case.pdf")["blood_pressures"]
            rows = result_to_bp_rows({"file_name": "case.pdf", "raw": raw})

        self.assertEqual(
            [(f["systolic"], f["diastolic"], f["measurement_time"]) for f in facts],
            [("125", "78", "2024-05-09")],
        )
        self.assertEqual([(row["收缩压"], row["舒张压"]) for row in rows], [("125", "78")])

    def test_report_rows_and_facts_share_the_same_scope(self):
        rows = reported_pairs(DYNAMIC_REPORT_TEXT)
        facts = fact_pairs(DYNAMIC_REPORT_TEXT)

        self.assertTrue(rows)
        self.assertEqual(rows, facts)
        self.assertNotIn(("114", "63"), rows)

    def test_single_reading_is_not_reported_but_stays_in_raw_records(self):
        text = "2026-05-02 11:08 主治医师查房记录。查体BP118/70mmHg。"
        raw = extract_by_rules(text)
        self.assertTrue(raw.get("blood_pressure_records"))
        self.assertEqual(result_to_bp_rows({"file_name": "case.pdf", "raw": raw}), [])


class SampleCorpusScopeTests(unittest.TestCase):
    """样例 PDF 的报表行和事实表必须同口径、且只含动态血压值。"""

    def _snapshots(self):
        directory = Path("output/json")
        if not directory.is_dir():
            self.skipTest("output/json is not available in this workspace")
        paths = sorted(directory.glob("test*.json"))
        if not paths:
            self.skipTest("no sample snapshot in output/json")
        return paths

    def test_report_rows_only_keep_dynamic_bp_scope(self):
        for path in self._snapshots():
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = result_to_bp_rows({
                "file_name": f"{path.stem}.pdf",
                "raw": data["raw"],
            })
            for row in rows:
                with self.subTest(file=path.name, bp=row["血压值"]):
                    self.assertTrue(is_kept_bp_measurement_type(row["测量类型"]))
                    self.assertNotIn("-", f"{row['收缩压']}{row['舒张压']}")

    def test_facts_and_report_rows_agree_on_the_sample_corpus(self):
        for path in self._snapshots():
            data = json.loads(path.read_text(encoding="utf-8"))
            result = {"file_name": f"{path.stem}.pdf", "raw": data["raw"]}
            rows = result_to_bp_rows(result)
            facts = data["raw"].get("blood_pressures") or []
            with self.subTest(file=path.name):
                # 报表层会把同值同时段的记录合成一行，所以比数值集合而不是行数。
                self.assertEqual(
                    {(row["收缩压"], row["舒张压"]) for row in rows},
                    {(fact["systolic"], fact["diastolic"]) for fact in facts},
                )
                for fact in facts:
                    self.assertTrue(is_kept_bp_measurement_type(fact["measurement_type"]))


if __name__ == "__main__":
    unittest.main()
