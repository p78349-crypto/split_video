# encoding: utf-8
"""One-click loudness normalization for clips and music."""

from PyQt6.QtWidgets import QMessageBox

from .audio_normalize import gain_for_target, measure_mean_volume


class NormalizeActions:
    def _auto_normalize_volumes(self):
        clip_jobs = []
        for clip in self._clips.clips_in_order():
            if clip.is_image or not clip.has_audio:
                continue
            source = clip.source_path
            if source is None:
                if self._info is None:
                    continue
                source = self._info.path
            clip_jobs.append(
                (clip.uid, source, clip.start, clip.duration)
            )
        music_jobs = [
            (index, clip.path, clip.offset, clip.play_duration)
            for index, clip in enumerate(
                self.audio_controls.music_clips
            )
        ]
        if not clip_jobs and not music_jobs:
            self.statusBar().showMessage(
                "평준화할 클립이나 음악이 없습니다.", 5000
            )
            return
        answer = QMessageBox.question(
            self,
            "볼륨 자동 맞춤",
            "모든 클립과 음악의 소리 크기를 자동으로 맞출까요?\n"
            "기존에 수동으로 조절한 음량은 덮어씁니다.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.normalize_button.setEnabled(False)

        def task():
            clip_gains = {}
            for uid, source, start, duration in clip_jobs:
                mean = measure_mean_volume(source, start, duration)
                if mean is not None:
                    clip_gains[uid] = gain_for_target(mean)
            music_gains = {}
            for index, path, offset, duration in music_jobs:
                mean = measure_mean_volume(path, offset, duration)
                if mean is not None:
                    music_gains[index] = gain_for_target(mean)
            return clip_gains, music_gains

        self._start_task(
            "볼륨 자동 맞춤",
            task,
            self._normalize_ready,
            on_failed=self._normalize_failed,
        )

    def _normalize_failed(self, message: str):
        self.normalize_button.setEnabled(True)
        self.statusBar().showMessage(f"볼륨 자동 맞춤 실패: {message}")

    def _normalize_ready(self, result):
        clip_gains, music_gains = result
        self._apply_normalized_volumes(clip_gains, music_gains)
        self.normalize_button.setEnabled(True)
        self.statusBar().showMessage(
            f"볼륨 자동 맞춤 완료 (클립 {len(clip_gains)}개, "
            f"음악 {len(music_gains)}개)",
            5000,
        )

    def _apply_normalized_volumes(
        self,
        clip_gains: dict,
        music_gains: dict,
    ):
        for uid, gain in clip_gains.items():
            clip = self._clips.get(uid)
            if clip is not None:
                clip.volume = gain
        for index, gain in music_gains.items():
            self.audio_controls.set_music_volume(index, gain)
        self._refresh_clip_views()
