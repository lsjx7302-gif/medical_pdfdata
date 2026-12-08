import unittest

from core.extraction.diagnosis import clean_diagnosis_content
from core.extraction.rules import extract_by_rules


class DiagnosisExtractionTests(unittest.TestCase):
    def test_noise_fragments_are_removed(self):
        for text in (
            "鉴别",
            "标准,可",
            "今日查房 : 患儿无发热 , 无头晕 、 头痛",
            "具体原因未明确 , 完善检查协诊",
            "1. 头痛待查",
            "血压升高原因尚不明确 , 进一步完善相关",
        ):
            with self.subTest(text=text):
                self.assertEqual(clean_diagnosis_content(text), "")

    def test_valid_names_survive_and_prose_is_trimmed(self):
        self.assertEqual(clean_diagnosis_content("高血压"), "高血压")
        self.assertEqual(clean_diagnosis_content("泌尿道感染"), "泌尿道感染")
        self.assertEqual(clean_diagnosis_content("缺铁性贫血"), "缺铁性贫血")
        self.assertEqual(
            clean_diagnosis_content(
                "1、 泌尿道感染 2、 多囊肾 ? 3、 上吐吸道感染 4、 轻度贫血 。 "
                "给予头孢曲松抗感染 , 复合辅酶营养脏器治疗"
            ),
            "泌尿道感染、多囊肾、上呼吸道感染、轻度贫血",
        )
        self.assertEqual(
            clean_diagnosis_content("肠道菌群失调主治医师简名"),
            "肠道菌群失调",
        )

    def test_page_boundary_prevents_cross_page_diagnosis_swallow(self):
        page1 = "入院诊断 : 高血压 。"
        page2 = "今日查房 : 患儿无发热 , 无头晕 、 头痛 。"
        rules = extract_by_rules(
            page1 + "\n" + page2,
            pages=[
                {"page": 1, "text": page1},
                {"page": 2, "text": page2},
            ],
        )
        contents = [item["content"] for item in rules["diagnoses"]]
        self.assertIn("高血压", contents)
        self.assertFalse(any("今日查房" in content for content in contents))
        self.assertTrue(all(item.get("page_number") == 1 for item in rules["diagnoses"]))


if __name__ == "__main__":
    unittest.main()
