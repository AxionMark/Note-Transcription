"""transcript.json → note.md。时间戳一律由程序生成，绝不交给模型，见决策记录第 6 节。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import llm
from .config import LlmProvider
from .storage import TRANSCRIPT_FILE, Project

NOTE_FILE = "note.md"
CITATION = re.compile(r"\[seg:(\d+)\]")
# 模型经常把整篇笔记裹进 ```markdown 代码块，那样存下来就是一坨代码。
FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n(.*)\n\s*```$", re.S)

SYSTEM_PROMPT = (
    "你在帮用户把视频转写整理成中文笔记。\n"
    "输入是带编号的转写片段，每行形如：[seg:12] 03:45 说话内容。\n"
    "输出要求：\n"
    "1. 直接输出 Markdown 正文，不要用代码块包裹，不要加标题以外的客套话。\n"
    "2. 第一行用一句话概括这个视频讲了什么。\n"
    "3. 然后按主题分小节，小节标题用 ## 开头；每节写若干条要点，要点用 - 开头，一条要点只讲一件事。\n"
    "4. 每条要点末尾标注它依据的片段编号，格式严格写成 [seg:数字]，一条要点可以标多个，例如 [seg:4] [seg:6]。\n"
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


def load_segments(project: Project) -> list[dict]:
    transcript = project.read_json(TRANSCRIPT_FILE)
    if transcript is None:
        raise NoteError(f"找不到 {TRANSCRIPT_FILE}，这个视频还没转写过。")
    segments = transcript.get("segments")
    if not isinstance(segments, list):
        raise NoteError(f"{TRANSCRIPT_FILE} 里没有 segments 列表，建议重跑一次转写。")
    return segments


def build_messages(segments: list[dict]) -> list[dict]:
    lines = "\n".join(
        f"[seg:{segment['index']}] {format_clock(segment['start'])} {segment['text']}"
        for segment in segments
        if segment["text"].strip()
    )
    if not lines:
        raise NoteError("转写结果里一句有效文本都没有，没法生成笔记。")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"以下是视频转写片段：\n\n{lines}\n\n请按要求输出笔记。"},
    ]


def unwrap_fence(markdown: str) -> str:
    text = markdown.strip()
    match = FENCE.match(text)
    return match.group(1).strip() if match else text


def render(markdown: str, segments: list[dict]) -> Note:
    """把模型给的 [seg:N] 换成程序算出的 mm:ss，未知编号一律丢掉。"""
    starts = {segment["index"]: segment["start"] for segment in segments}
    unknown: list[int] = []

    def cite(match: re.Match) -> str:
        index = int(match.group(1))
        if index not in starts:
            unknown.append(index)
            return ""
        return f"[{format_clock(starts[index])}](#seg-{index})"

    body = CITATION.sub(cite, markdown)
    lines = [line.rstrip() for line in body.splitlines()]
    citations = len(CITATION.findall(markdown)) - len(unknown)
    warnings = []
    if unknown:
        listed = "、".join(str(number) for number in sorted(set(unknown)))
        warnings.append(f"模型引用了不存在的片段 {listed}，这些引用已删掉，笔记正文保留。")
    if citations == 0:
        warnings.append("笔记里没有任何片段引用，这条笔记目前无法溯源，建议重跑或换个模型。")
    return Note("\n".join(lines).strip() + "\n", citations, warnings)


def generate(project: Project, provider: LlmProvider, api_key: str) -> Note:
    segments = load_segments(project)
    reply = llm.chat(provider, api_key, build_messages(segments))
    return render(unwrap_fence(reply), segments)
