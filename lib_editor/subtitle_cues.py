# encoding: utf-8
"""Editable subtitle cues and SRT conversion."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .whisper_worker import build_srt

_TIME = re.compile(
    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s+-->\s+"
    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})"
)


@dataclass(frozen=True)
class SubtitleCue:
    start: float
    end: float
    text: str


def _seconds(groups: tuple[str, ...], offset: int) -> float:
    hours, minutes, seconds, milliseconds = groups[offset:offset + 4]
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(milliseconds) / 1000
    )


def parse_srt(content: str) -> list[SubtitleCue]:
    cues = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = [line for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        matched = _TIME.search(lines[1])
        text_lines = lines[2:]
        if matched is None and _TIME.search(lines[0]):
            matched = _TIME.search(lines[0])
            text_lines = lines[1:]
        if matched is None:
            continue
        text = "\n".join(text_lines).strip()
        if not text:
            continue
        groups = matched.groups()
        cues.append(SubtitleCue(
            _seconds(groups, 0), _seconds(groups, 4), text
        ))
    return cues


def cues_to_srt(cues: list[SubtitleCue]) -> str:
    return build_srt([
        {"start": cue.start, "end": cue.end, "text": cue.text}
        for cue in cues
    ])
