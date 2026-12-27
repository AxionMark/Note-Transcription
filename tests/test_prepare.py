"""转码功能的验收测试：真实 ffmpeg 生成素材，检查产物能不能播、能不能转写。"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from note_transcription.cli import main
from note_transcription.storage import project_id


def ffprobe_json(target: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(target),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(result.stdout)


def streams(payload: dict, kind: str) -> list[dict]:
    return [s for s in payload["streams"] if s.get("codec_type") == kind]


class PrepareTest(unittest.TestCase):
    def setUp(self) -> None:
        if shutil.which("ffmpeg") is None:
            self.skipTest("本机没有 ffmpeg")
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-prepare-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data_dir = self.tmp / "data"
        self.root = self.data_dir / "videos"

    def make(
        self, name: str, video_codec: str, audio_codec: str = "aac", pix_fmt: str | None = None
    ) -> Path:
        target = self.tmp / name
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", video_codec, "-c:a", audio_codec, "-shortest",
        ]
        if pix_fmt:
            cmd += ["-pix_fmt", pix_fmt]
        cmd.append(str(target))
        subprocess.run(cmd, check=True)
        return target

    def import_and_prepare(self, video: Path) -> Path:
        self.assertEqual(main(["import", str(video), "--data-dir", str(self.data_dir)]), 0)
        self.assertEqual(main(["prepare", str(video), "--data-dir", str(self.data_dir)]), 0)
        return self.data_dir / "videos" / project_id(video)

    def record(self, project_root: Path) -> dict:
        return json.loads((project_root / "source.json").read_text(encoding="utf-8"))

    def test_mkv_becomes_browser_safe_mp4_and_wav(self):
        video = self.make("素材.mkv", "mpeg4")
        project_root = self.import_and_prepare(video)

        playback = ffprobe_json(project_root / "playback.mp4")
        self.assertIn("mp4", playback["format"]["format_name"])
        self.assertEqual(streams(playback, "video")[0]["codec_name"], "h264")
        self.assertEqual(streams(playback, "audio")[0]["codec_name"], "aac")

        wav = ffprobe_json(project_root / "audio.wav")
        audio = streams(wav, "audio")[0]
        self.assertEqual(audio["codec_name"], "pcm_s16le")
        self.assertEqual(int(audio["sample_rate"]), 16000)
        self.assertEqual(int(audio["channels"]), 1)

        entry = self.record(project_root)["artifacts"]
        self.assertEqual(entry["playback"]["file"], "playback.mp4")
        self.assertEqual(entry["playback"]["video_mode"], "libx264")
        self.assertEqual(entry["audio"]["file"], "audio.wav")
        self.assertEqual(entry["audio"]["size_bytes"], (project_root / "audio.wav").stat().st_size)

    def test_h264_source_copies_video_stream(self):
        video = self.make("素材.mp4", "libx264", pix_fmt="yuv420p")
        project_root = self.import_and_prepare(video)
        self.assertEqual(self.record(project_root)["artifacts"]["playback"]["video_mode"], "copy")
        self.assertEqual(
            streams(ffprobe_json(project_root / "playback.mp4"), "video")[0]["codec_name"], "h264"
        )

    def test_browser_unsafe_pixel_format_is_reencoded(self):
        video = self.make("444.mp4", "libx264", pix_fmt="yuv444p")
        project_root = self.import_and_prepare(video)
        self.assertEqual(self.record(project_root)["artifacts"]["playback"]["video_mode"], "libx264")
        self.assertEqual(
            streams(ffprobe_json(project_root / "playback.mp4"), "video")[0]["pix_fmt"], "yuv420p"
        )

    def test_second_run_skips_and_deleted_output_is_rebuilt(self):
        video = self.make("素材.mov", "libx264")
        project_root = self.import_and_prepare(video)
        first_size = (project_root / "playback.mp4").stat().st_size

        main(["prepare", str(video), "--data-dir", str(self.data_dir)])

        (project_root / "playback.mp4").unlink()
        self.assertEqual(main(["prepare", str(video), "--data-dir", str(self.data_dir)]), 0)
        self.assertGreater((project_root / "playback.mp4").stat().st_size, 0)
        self.assertEqual((project_root / "playback.mp4").stat().st_size, first_size)

    def test_prepare_before_import_writes_nothing(self):
        video = self.make("未导入.mp4", "libx264")
        code = main(["prepare", str(video), "--data-dir", str(self.data_dir)])
        self.assertEqual(code, 2)
        self.assertFalse(self.data_dir.joinpath("videos").exists())

    def test_silent_video_keeps_no_stale_wav(self):
        video = self.tmp / "静音.mp4"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15:duration=1",
                "-c:v", "libx264", str(video),
            ],
            check=True,
        )
        project_root = self.import_and_prepare(video)
        entry = self.record(project_root)["artifacts"]
        self.assertIsNone(entry["audio"])
        self.assertFalse((project_root / "audio.wav").exists())


if __name__ == "__main__":
    unittest.main()
