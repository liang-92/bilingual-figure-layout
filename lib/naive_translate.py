"""Simulated naive translation, used only by baseline_compare.py.

This is deliberately the shortcut a rushed workflow takes: translate word by word,
drop the parenthetical qualifiers because they make the label long, and drop the
unit because it "looks cleaner".  It exists to be measured against the verified
path, not to be shipped.
"""

import re

LEXICON = {
    "tumor": "肿瘤",
    "tumour": "肿瘤",
    "cell": "细胞",
    "cells": "细胞",
    "temperature": "温度",
    "dose": "剂量",
    "signal": "信号",
    "intensity": "强度",
    "arbitrary": "任意",
    "unit": "单位",
    "mean": "平均值",
    "exhaustion": "耗竭",
    "programme": "程序",
    "program": "程序",
    "flow": "流式",
    "cytometry": "细胞术",
    "measured": "测量",
    "by": "",
    "at": "",
    "in": "",
    "vivo": "体内",
    "the": "",
    "and": "和",
    "of": "",
}

PARENTHETICAL = re.compile(r"[（(][^（()）]*[)）]")
UNIT = re.compile(r"\s*(?:°C|°c|%|mM|µM|nM|mg|µg|ng|mL|µL|mm|µm|nm|kDa|Da|h|min|s)\b")


def naive_zh(text):
    stripped = PARENTHETICAL.sub("", text)
    stripped = UNIT.sub("", stripped)
    words = re.findall(r"[A-Za-z]+|\d+(?:\.\d+)?", stripped)
    out = []
    for word in words:
        if word[0].isdigit():
            out.append(word)
        else:
            out.append(LEXICON.get(word.lower(), ""))
    return "".join(out)


def naive_en(text):
    stripped = PARENTHETICAL.sub("", text)
    stripped = re.sub(r"\s{2,}", " ", stripped).strip()
    return stripped