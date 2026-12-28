"""transcript.json → note.md。时间戳一律由程序生成，绝不交给模型，见决策记录第 6 节。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import llm
from .config import LlmProvider
from .i18n import DEFAULT, t
from .storage import TRANSCRIPT_FILE, Project

NOTE_FILE = "note.md"
CITATION = re.compile(r"\[seg:(\d+)\]")
# 模型经常把整篇笔记裹进 ```markdown 代码块，那样存下来就是一坨代码。
FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n(.*)\n\s*```$", re.S)

SYSTEM_PROMPT = (
    "你在帮用户把视频转写整理成中文笔记。\n"
    "输入是带编号的转写行，每行形如：[seg:12] 03:45 说话内容。\n"
    "输出要求：\n"
    "1. 直接输出 Markdown 正文，不要用代码块包裹，不要加标题以外的客套话。\n"
    "2. 第一行用一句话概括这个视频讲了什么。\n"
    "3. 然后按主题分小节，小节标题用 ## 开头；每节写若干条要点，要点用 - 开头，一条要点只讲一件事。\n"
    "4. 每条要点末尾标注它依据的编号，格式严格写成 [seg:数字]，一条要点可以标多个，例如 [seg:4] [seg:6]。\n"
    "5. 只能使用我给过的编号。不要自己写时间戳，不要编造编号，不要解释你做了什么。\n"
    "6. 转写里的错别字按语义改正，但不要补充转写里没有的信息。"
)


class NoteError(Exception):
    """转写缺失或模型输出不可用，消息里不出现 key。"""


@dataclass
class Note:
    markdown: str
    citations: int
    warnings: list[str] = field(default_factory=list)


def format_clock(seconds: float) -> str:
    """片段起点，形如 08:42；超过一小时才带上小时位。"""
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def load_segments(project: Project, lang: str = DEFAULT) -> list[dict]:
    transcript = project.read_json(TRANSCRIPT_FILE)
    if transcript is None:
        raise NoteError(t("note.no_transcript", lang, file=TRANSCRIPT_FILE))
    segments = transcript.get("segments")
    if not isinstance(segments, list):
        raise NoteError(t("note.no_segments", lang, file=TRANSCRIPT_FILE))
    return segments


def units(segments: list[dict]) -> tuple[str, list[dict]]:
    """模型引用的单位：有句级时间就用句子，没有就退回片段（工单 #7 的回退路径）。

    两种单位共用 `[seg:N]` 这套引用协议，只有落盘的跳转目标不同：句子是 `#s-N`，
    片段是 `#seg-N`，所以老项目和老笔记都不会指向错位置。
    """
    sentences = [sentence for seg in segments for sentence in (seg.get("sentences") or [])]
    if sentences:
        return "sentence", [
            {"id": s["id"], "start": s["start"], "text": s["text"], "group": s.get("seg")}
            for s in sentences
            if s.get("text", "").strip()
        ]
    return "chunk", [
        {
            "id": int(seg.get("index", 0)),
            "start": seg.get("start", 0.0),
            "text": str(seg.get("text", "")),
            "group": None,
        }
        for seg in segments
        if str(seg.get("text", "")).strip()
    ]


def load_units(project: Project, lang: str = DEFAULT) -> tuple[str, list[dict]]:
    return units(load_segments(project, lang))


def build_messages(chosen: list[dict], level: str, lang: str = DEFAULT) -> list[dict]:
    lines: list[str] = []
    previous_group = None
    for unit in chosen:
        # 句子按所属片段留空行，模型才看得出「这里是换了个 25 秒片段」，不会把上下段缝成一句。
        if level == "sentence" and lines and unit["group"] != previous_group:
            lines.append("")
        lines.append(f"[seg:{unit['id']}] {format_clock(unit['start'])} {unit['text'].strip()}")
        previous_group = unit["group"]
    body = "\n".join(lines)
    if not body.strip():
        raise NoteError(t("note.no_text", lang))
    named = "句子" if level == "sentence" else "片段"
    return [
        {"role": "system", "content": SYSTEM_PROMPT.replace("转写行", f"转写{named}")},
        {"role": "user", "content": f"以下是视频转写{named}：\n\n{body}\n\n请按要求输出笔记。"},
    ]


def unwrap_fence(markdown: str) -> str:
    text = markdown.strip()
    match = FENCE.match(text)
    return match.group(1).strip() if match else text


def render(
    markdown: str, chosen: list[dict], level: str = "chunk", lang: str = DEFAULT
) -> Note:
    """把模型给的 [seg:N] 换成程序算出的 mm:ss，未知编号一律丢掉。"""
    starts = {unit["id"]: unit["start"] for unit in chosen}
    anchor = "s" if level == "sentence" else "seg"
    named = t("unit.sentence" if level == "sentence" else "unit.chunk", lang)
    unknown: list[int] = []

    def cite(match: re.Match) -> str:
        index = int(match.group(1))
        if index not in starts:
            unknown.append(index)
            return ""
        return f"[{format_clock(starts[index])}](#{anchor}-{index})"

    body = CITATION.sub(cite, markdown)
    lines = [line.rstrip() for line in body.splitlines()]
    citations = len(CITATION.findall(markdown)) - len(unknown)
    warnings = []
    if unknown:
        listed = t("list.sep", lang).join(str(number) for number in sorted(set(unknown)))
        warnings.append(t("note.unknown_ref", lang, unit=named, listed=listed))
    if citations == 0:
        warnings.append(t("note.no_citations", lang))
    return Note("\n".join(lines).strip() + "\n", citations, warnings)


def generate(project: Project, provider: LlmProvider, api_key: str, lang: str = DEFAULT) -> Note:
    level, chosen = load_units(project, lang)
    # 提示词固定用中文：笔记正文跟着视频语言走，不跟界面语言走（工单 #8 的验收条件）。
    reply = llm.chat(provider, api_key, build_messages(chosen, level, lang), lang=lang)
    return render(unwrap_fence(reply), chosen, level, lang)
