# encoding: utf-8
"""Waveform and label painting helpers for music lane blocks."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPen

BLOCK_COLORS = ["#113524", "#0e2f28", "#163b29", "#0f3338"]
BLOCK_BORDERS = ["#27ae60", "#1abc9c", "#2ecc71", "#16a085"]
MUSIC_WAVE_COLOR = "#39e682"
MUSIC_CORE_COLOR = "#b8ffd4"


def draw_music_waveform(
    painter,
    clip,
    peaks: list[float] | None,
    left: int,
    span: int,
    top: int,
    lane_height: int,
    lane_factor: float = 1.0,
):
    muted = lane_factor <= 0.0
    middle = top + lane_height / 2
    painter.setPen(QColor("#2c3a44" if muted else "#1e5239"))
    painter.drawLine(
        left + 1, round(middle), left + span - 2, round(middle)
    )
    wave_hex = "#5d6d7e" if muted else MUSIC_WAVE_COLOR
    core_hex = "#85929e" if muted else MUSIC_CORE_COLOR
    if not peaks:
        painter.setPen(QColor(wave_hex))
        painter.drawLine(
            left + 1, round(middle), left + span - 2, round(middle)
        )
        return
    wave_pen = QPen(QColor(wave_hex), 1)
    core_pen = QPen(QColor(core_hex), 1)
    total_dur = max(0.001, clip.duration)
    count = len(peaks)
    first_idx = clip.offset / total_dur * max(1, count - 1)
    last_idx = (
        (clip.offset + clip.play_duration) / total_dur * max(1, count - 1)
    )
    idx_span = max(0.0, last_idx - first_idx)
    max_half = lane_height / 2 - 3
    gain = 0.35 if muted else clip.volume * lane_factor
    for x in range(left + 1, left + span - 1):
        pos = first_idx + (x - left) / max(1, span) * idx_span
        sample = peaks[min(count - 1, max(0, round(pos)))]
        level = min(1.0, sample * gain)
        half = max(0.6, level * max_half)
        painter.setPen(wave_pen)
        painter.drawLine(
            x, round(middle - half), x, round(middle + half)
        )
        if half >= 3.0 and not muted:
            core = half * 0.36
            painter.setPen(core_pen)
            painter.drawLine(
                x, round(middle - core), x, round(middle + core)
            )


def draw_music_label_badge(
    painter,
    text: str,
    left: int,
    span: int,
    top: int,
    lane_height: int,
):
    max_width = span - 12
    if max_width < 28:
        return
    metrics = painter.fontMetrics()
    elided = metrics.elidedText(
        text, Qt.TextElideMode.ElideRight, max_width - 8
    )
    box_w = min(max_width, metrics.horizontalAdvance(elided) + 10)
    box_h = min(lane_height - 8, metrics.height() + 4)
    box_y = top + (lane_height - box_h) // 2
    painter.fillRect(
        left + 5, box_y, box_w, box_h, QColor(8, 18, 14, 210)
    )
    painter.setPen(QColor("#ffffff"))
    painter.drawText(
        left + 10, box_y, box_w - 8, box_h,
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        elided,
    )


def draw_video_cutoff(
    painter, video_duration: float, cutoff_x: int, width: int, height: int
):
    if video_duration <= 0 or cutoff_x <= 0 or cutoff_x >= width - 1:
        return
    painter.fillRect(
        cutoff_x, 0, width - cutoff_x, height, QColor(8, 12, 16, 105)
    )
    pen = QPen(QColor("#f39c12"), 1, Qt.PenStyle.DashLine)
    painter.setPen(pen)
    painter.drawLine(cutoff_x, 1, cutoff_x, height - 2)


def paint_music_lanes(bar, painter, lane_height: int, lane_gap: int):
    painter.fillRect(bar.rect(), QColor("#10181f"))
    lane_count = (bar.height() - 6) // (lane_height + lane_gap)
    for lane in range(lane_count):
        top = 3 + lane * (lane_height + lane_gap)
        painter.fillRect(
            0, top, bar.width(), lane_height, QColor("#1b2730")
        )
    if bar._total_duration() <= 0:
        return
    for index, start, end, lane in bar._blocks:
        left, right = bar.block_pixel_bounds(start, end)
        span = max(2, right - left)
        top = 3 + lane * (lane_height + lane_gap)
        palette_idx = index % len(BLOCK_COLORS)
        factor = bar.lane_factor(lane)
        bg_hex = "#1d2730" if factor <= 0.0 else BLOCK_COLORS[palette_idx]
        painter.fillRect(left, top, span, lane_height, QColor(bg_hex))
        clip = bar._clips[index]
        draw_music_waveform(
            painter,
            clip,
            bar._peaks.get(str(clip.path)),
            left,
            span,
            top,
            lane_height,
            factor,
        )
        border_hex = (
            "#4a5a67" if factor <= 0.0 else BLOCK_BORDERS[palette_idx]
        )
        painter.setPen(QPen(QColor(border_hex), 1))
        painter.drawRect(left, top, span - 1, lane_height - 1)
        if span >= 14:
            grip_pen = QPen(QColor("#a8ffcb"), 2)
            painter.setPen(grip_pen)
            painter.drawLine(
                left + 3, top + 6, left + 3, top + lane_height - 7
            )
            painter.drawLine(
                right - 4, top + 6, right - 4, top + lane_height - 7
            )
        if index == bar._selected:
            painter.setPen(QPen(QColor("#f1c40f"), 2))
            painter.drawRect(left + 1, top, span - 2, lane_height - 1)
            draw_music_label_badge(
                painter, clip.path.name, left, span, top, lane_height
            )
    cutoff_x, _ = bar.block_pixel_bounds(bar._video_duration, 0.0)
    draw_video_cutoff(
        painter, bar._video_duration, cutoff_x, bar.width(), bar.height()
    )
