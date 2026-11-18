import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.extraction import bp_llm
from core.extraction.bp_llm import (
    LLM_REVIEW_STATUS,
    ask_bp_llm,
    build_bp_prompt,
    build_llm_bp_records,
    enrich_dynamic_bp_records,
    merge_bp_records,
    parse_bp_llm_response,
    resolve_llm_date,
    select_dynamic_bp_pages,
    validate_bp_llm_record,
)
from core.extraction.text import normalize_medical_text
from core.knowledge.facts import build_standardized_facts
from core.reporting.bp_rows import result_to_bp_rows
from config.settings import bp_llm_enabled


def _response(payload):
    return {
        "choices": [
            {
                "message": {"content": json.dumps(payload, ensure_ascii=False)},
                "finish_reason": "stop",
            }
        ]
    }


def _record(measurement_type, systolic, diastolic, source_text, date_text="", date_source_text=""):
    return {
        "measurement_type": measurement_type,
        "systolic": systolic,
        "diastolic": diastolic,
        "date_text": date_text,
        "date_source_text": date_source_text,
        "date_basis": "explicit_nearby" if date_text else "unknown",
        "source_text": source_text,
        "confidence": 0.90,
    }


class BpLlmTests(unittest.TestCase):
    def test_bp_llm_is_enabled_by_default_and_can_be_disabled(self):
        with patch("config.settings.get_env", return_value=None):
            self.assertTrue(bp_llm_enabled())
            self.assertTrue(bp_llm_enabled(True))
            self.assertFalse(bp_llm_enabled(False))
        with patch("config.settings.get_env", return_value="0"):
            self.assertFalse(bp_llm_enabled())
            self.assertTrue(bp_llm_enabled(True))
        with patch("config.settings.get_env", return_value="1"):
            self.assertTrue(bp_llm_enabled())

    def test_prompt_has_page_scope_and_date_rules(self):
        prompt = build_bp_prompt(
            "24小时动态血压：全天130/84mmHg，日间132/84mmHg，夜间123/84mmHg。",
            7,
        )
        self.assertIn("第 7 页", prompt)
        self.assertIn("全天血压平均值", prompt)
        self.assertIn("日间血压平均值", prompt)
        self.assertIn("夜间血压平均值", prompt)
        self.assertIn("动态血压值", prompt)
        self.assertIn("医师签名", prompt)
        self.assertIn("source_text", prompt)
        self.assertIn("只输出", prompt)

    def test_parse_openai_response_and_wrapper(self):
        payload = {"records": [{"measurement_type": "全天血压平均值"}], "dates_seen": []}
        parsed = parse_bp_llm_response(_response(payload))
        self.assertEqual(parsed["records"][0]["measurement_type"], "全天血压平均值")
        wrapper = {"response": json.dumps(payload, ensure_ascii=False)}
        self.assertEqual(parse_bp_llm_response(wrapper)["records"][0]["measurement_type"], "全天血压平均值")
        self.assertIsNone(parse_bp_llm_response({"choices": [{"message": {"content": "not json"}}]}))

    def test_ocr_spaced_pair_is_repaired_to_model_value(self):
        page = (
            "2026-04-28 动态血压报告：收缩压和舒张压均值 151 654；"
            "24小时均值115/64mmHg，日间均值117/65mmHg，夜间均值105/58mmHg。"
        )
        page = normalize_medical_text(page)
        record = validate_bp_llm_record(
            _record("全天血压平均值", "115", "64", "收缩压和舒张压均值 151 654"),
            page,
        )
        self.assertIsNotNone(record)
        located = bp_llm.locate_record_position(
            page, record, set(), existing_pairs={("115", "64")}
        )
        self.assertIsNotNone(located)
        self.assertTrue(located["value_repaired"])

    def test_out_of_scope_values_are_rejected_but_night_average_survives(self):
        page = normalize_medical_text(
            "24小时动态血压监测：全天130/84mmHg，日间132/84mmHg，"
            "夜间123/84mmHg，起床后清晨135/95mmHg。日间血压最大值150/90mmHg。"
        )
        self.assertIsNone(validate_bp_llm_record(
            _record("起床后清醒血压平均值", "135", "95", "起床后清晨135/95"), page
        ))
        self.assertIsNone(validate_bp_llm_record(
            _record("日间血压最大值", "150", "90", "日间血压最大值150/90"), page
        ))
        self.assertIsNotNone(validate_bp_llm_record(
            _record("夜间血压平均值", "123", "84", "夜间123/84"), page
        ))

    def test_hallucinated_source_text_is_rejected(self):
        page = normalize_medical_text("24小时动态血压：全天130/84mmHg。")
        self.assertIsNone(validate_bp_llm_record(
            _record("全天血压平均值", "150", "90", "全天150/90mmHg"), page
        ))

    def test_explicit_date_is_accepted_and_signature_date_is_rejected(self):
        page = normalize_medical_text(
            "2026-05-11 09:35 入院记录\n"
            "现病史：24小时动态血压示血压平均值141/77mmHg。\n"
            "5. 实验室及器械检查：(2026-05-04 赞皇县中医院) 肾功能未见异常，"
            "24小时动态血压示血压平均值141/77mmHg，日间血压平均值145/80mmHg，"
            "夜间血压平均值127/65mmHg。"
        )
        source = "24小时动态血压示血压平均值141/77mmHg"
        first = page.find(source)
        second = page.find(source, first + 1)
        record = _record(
            "全天血压平均值", "141", "77", source,
            date_text="2026-05-04",
            date_source_text="(2026-05-04 赞皇县中医院)",
        )
        resolved = resolve_llm_date(page, record, second)
        self.assertEqual(resolved.get("basis"), "explicit_nearby")
        self.assertEqual(resolved.get("date_time"), "2026-05-04")

        signature_page = normalize_medical_text(
            "24小时动态血压监测：1.血压平均值130/84mmHg；2.白天132/84；夜间123/84。"
            "医师签名：某医师 2026-05-04 16:16"
        )
        signature_record = _record(
            "全天血压平均值", "130", "84", "1.血压平均值130/84mmHg",
            date_text="2026-05-04",
            date_source_text="2026-05-04 16:16",
        )
        self.assertEqual(
            resolve_llm_date(
                signature_page,
                signature_record,
                signature_page.find("130/84"),
            ),
            {},
        )

    def test_model_date_basis_is_rederived(self):
        page = normalize_medical_text(
            "5. 实验室及器械检查：(2026-05-04 赞皇县中医院) 肾功能未见异常，"
            "24小时动态血压示血压平均值141/77mmHg。"
        )
        record = _record(
            "全天血压平均值", "141", "77",
            "24小时动态血压示血压平均值141/77mmHg",
            date_text="2026-05-04",
            date_source_text="(2026-05-04 赞皇县中医院)",
        )
        record["date_basis"] = "record_header"
        resolved = resolve_llm_date(page, record, page.find("141/77"))
        self.assertEqual(resolved.get("basis"), "explicit_nearby")

    def test_enrich_overrides_rule_date_and_appends_llm_only_records(self):
        page = normalize_medical_text(
            "2026-05-11 09:35 入院记录\n"
            "现病史：24小时动态血压示血压平均值141/77mmHg。\n"
            "5. 实验室及器械检查：(2026-05-04 赞皇县中医院) 肾功能未见异常，"
            "24小时动态血压示血压平均值141/77mmHg，日间血压平均值145/80mmHg，"
            "夜间血压平均值127/65mmHg。"
        )
        source = "24小时动态血压示血压平均值141/77mmHg，日间血压平均值145/80mmHg，夜间血压平均值127/65mmHg"
        second = page.find(source)
        rule = {
            "index": 1,
            "stage": "动态血压",
            "stage_with_date": "动态血压（2026-05-11）",
            "date": "2026-05-11",
            "date_time": "2026-05-11",
            "record_time": "2026-05-11 09:35:00",
            "time_precision": "day",
            "time_source": "dynamic_bp_progress_note_time",
            "event_type": "hospitalization",
            "section": "动态血压",
            "measurement_type": "全天血压平均值",
            "review_status": "已确认",
            "confidence": 0.90,
            "source_text": "24小时动态血压示血压平均值141/77mmHg",
            "blood_pressure": {"systolic": "141", "diastolic": "77"},
            "source_start": second,
            "source_end": second + 20,
        }
        raw = {"blood_pressure_records": [rule], "diagnoses": []}
        document = {
            "pages": [{"page": 1, "text": page}],
            "full_text": page,
        }
        payload = {
            "records": [
                _record("动态血压值", "141", "77", source, "2026-05-04", "(2026-05-04 赞皇县中医院)"),
                _record("日间血压平均值", "145", "80", source, "2026-05-04", "(2026-05-04 赞皇县中医院)"),
                _record("夜间血压平均值", "127", "65", source, "2026-05-04", "(2026-05-04 赞皇县中医院)"),
            ],
            "dates_seen": ["2026-05-04"],
        }
        with patch("core.extraction.bp_llm.ask_siliconflow", return_value=_response(payload)) as mocked:
            enrich_dynamic_bp_records(
                document, page, raw, enabled=True, use_cache=False
            )
        self.assertEqual(mocked.call_count, 1)
        records = raw["blood_pressure_records"]
        matched = next(item for item in records if item["blood_pressure"]["systolic"] == "141")
        self.assertEqual(matched["index"], 1)
        self.assertEqual(matched["date_time"], "2026-05-04")
        self.assertEqual(matched["review_status"], LLM_REVIEW_STATUS)
        self.assertEqual(matched["llm_extraction"]["rule_date_candidate"], "2026-05-11")
        self.assertTrue(matched["llm_extraction"]["date_conflict"])
        self.assertEqual(raw["llm_bp_extraction"]["records_matched"], 1)
        self.assertEqual(raw["llm_bp_extraction"]["records_added"], 2)
        self.assertEqual(
            sorted(item["blood_pressure"]["systolic"] for item in records),
            ["127", "141", "145"],
        )

    def test_matched_record_keeps_status_when_dates_agree_and_gets_page_number(self):
        page = normalize_medical_text(
            "2026-05-04 08:00 主任医师查房记录\n"
            "24小时动态血压示血压平均值141/77mmHg。"
        )
        position = page.find("141/77")
        rule = {
            "index": 1,
            "stage": "动态血压",
            "stage_with_date": "动态血压（2026-05-04）",
            "date": "2026-05-04",
            "date_time": "2026-05-04",
            "record_time": "2026-05-04 08:00:00",
            "time_precision": "day",
            "time_source": "dynamic_bp_progress_note_time",
            "section": "动态血压",
            "measurement_type": "全天血压平均值",
            "review_status": "已确认",
            "confidence": 0.90,
            "source_text": "24小时动态血压示血压平均值141/77mmHg",
            "blood_pressure": {"systolic": "141", "diastolic": "77"},
            "source_start": position,
            "source_end": position + 20,
        }
        raw = {"blood_pressure_records": [rule], "diagnoses": []}
        document = {"pages": [{"page": 1, "text": page}], "full_text": page}
        payload = {
            "records": [
                _record(
                    "全天血压平均值", "141", "77",
                    "24小时动态血压示血压平均值141/77mmHg",
                    "2026-05-04", "2026-05-04 08:00",
                )
            ]
        }
        with patch("core.extraction.bp_llm.ask_siliconflow", return_value=_response(payload)):
            enrich_dynamic_bp_records(document, page, raw, enabled=True, use_cache=False)
        records = raw["blood_pressure_records"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["index"], 1)
        self.assertEqual(records[0]["review_status"], "已确认")
        self.assertEqual(records[0]["page_number"], 1)
        self.assertEqual(records[0]["extraction_source"], "rule+llm")
        self.assertEqual(raw["llm_bp_extraction"]["records_added"], 0)

    def test_llm_only_record_reaches_facts_and_report_rows(self):
        page = normalize_medical_text(
            "2026-05-04 08:00 主任医师查房记录\n"
            "24小时动态血压示血压平均值141/77mmHg。"
        )
        raw = {"blood_pressure_records": [], "diagnoses": []}
        document = {"pages": [{"page": 1, "text": page}], "full_text": page}
        payload = {
            "records": [
                _record(
                    "全天血压平均值", "141", "77",
                    "24小时动态血压示血压平均值141/77mmHg",
                    "2026-05-04", "2026-05-04 08:00",
                )
            ]
        }
        with patch("core.extraction.bp_llm.ask_siliconflow", return_value=_response(payload)):
            enrich_dynamic_bp_records(document, page, raw, enabled=True, use_cache=False)
        self.assertEqual(raw["llm_bp_extraction"]["records_added"], 1)
        self.assertEqual(raw["blood_pressure_records"][0]["index"], 1)
        self.assertEqual(raw["blood_pressure_records"][0]["page_number"], 1)
        facts = build_standardized_facts(page, raw, pdf_path="case.pdf")
        self.assertTrue(facts["blood_pressures"])
        self.assertEqual(facts["blood_pressures"][0]["page_number"], 1)
        self.assertEqual(facts["blood_pressures"][0]["review_status"], LLM_REVIEW_STATUS)
        rows = result_to_bp_rows({"file_name": "case.pdf", "raw": raw})
        self.assertTrue(rows)
        self.assertEqual(rows[0]["复核状态"], LLM_REVIEW_STATUS)

    def test_same_value_in_two_periods_is_located_twice(self):
        page = normalize_medical_text(
            "24小时动态血压监测：1.血压平均值163/80mmHg；"
            "2.白天清醒时段：收缩压和舒张压平均值163/80mmHg；"
            "夜间睡眠时段：收缩压和舒张压平均值160/82mmHg。"
        )
        source = "1.血压平均值163/80mmHg；2.白天清醒时段：收缩压和舒张压平均值163/80mmHg"
        payload = {
            "records": [
                _record("全天血压平均值", "163", "80", source),
                _record("日间血压平均值", "163", "80", source),
                _record("夜间血压平均值", "160", "82", "夜间睡眠时段：收缩压和舒张压平均值160/82mmHg"),
            ]
        }
        page_dict = {"page": 1, "text": page}
        records, rejected, _page_view = build_llm_bp_records(
            page_dict, payload, rule_records=[], normalized_text=page
        )
        self.assertEqual(rejected, [])
        self.assertEqual(len(records), 3)
        positions = {item["measurement_type"]: item["source_start"] for item in records}
        self.assertNotEqual(positions["全天血压平均值"], positions["日间血压平均值"])
        self.assertEqual(records[0]["measurement_type"], "全天血压平均值")
        self.assertEqual(records[1]["measurement_type"], "日间血压平均值")

    def test_llm_duplicates_collapse_and_value_conflicts_do_not_add_rows(self):
        rule = {
            "index": 1,
            "date_time": "2026-05-04",
            "measurement_type": "全天血压平均值",
            "review_status": "已确认",
            "blood_pressure": {"systolic": "115", "diastolic": "64"},
            "source_text": "24小时115/64",
        }
        candidate = {
            "measurement_type": "全天血压平均值",
            "date_time": "2026-05-04",
            "record_time": "2026-05-04",
            "time_source": "dynamic_bp_explicit_nearby_time",
            "blood_pressure": {"systolic": "115", "diastolic": "64"},
            "source_text": "24小时115/64",
            "page_number": 1,
            "review_status": LLM_REVIEW_STATUS,
            "llm_extraction": {"date_basis": "explicit_nearby", "date_decision": "llm_explicit_nearby"},
        }
        duplicate = copy.deepcopy(candidate)
        duplicate["llm_extraction"]["date_basis"] = "unknown"
        conflict = {
            "measurement_type": "全天血压平均值",
            "blood_pressure": {"systolic": "151", "diastolic": "54"},
            "source_text": "收缩压和舒张压均值 151 54",
            "page_number": 1,
            "llm_extraction": {"date_basis": "", "date_decision": "none"},
        }
        merged, stats = merge_bp_records(
            [rule], [candidate, duplicate, conflict],
            rule_page_numbers={id(rule): 1},
        )
        self.assertEqual(len(merged), 1)
        self.assertEqual(stats["records_matched"], 1)
        self.assertEqual(stats["records_added"], 0)
        self.assertEqual(stats["value_conflicts"], 1)

    def test_disabled_path_does_not_call_llm_or_add_json_key(self):
        raw = {"blood_pressure_records": []}
        document = {"pages": [{"page": 1, "text": "24小时动态血压 130/84"}], "full_text": "24小时动态血压 130/84"}
        with patch("core.extraction.bp_llm.ask_siliconflow") as mocked, \
                patch("core.extraction.bp_llm.bp_llm_enabled", return_value=False):
            enrich_dynamic_bp_records(document, "24小时动态血压 130/84", raw)
        mocked.assert_not_called()
        self.assertNotIn("llm_bp_extraction", raw)

    def test_retry_once_and_error_fallback(self):
        page = "24小时动态血压：全天130/84mmHg。"
        truncated = {
            "choices": [
                {"message": {"content": '{"records": ['}, "finish_reason": "length"}
            ]
        }
        good = _response({"records": []})
        with patch(
            "core.extraction.bp_llm.ask_siliconflow",
            side_effect=[truncated, good],
        ):
            payload, meta = ask_bp_llm(page, 1, use_cache=False)
        self.assertIsNotNone(payload)
        self.assertEqual(meta["api_calls"], 2)
        self.assertEqual(meta["retries"], 1)

        raw = {"blood_pressure_records": []}
        document = {"pages": [{"page": 1, "text": page}], "full_text": page}
        with patch(
            "core.extraction.bp_llm.ask_siliconflow",
            side_effect=RuntimeError("network down"),
        ):
            enrich_dynamic_bp_records(document, page, raw, enabled=True, use_cache=False)
        self.assertTrue(raw["llm_bp_extraction"]["errors"])
        self.assertEqual(raw["blood_pressure_records"], [])

    def test_prompt_deidentifies_name_and_hospital_number(self):
        prompt = build_bp_prompt(
            "姓名：张三 住院号：12345678 24小时动态血压：130/84mmHg。",
            2,
        )
        self.assertNotIn("张三", prompt)
        self.assertNotIn("12345678", prompt)
        self.assertIn("12****78", prompt)

    def test_page_selection_scores_dynamic_pages_and_deduplicates(self):
        first = (
            "24小时动态血压监测：全天130/84mmHg，日间132/84mmHg，"
            "夜间123/84mmHg。(2026-05-04 某医院)"
        )
        second = "24小时动态血压：日间140/90mmHg。"
        document = {
            "pages": [
                {"page": 1, "text": "入院记录：患者一般情况可。"},
                {"page": 2, "text": first},
                {"page": 3, "text": second},
                {"page": 4, "text": first},
            ]
        }
        selected = select_dynamic_bp_pages(document, max_pages=2)
        self.assertEqual([item["page"] for item in selected], [2, 3])
        self.assertEqual(len(select_dynamic_bp_pages(document, max_pages=0)), 0)

    def test_cache_hit_and_corrupt_cache(self):
        page = "24小时动态血压：全天130/84mmHg。"
        payload = {"records": []}
        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(bp_llm, "CACHE_DIR", Path(temporary)), \
                patch("core.extraction.bp_llm.bp_llm_cache_enabled", return_value=True), \
                patch("core.extraction.bp_llm.ask_siliconflow", return_value=_response(payload)) as mocked:
            first_payload, first_meta = ask_bp_llm(page, 1, use_cache=True)
            second_payload, second_meta = ask_bp_llm(page, 1, use_cache=True)
            self.assertIsNotNone(first_payload)
            self.assertEqual(second_payload, first_payload)
            self.assertEqual(mocked.call_count, 1)
            self.assertEqual(second_meta["cache_hits"], 1)

            key = bp_llm._cache_key(
                bp_llm.deidentify_medical_text(page)[0]
            )
            (Path(temporary) / f"{key}.json").write_text(
                json.dumps({
                    "cache_version": bp_llm.CACHE_VERSION,
                    "prompt_version": bp_llm.PROMPT_VERSION,
                    "content": "not json",
                }),
                encoding="utf-8",
            )
            ask_bp_llm(page, 1, use_cache=True)
            self.assertEqual(mocked.call_count, 2)

    def test_ask_siliconflow_default_and_bp_payloads(self):
        from core.extraction import llm

        response = unittest.mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"choices": []}
        with patch("core.extraction.llm.require_env", return_value="key"), \
                patch("core.extraction.llm.requests.post", return_value=response) as post:
            llm.ask_siliconflow("prompt")
            default_payload = post.call_args.kwargs["json"]
            self.assertEqual(default_payload["max_tokens"], 4096)
            self.assertEqual(default_payload["temperature"], 0.2)
            self.assertNotIn("enable_thinking", default_payload)

            llm.ask_siliconflow(
                "prompt", max_tokens=8192, temperature=0.0, enable_thinking=False
            )
            bp_payload = post.call_args.kwargs["json"]
            self.assertEqual(bp_payload["max_tokens"], 8192)
            self.assertEqual(bp_payload["temperature"], 0.0)
            self.assertFalse(bp_payload["enable_thinking"])

    def test_same_input_is_deterministic(self):
        page = normalize_medical_text(
            "2026-05-04 08:00 主任医师查房记录\n"
            "24小时动态血压示血压平均值141/77mmHg。"
        )
        rule = {
            "index": 1,
            "date_time": "2026-05-04",
            "record_time": "2026-05-04 08:00:00",
            "time_source": "dynamic_bp_progress_note_time",
            "time_precision": "day",
            "stage": "动态血压",
            "stage_with_date": "动态血压（2026-05-04）",
            "section": "动态血压",
            "measurement_type": "全天血压平均值",
            "review_status": "已确认",
            "confidence": 0.90,
            "source_text": "24小时动态血压示血压平均值141/77mmHg",
            "blood_pressure": {"systolic": "141", "diastolic": "77"},
            "source_start": page.find("141/77"),
        }
        payload = {
            "records": [
                _record(
                    "全天血压平均值", "141", "77",
                    "24小时动态血压示血压平均值141/77mmHg",
                    "2026-05-04", "2026-05-04 08:00",
                )
            ]
        }
        document = {"pages": [{"page": 1, "text": page}], "full_text": page}

        outputs = []
        for _ in range(2):
            raw = {"blood_pressure_records": [copy.deepcopy(rule)], "diagnoses": []}
            with patch("core.extraction.bp_llm.ask_siliconflow", return_value=_response(payload)):
                enrich_dynamic_bp_records(document, page, raw, enabled=True, use_cache=False)
            facts = build_standardized_facts(page, raw, pdf_path="case.pdf")
            outputs.append([
                (item["bp_id"], item["measurement_time"], item["measurement_type"])
                for item in facts["blood_pressures"]
            ])
        self.assertEqual(outputs[0], outputs[1])
        self.assertTrue(outputs[0])


if __name__ == "__main__":
    unittest.main()
