from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from note_transcription.config import DEFAULT_PROVIDER
from note_transcription.storage import open_project
from note_transcription.transcribe import MP3_FORMAT, silence_points
from tests.transcribe_support import TranscribeCase, TEST_KEY, make_video


class TranscribeTest(TranscribeCase):
    def test_dry_run_uploads_nothing(self):
        video = self.material()
        code, text = self.cli("transcribe", str(video), "--dry-run")
        self.assertEqual(code, 0, text)
        self.assertIn("只出计划，没有联网", text)
        self.assertIn("静音点优先", text)
        self.assertIn("mp3 48k", text)
        self.assertIn(f"上传到    {self.base_url}/audio/transcriptions", text)
        self.assertIn(self.base_url, text)
        self.assertIn("自定义服务", text)
        self.assertEqual(self.fake.requests, [])
        self.assertFalse((self.tmp / "videos" / open_project(video, self.tmp).root.name / "transcript.json").exists())

    def test_transcribe_writes_transcript_and_reuses_cache(self):
        video = self.material()
        project = open_project(video, self.tmp)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertIn("已转写 素材.mp4", text)

        transcript = json.loads((project.root / "transcript.json").read_text(encoding="utf-8"))
        segments = transcript["segments"]
        self.assertEqual(len(segments), len(self.fake.requests))
        self.assertGreater(len(segments), 1)
        self.assertEqual(self.fake.requests[0]["auth"], f"Bearer {TEST_KEY}")
        self.assertEqual(self.fake.requests[0]["path"], "/v1/audio/transcriptions")
        self.assertEqual(self.fake.requests[0]["model"], DEFAULT_PROVIDER.model)
        self.assertEqual(self.fake.requests[0]["filename"], "chunk.mp3")
        self.assertEqual(self.fake.requests[0]["mime"], "audio/mpeg")
        self.assertEqual(segments[0]["text"], "第1段 转写结果")
        self.assertEqual(segments[0]["index"], 1)
        self.assertEqual(segments[-1]["end"], transcript["audio"]["duration_seconds"])
        self.assertEqual(transcript["provider"]["base_url"], self.base_url)
        self.assertEqual(transcript["upload"]["format"], "mp3")
        for segment in segments:
            expected = int(segment["duration"] * MP3_FORMAT.bytes_per_second)
            received = len(self.fake.requests[segment["index"] - 1]["audio"])
            self.assertAlmostEqual(received, expected, delta=expected * 0.1 + 4000)

        record = project.read_source()
        self.assertEqual(record["artifacts"]["transcript"]["file"], "transcript.json")
        self.assertEqual(record["artifacts"]["transcript"]["segments"], len(segments))
        self.assertNotIn(TEST_KEY, json.dumps(record, ensure_ascii=False))
        self.assertNotIn(TEST_KEY, text)

        uploaded = len(self.fake.requests)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.fake.requests), uploaded)
        self.assertIn("复用缓存 " + str(uploaded), text)
        self.assertIn("新上传 0", text)

    def test_transcript_carries_sentence_ranges_that_land_on_the_speech(self):
        # 素材是 4 秒有声 + 1 秒静音交替，说话起点天然已知（0/5/10/15/20），
        # 句级时间准不准就用这个量（工单 #7 的「点击句子跳转误差可接受」）。
        video = self.material(loud=4, quiet=1, rounds=8)
        self.fake.reply = "第一句话在这里说完。第二句话跟在后头说。第三句话再说一点东西。第四句话还是能说。第五句话就说完了嘛。"
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)

        transcript = json.loads((open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8"))
        self.assertEqual(transcript["schema_version"], 2)
        sentences = [item for seg in transcript["segments"] for item in seg["sentences"]]
        self.assertEqual([item["id"] for item in sentences], list(range(1, len(sentences) + 1)))
        self.assertEqual(
            [item["text"] for item in sentences[:5]],
            [
                "第一句话在这里说完。",
                "第二句话跟在后头说。",
                "第三句话再说一点东西。",
                "第四句话还是能说。",
                "第五句话就说完了嘛。",
            ],
        )
        for item, spoken_at in zip(sentences[:5], (0.0, 5.0, 10.0, 15.0, 20.0)):
            self.assertAlmostEqual(item["start"], spoken_at, delta=1.0, msg=f"第 {item['id']} 句跳到 {item['start']}")
        for seg in transcript["segments"]:
            self.assertEqual(seg["sentences"][0]["seg"], seg["index"])
            for item in seg["sentences"]:
                self.assertLessEqual(seg["start"], item["start"])
                self.assertLess(item["start"], item["end"])
                self.assertLessEqual(item["end"], seg["end"])

    def test_unsegmentable_text_gives_one_sentence_per_chunk(self):
        video = self.material()
        self.fake.reply = "这一整段一个句末标点都没有所以切不出句子"
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        transcript = json.loads((open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8"))
        for seg in transcript["segments"]:
            self.assertEqual(len(seg["sentences"]), 1)
            self.assertEqual((seg["sentences"][0]["start"], seg["sentences"][0]["end"]), (seg["start"], seg["end"]))

    def test_changed_audio_with_same_size_and_mtime_is_uploaded_again(self):
        video = self.material(rounds=1)
        audio = open_project(video, self.tmp).root / "audio.wav"
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        uploaded = len(self.fake.requests)
        self.assertEqual(uploaded, 1)

        before = audio.stat()
        changed = bytearray(audio.read_bytes())
        # 改动 PCM 样本的高字节，保留 WAV 文件头、时长和大小。
        offset = changed.index(b"data") + 8
        for index in range(offset + 1, len(changed), 2):
            changed[index] ^= 1
        audio.write_bytes(changed)
        os.utime(audio, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = audio.stat()
        self.assertEqual((after.st_size, after.st_mtime_ns), (before.st_size, before.st_mtime_ns))

        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertIn("复用缓存 0", text)
        self.assertEqual(len(self.fake.requests), uploaded + 1)

    def test_failed_chunk_keeps_progress_and_resumes(self):
        video = self.material()
        project = open_project(video, self.tmp)
        self.fake.fail_from = 2
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("重跑会接着这里继续", text)
        self.assertIn("模拟限流故障", text)
        self.assertFalse((project.root / "transcript.json").exists())

        cached = json.loads((project.root / ".transcribe-cache.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cached["chunks"]), 1)
        requests_after_failure = len(self.fake.requests)

        self.fake.fail_from = None
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        transcript = json.loads((project.root / "transcript.json").read_text(encoding="utf-8"))
        self.assertIn("复用缓存 1", text)
        self.assertEqual(len(transcript["segments"]) - 1, len(self.fake.requests) - requests_after_failure)
        self.assertEqual([segment["index"] for segment in transcript["segments"]],
                         list(range(1, len(transcript["segments"]) + 1)))

    def test_repeated_server_failure_is_reported_without_leaking_key(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        self.fake.fail_from = 1
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("重试 3 次仍失败", text)
        self.assertIn("模拟限流故障", text)
        self.assertNotIn(TEST_KEY, text)
        self.assertEqual(len(self.fake.requests), 3)

    def test_transcribe_before_prepare_says_what_to_run(self):
        video = self.tmp / "未转码.mp4"
        make_video(video, loud=4, quiet=1, rounds=1)
        code, text = self.cli("import", str(video))
        self.assertEqual(code, 0, text)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("nt prepare", text)
        self.assertEqual(self.fake.requests, [])

    def test_missing_key_fails_before_any_slow_work(self):
        video = self.material(loud=6, quiet=2, rounds=2)
        import os

        os.environ.pop("NT_ASR_API_KEY", None)
        with mock.patch("note_transcription.transcribe.silence_points", wraps=silence_points) as spy:
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("没找到转写用的 API key", text)
        self.assertEqual(spy.call_count, 0, "缺 key 时不该先跑一遍静音扫描")
        self.assertEqual(self.fake.requests, [])

    def test_service_emoji_never_reaches_transcript(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        self.fake.reply = "小壁虎  🎼太可爱了😊  是吧"
        code, text = self.cli("transcribe", str(video), "--force")
        self.assertEqual(code, 0, text)
        segment = json.loads(
            (open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8")
        )["segments"][0]
        self.assertEqual(segment["text"], "小壁虎 太可爱了 是吧")
        self.assertNotIn("🎼", text)
        self.assertNotIn("😊", text)

    def test_chunk_of_only_emoji_counts_as_empty(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        self.fake.reply = "🎼😊"
        code, text = self.cli("transcribe", str(video), "--force")
        self.assertEqual(code, 0, text)
        self.assertIn("空白 1", text)
        segment = json.loads(
            (open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8")
        )["segments"][0]
        self.assertEqual(segment["text"], "")

    def test_missing_key_lists_every_config_location_checked(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        import os

        for name in DEFAULT_PROVIDER.key_names:
            os.environ.pop(name, None)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("没找到转写用的 API key", text)
        # 报出查过的位置，用户才知道该把 key 放进哪一个
        self.assertIn(str(self.tmp / "空目录" / ".env"), text)
        self.assertIn(str(self.tmp / ".env"), text)
        self.assertIn("文件不存在", text)
        # 用 pip 装的用户手上不一定有 .env.example，得直接说写哪一行
        self.assertIn(f"{DEFAULT_PROVIDER.key_names[0]}=sk-你的key", text)
        self.assertEqual(self.fake.requests, [])

    def test_key_in_data_dir_works_from_any_directory(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        import os

        for name in DEFAULT_PROVIDER.key_names:
            os.environ.pop(name, None)
        (self.tmp / ".env").write_text(f"NT_ASR_API_KEY={TEST_KEY}\n", encoding="utf-8")
        # Path.cwd 已被打补丁成一个空目录，此时只有数据目录的 .env 能生效
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertIn("数据目录", text)
        self.assertIn(str(self.tmp / ".env"), text)
        self.assertGreater(len(self.fake.requests), 0)
        self.assertNotIn(TEST_KEY, text)


if __name__ == "__main__":
    unittest.main()
