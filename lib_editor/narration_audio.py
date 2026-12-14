# encoding: utf-8
"""Optional microphone capture for narrated sequence playback."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QObject

try:
    from PyQt6.QtMultimedia import (
        QAudioDevice,
        QAudioFormat,
        QAudioSource,
        QMediaDevices,
    )
except ImportError as exc:
    QAudioDevice = None
    QAudioFormat = None
    QAudioSource = None
    QMediaDevices = None
    AUDIO_INPUT_ERROR = str(exc)
else:
    AUDIO_INPUT_ERROR = ""


@dataclass(frozen=True)
class CaptureSegment:
    raw_path: Path
    start_seconds: float
    sample_rate: int
    channels: int
    sample_format: str
    byte_order: str
    byte_count: int


def audio_input_devices() -> list:
    if QMediaDevices is None:
        return []
    return list(QMediaDevices.audioInputs())


class MicrophoneCapture(QObject):
    def __init__(self, device, parent: QObject | None = None):
        super().__init__(parent)
        if QAudioSource is None or QAudioFormat is None:
            raise RuntimeError(
                f"마이크 녹음 모듈을 사용할 수 없습니다: "
                f"{AUDIO_INPUT_ERROR}"
            )
        self._format = device.preferredFormat()
        self._source = QAudioSource(device, self._format, self)
        self._source.setBufferSize(
            max(16384, self._format.bytesPerFrame() * 200)
        )
        self._input = None
        self._raw_file = None
        self._raw_path: Path | None = None
        self._start_seconds = 0.0
        self._byte_count = 0

    def start_segment(self, raw_path: Path, start_seconds: float) -> None:
        if self._input is not None:
            raise RuntimeError("현재 녹음 구간을 먼저 종료하세요.")
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        self._raw_file = raw_path.open("wb")
        self._raw_path = raw_path
        self._start_seconds = max(0.0, start_seconds)
        self._byte_count = 0
        self._input = self._source.start()
        if self._input is None:
            self._raw_file.close()
            self._raw_file = None
            raise RuntimeError("마이크 입력을 시작하지 못했습니다.")
        self._input.readyRead.connect(self._write_available)

    def finish_segment(self) -> CaptureSegment:
        if self._input is None or self._raw_file is None:
            raise RuntimeError("진행 중인 녹음 구간이 없습니다.")
        self._write_available()
        self._input.readyRead.disconnect(self._write_available)
        self._source.stop()
        self._raw_file.flush()
        self._raw_file.close()
        self._input = None
        self._raw_file = None
        if self._raw_path is None:
            raise RuntimeError("녹음 파일 경로가 없습니다.")
        capture = self._capture_spec()
        return CaptureSegment(
            self._raw_path,
            self._start_seconds,
            capture[0],
            capture[1],
            capture[2],
            capture[3],
            self._byte_count,
        )

    def close(self) -> None:
        if self._input is not None:
            self._input.readyRead.disconnect(self._write_available)
            self._source.stop()
            self._input = None
        if self._raw_file is not None:
            self._raw_file.close()
            self._raw_file = None

    def _write_available(self) -> None:
        if self._input is None or self._raw_file is None:
            return
        data = bytes(self._input.readAll())
        if data:
            self._raw_file.write(data)
            self._byte_count += len(data)

    def _capture_spec(self) -> tuple[int, int, str, str]:
        sample_formats = {
            QAudioFormat.SampleFormat.Int16: "s16",
            QAudioFormat.SampleFormat.Int32: "s32",
            QAudioFormat.SampleFormat.Float: "f32",
            QAudioFormat.SampleFormat.UInt8: "u8",
        }
        sample_format = sample_formats.get(self._format.sampleFormat())
        if sample_format is None:
            raise RuntimeError("현재 마이크 오디오 형식은 지원되지 않습니다.")
        byte_order = (
            "le"
            if self._format.byteOrder()
            == QAudioFormat.Endian.LittleEndian
            else "be"
        )
        return (
            self._format.sampleRate(),
            self._format.channelCount(),
            sample_format,
            byte_order,
        )
