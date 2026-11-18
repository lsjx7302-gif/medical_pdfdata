"""Shared text helpers: OCR clean-up, blank handling and field trimming."""

import re


def normalize_medical_text(text):
    if not text:
        return ""

    # OCR 经常把中文标题识别成“入 院 情 况”，先还原为连续中文。
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text


def clean_json(text: str) -> str:
    if not text:
        return ""

    text = text.replace("```json", "").replace("```", "")
    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        return ""

    return text[start:end + 1]


def clean_value(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip(" ：:，,。;；[]【】\n\t")


def clean_name(value):
    value = clean_value(value)
    value = value.replace("#", "*")
    value = re.sub(r"['\"“”‘’\s]", "", value)
    return value[:8]


def first_match(text, patterns):
    for pattern in patterns:
        match = re.search(pattern, text, re.S)
        if match:
            return clean_value(match.group(1))
    return ""
