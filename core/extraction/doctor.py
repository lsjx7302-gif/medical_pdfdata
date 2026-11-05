"""Conservative extraction of doctor names from event signature lines.

OCR often turns signatures into symbol soup. This module only returns a name
when it follows an explicit signature/consultation label, or a clear
department-prefixed "<name><title>" pattern. Names from broad patterns must
start with a common Chinese surname; anything else stays empty rather than
guessing.
"""

import re

_TITLE = r"(?:主任医师|副主任医师|主治医师|住院医师|医师)"
_NAME = r"([一-鿿]{2,4})"
_SIGNATURE_LABEL = r"(?:会诊医师|会诊医生|医师签名|医生签名|签名医师|申请医师)"

# Common Chinese surnames; rare but observed names (e.g. 脱) are included.
_SURNAMES = set(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
    "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐费"
    "廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和"
    "穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜"
    "阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞"
    "万支柯昝管卢莫经房裘缪干解应宗丁宣邓郁单杭洪包诸左石崔吉钮龚程嵇"
    "邢滑裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓牧隗"
    "山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭历戎祖武符刘景詹束龙叶幸"
    "司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴胥能苍双闻莘党"
    "翟谭贡劳逄姬申扶堵冉宰郦雍却璩桑桂濮牛寿通边扈燕冀郏浦尚农温别庄"
    "晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘匡国文"
    "寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙"
    "乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公脱"
)
_STRIP_TRAILING = "会签医师名"
_VERB_TOKENS = (
    "查房", "分析", "指导", "治疗", "进行", "会诊", "意见", "签名",
    "记录", "日期", "科室", "时间", "姓名", "性别", "年龄", "患者",
    "患儿", "上级", "下级", "主任", "后考", "查体", "病史", "诊断",
    "护理", "医师", "医生", "血压", "血糖", "化验", "检查", "结果",
    "正常", "升高", "降低",
)
_STOPWORDS = {
    "主治医师", "副主任医师", "主任医师", "住院医师", "医师",
    "查房记录", "签名日期", "会诊意见", "会诊记录", "医师签名",
    "上级医师", "下级医师", "记录", "签名", "日期", "意见",
    "科室", "时间", "姓名", "性别", "年龄",
}

_PATTERNS = [
    # Explicit signature label.
    (re.compile(_SIGNATURE_LABEL + r"\s*[:：]\s*" + _TITLE + r"?\s*" + _NAME), True),
    (re.compile(r"(?:主治医师|副主任医师|主任医师|住院医师)\s*[:：]\s*" + _NAME), True),
    (re.compile(_TITLE + r"\s*" + _NAME), True),
    # "<department><name><title>", e.g. 眼科郑微主治医师.
    (
        re.compile(
            r"[一-鿿]{1,4}(?:科|院|室)\s*" + _NAME
            + r"\s*(?:主任医师|副主任医师|主治医师|住院医师)"
        ),
        True,
    ),
    # "<name><title>" at a clear boundary.
    (
        re.compile(
            r"(?:^|[\s,，。;；:：、])([一-鿿]{2,3})"
            r"\s*(?:主任医师|副主任医师|主治医师|住院医师)"
        ),
        True,
    ),
]


def _clean_name(name, require_surname):
    name = str(name or "").strip()
    while name and name[-1] in _STRIP_TRAILING:
        name = name[:-1]
    if not 2 <= len(name) <= 4:
        return ""
    if require_surname and name[0] not in _SURNAMES:
        return ""
    if name in _STOPWORDS:
        return ""
    if any(token in name for token in _VERB_TOKENS):
        return ""
    return name


def extract_event_doctor(text):
    """Return a doctor name only for clear signature/consultation patterns."""
    text = str(text or "")
    for pattern, require_surname in _PATTERNS:
        for match in pattern.finditer(text):
            name = _clean_name(match.group(1), require_surname)
            if name:
                return name
    return ""
