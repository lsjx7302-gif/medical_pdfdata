import unittest

from core.extraction.doctor import extract_event_doctor


class EventDoctorTests(unittest.TestCase):
    def test_consultation_signature(self):
        self.assertEqual(
            extract_event_doctor("会诊医师 : 副主任医师吴会芳"),
            "吴会芳",
        )
        self.assertEqual(
            extract_event_doctor("2026-04-27 19:05:37 会诊医师 : 主治医师张会敏"),
            "张会敏",
        )

    def test_department_prefixed_name(self):
        self.assertEqual(
            extract_event_doctor("眼科郑微主治医师会诊意见"),
            "郑微",
        )
        self.assertEqual(extract_event_doctor("主治医师张会敏"), "张会敏")

    def test_noise_and_headings_are_rejected(self):
        for text in (
            "上级医师签名:^亏_′乡乏逞",
            "主任医师查房记录",
            "病程记录姓名 : 孙 # 源",
            "会诊意见 : 建议复查",
        ):
            self.assertEqual(extract_event_doctor(text), "")


if __name__ == "__main__":
    unittest.main()
