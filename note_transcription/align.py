"""句级时间对齐：把片段里的一坨文本切成句子，并推出每句的起止时间（工单 #7）。

服务商只返回文本（决策记录 §4），所以句级时间只能在本地推导：按字符位置把片段的
[start, end] 线性铺开，再把句子边界吸附到片段内的静音点。时间仍然由程序算，
模型只引用编号，见决策记录 §6。

切不出句子（整段没有句末标点）就整个片段算一句，跳转精度自然回到片段级，
不需要额外的失败分支。
"""

from __future__ import annotations

import re

MIN_SENTENCE_CHARS = 4
MAX_ALIGN_PULL = 3.0

QUOTE = "\"'”’）)》」』"
# 终止符 = 句末标点 + 紧跟的右引号。中文标点后面不跟空格也算断句；
# 英文的 . ! ? 只在后面是空白或结尾时算，否则 "DLSS 4.0" 和 "5090.今年" 会被误切。
TERMINATOR = re.compile(
    r"(?:[。！？…]+|[!?]+(?=\s|$)|\.(?=\s|$))[" + re.escape(QUOTE) + r"]*"
)


def split_units(text: str) -> list[tuple[int, int, str]]:
    """切成 [(起始字符位, 结束字符位, 文本)]，过短的碎片并回上一句。"""
    head = len(text) - len(text.lstrip())
    tail = len(text.rstrip())
    if head >= tail:
        return []
    cut = {match.end() for match in TERMINATOR.finditer(text)}
    bounds = sorted({head, tail, *(e for e in cut if head < e <= tail)})

    units: list[list] = []
    for start, stop in zip(bounds, bounds[1:]):
        piece = text[start:stop].strip()
        if not piece:
            continue
        if units and len(piece) < MIN_SENTENCE_CHARS:
            units[-1][1] = stop
            units[-1][2] += piece
            continue
        units.append([start, stop, piece])
    # 第一句就短得离谱时它没有「上一句」可并，接在第二句头上。
    if len(units) > 1 and len(units[0][2]) < MIN_SENTENCE_CHARS:
        units[1][0] = units[0][0]
        units[1][2] = units[0][2] + units[1][2]
        units.pop(0)
    return [(int(u[0]), int(u[1]), str(u[2])) for u in units]


def _snap(at: float, points: list[float], low: float, high: float) -> float:
    """边界吸附到附近的静音点；超过 MAX_ALIGN_PULL 就不吸，宁可用推算值。"""
    near = [p for p in points if low < p < high and abs(p - at) <= MAX_ALIGN_PULL]
    return round(min(near, key=lambda p: abs(p - at)), 3) if near else round(at, 3)


def align_sentences(start: float, stop: float, text: str, points: list[float] | None = None) -> list[dict]:
    """一个片段的文本 → 若干句，每句带秒级 start / end。没有文本就返回空列表。"""
    units = split_units(text)
    if not units:
        return []
    span = stop - start
    width = units[-1][1] or 1
    inside = sorted(p for p in (points or []) if start < p < stop)
    wants = [start + span * (end_char / width) for _, end_char, _ in units[:-1]]
    edges = [round(start, 3)]
    for i, at in enumerate(wants):
        # 上界取下一句的推算位置：吸过界会把下一句挤成零长度甚至负长度。
        ceiling = min(wants[i + 1] if i + 1 < len(wants) else stop, stop)
        edges.append(_snap(at, inside, edges[-1], ceiling))
    edges.append(round(stop, 3))
    return [
        {"start": edges[i], "end": edges[i + 1], "text": piece}
        for i, (_, _, piece) in enumerate(units)
    ]


def number_sentences(chunks: list[tuple[float, float, str]], points: list[float]) -> list[dict]:
    """整份转写 → 全局连续编号的句子，笔记里引用成 `#s-N`。

    每句记下所属片段 `seg`：页面按片段分组，片段级回退（`#seg-N`）仍然是另一套编号，
    所以老项目和老笔记不会指向错位置。
    """
    out: list[dict] = []
    for seg_index, (start, stop, text) in enumerate(chunks, start=1):
        for sentence in align_sentences(start, stop, text, points):
            out.append({"id": len(out) + 1, "seg": seg_index, **sentence})
    return out
