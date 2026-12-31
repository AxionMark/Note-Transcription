"""工单 #40：无音轨视频不再推荐重复准备素材，引导更换带音轨的视频。"""

from note_transcription import pipeline
from note_transcription.storage import Project
from tests.workbench_support import PROJECT, WorkbenchTest


class NoAudioGuideTest(WorkbenchTest):
    def materialize_no_audio(self, prepared: bool = True) -> None:
        artifacts = {"playback": {"file": "playback.mp4"}} if prepared else {}
        self.project.write_source({
            "schema_version": 1,
            "id": PROJECT,
            "source": {"path": str(self.video), "file_name": self.video.name},
            "media": {"duration_seconds": 10.0, "has_audio": False},
            "artifacts": artifacts,
        })
        (self.project.root / "playback.mp4").write_bytes(b"fake playback")
        if (self.project.root / "note.md").exists():
            (self.project.root / "note.md").unlink()

    def test_after_prepare_and_reopen_shows_no_audio_reason_and_reselect(self):
        self.materialize_no_audio(prepared=True)
        zh = self.text(f"/p/{PROJECT}")
        self.assertIn('data-open-import>', zh)
        self.assertIn("此视频没有音轨，无法转写", zh)
        self.assertNotIn("下一步：准备素材", zh)
        self.assertIn('data-step="transcribe" data-blocked="1" disabled', zh)
        self.assertNotIn('data-guide-step="prepare" class="is-next"', zh)

        en = self.get(f"/p/{PROJECT}", headers={"Cookie": "nt-lang=en"})[2].decode("utf-8")
        self.assertIn("This video has no audio track", en)
        self.assertIn("Choose another video", en)
        self.assertNotIn("Next: prepare media", en)

    def test_before_prepare_also_offers_reselect_not_transcribe(self):
        self.materialize_no_audio(prepared=False)
        page = self.text(f"/p/{PROJECT}")
        self.assertIn("此视频没有音轨", page)
        self.assertIn('data-open-import>', page)
        self.assertIn('data-step="transcribe" data-blocked="1" disabled', page)

    def test_normal_audio_video_does_not_show_reselect_button_or_no_audio_hint(self):
        page = self.text(f"/p/{PROJECT}")
        self.assertIn('data-open-import hidden>', page)
        self.assertNotIn("此视频没有音轨", page)
        self.assertIn("下一步：转写", page)

    def test_backend_rejects_no_audio_transcribe_preview_without_network(self):
        self.materialize_no_audio(prepared=True)
        with self.assertRaises(pipeline.UserError):
            pipeline.preview("transcribe", str(self.video), self.tmp)
