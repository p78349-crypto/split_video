# encoding: utf-8
"""Synchronized microphone capture while the sequence preview plays."""

from pathlib import Path

from PyQt6.QtCore import QObject

from .narration_audio import CaptureSegment, MicrophoneCapture


class NarrationRecordingSession:
    def __init__(
        self,
        device,
        player,
        directory: Path,
        parent: QObject,
    ):
        self.player = player
        self.directory = directory
        self.capture = MicrophoneCapture(device, parent)
        self.segments: list[CaptureSegment] = []
        self.is_recording = False
        self._begin_segment(0.0)
        self.is_recording = True
        self.player.play()

    def pause(self) -> None:
        if not self.is_recording:
            return
        self.player.pause()
        self._store_segment()
        self.is_recording = False

    def resume(self) -> None:
        if self.is_recording:
            return
        self._begin_segment(self.player.position() / 1000)
        self.is_recording = True
        self.player.play()

    def stop(self) -> list[CaptureSegment]:
        if self.is_recording:
            self.player.pause()
            self._store_segment()
            self.is_recording = False
        self.capture.close()
        return list(self.segments)

    def cancel(self) -> None:
        self.player.pause()
        self.capture.close()
        self.is_recording = False
        self.segments.clear()

    def _begin_segment(self, start_seconds: float) -> None:
        raw_path = self.directory / (
            f"segment_{len(self.segments) + 1:03d}.raw"
        )
        self.capture.start_segment(raw_path, start_seconds)

    def _store_segment(self) -> None:
        segment = self.capture.finish_segment()
        if segment.byte_count:
            self.segments.append(segment)
        else:
            segment.raw_path.unlink(missing_ok=True)
