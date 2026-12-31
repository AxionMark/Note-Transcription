from __future__ import annotations

import json
import os
import unittest
from dataclasses import replace
from unittest import mock

from note_transcription import asr
from note_transcription.asr import AsrError
from note_transcription.config import DEFAULT_PROVIDER
from note_transcription.storage import open_project
from note_transcription.transcribe import (
    MP3_FORMAT,
    WAV_FORMAT,
    Chunk,
    chunk_bytes,
    plan_chunks,
    silence_points,
)
from tests.transcribe_support import TranscribeCase, ENCODERS_WITHOUT_LAME, ffmpeg, decode_samples


class ChunkPlanTest(unittest.TestCase):
    def test_plan_cuts_at_silence_and_stays_contiguous(self):
        chunks = plan_chunks(44.0, [10.5, 21.5, 32.5, 43.5], 3600.0)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].start, 0.0)
        self.assertEqual(chunks[-1].end, 44.0)
        self.assertAlmostEqual(chunks[0].end, 21.5, places=1)
        for previous, current in zip(chunks, chunks[1:]):
            self.assertEqual(previous.end, current.start)
            self.assertGreaterEqual(current.duration, 8.0)

    def test_plan_without_silence_uses_fixed_step(self):
        chunks = plan_chunks(90.0, [], 3600.0)
        self.assertEqual([chunk.end for chunk in chunks], [25.0, 50.0, 75.0, 90.0])

    def test_plan_respects_provider_second_cap(self):
        chunks = plan_chunks(120.0, [], 30.0)
        self.assertTrue(all(chunk.duration <= 30.0 for chunk in chunks))

    def test_distant_silence_does_not_steal_the_granularity(self):
        # 只有一个 120 秒处的静音时，宁可切在 25 秒，也不做出一段 120 秒的片段。
        chunks = plan_chunks(200.0, [120.0], 3600.0)
        self.assertLessEqual(max(chunk.duration for chunk in chunks), 25.0 + 0.001)
        self.assertEqual(chunks[-1].end, 200.0)

    def test_short_tail_still_gets_a_cut(self):
        # 真机踩到的：33 秒素材里静音都在尾巴上，旧逻辑会整段不切，时间戳等于没用。
        chunks = plan_chunks(33.227, [30.147, 32.234], 3600.0)
        self.assertEqual(len(chunks), 2)
        self.assertTrue(all(chunk.duration >= 8.0 for chunk in chunks))

    def test_audio_too_short_for_two_chunks_stays_whole(self):
        chunks = plan_chunks(12.0, [6.0], 3600.0)
        self.assertEqual([(chunk.start, chunk.end) for chunk in chunks], [(0.0, 12.0)])


class ChunkUploadTest(TranscribeCase):
    def test_uploads_run_concurrently(self):
        self.fake.wait_for_overlap = True
        video = self.material(loud=6, quiet=2, rounds=6)
        with mock.patch("note_transcription.transcribe.MAX_WORKERS", 4):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        transcript = json.loads(
            (open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(len(transcript["segments"]), 3)
        self.assertEqual(len(self.fake.requests), len(transcript["segments"]))
        self.assertEqual(
            sorted(segment["text"] for segment in transcript["segments"]),
            sorted(f"第{index}段 转写结果" for index in range(1, len(self.fake.requests) + 1)),
        )
        self.assertGreaterEqual(self.fake.peak, 2, "并发上传没有真的并发")

    def test_opt_in_word_times_survive_chunk_offsets_and_cached_reopen(self):
        video = self.material(rounds=6)
        self.fake.reply = "先看选型。再看部署。"
        self.fake.words = [
            {"word": "先看", "start": 0.4, "end": 1.0},
            {"word": "选型", "start": 1.1, "end": 1.7},
            {"word": "再看", "start": 3.3, "end": 3.7},
            {"word": "部署", "start": 4.0, "end": 4.7},
        ]
        path = open_project(video, self.tmp).root / "transcript.json"
        with mock.patch.dict(os.environ, {"NT_ASR_WORD_TIMESTAMPS": "1"}):
            code, text = self.cli("transcribe", str(video))
            self.assertEqual(code, 0, text)
            transcript = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(transcript["schema_version"], 3)
            self.assertGreater(len(transcript["segments"]), 1)
            for seg in transcript["segments"]:
                self.assertEqual(seg["text"], self.fake.reply)
                self.assertEqual(seg["sentences"][0]["start"], round(seg["start"] + 0.4, 3))
                self.assertEqual(seg["sentences"][1]["words"][-1],
                                 {"text": "部署", "start": round(seg["start"] + 4.0, 3), "end": round(seg["start"] + 4.7, 3)})
            sent = len(self.fake.requests)
            self.assertTrue(all(r["response_format"] == "verbose_json" and r["granularity"] == "word" for r in self.fake.requests))
            code, text = self.cli("transcribe", str(video))
            self.assertEqual(code, 0, text)
            self.assertEqual(len(self.fake.requests), sent, "重开不应重新上传已缓存的词级结果")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["segments"], transcript["segments"])
        with mock.patch.dict(os.environ, {"NT_ASR_WORD_TIMESTAMPS": "0"}):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["schema_version"], 2)
        self.assertEqual(len(self.fake.requests), sent * 2)
        self.assertTrue(all(r["response_format"] is None and r["granularity"] is None for r in self.fake.requests[sent:]))

    def test_missing_invalid_or_incomplete_word_times_fall_back_without_losing_text(self):
        video = self.material(rounds=1)
        self.fake.reply = "先看选型。"
        invalid = [None, [], [{"word": "先看选型", "start": 3, "end": 2}],
                   [{"word": "先看选型", "start": 0, "end": 99}],
                   [{"word": "先看选型", "start": float("nan"), "end": 2}],
                   [{"word": "先看", "start": 0, "end": 1}]]
        with mock.patch.dict(os.environ, {"NT_ASR_WORD_TIMESTAMPS": "1"}):
            for words in invalid:
                with self.subTest(words=words):
                    self.fake.words = words
                    code, text = self.cli("transcribe", str(video), "--force")
                    self.assertEqual(code, 0, text)
                    result = json.loads((open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8"))
                    self.assertEqual(result["schema_version"], 2)
                    self.assertEqual(result["segments"][0]["text"], self.fake.reply)
                    self.assertNotIn("words", result["segments"][0]["sentences"][0])

    def test_chunk_seek_lands_at_the_right_time(self):
        # 前 10 秒有声、后 10 秒静音，取错位置的话时间戳会整体偏移。
        wav = self.tmp / "分段.wav"
        ffmpeg(
            "-f", "lavfi", "-i", "sine=frequency=700:duration=10",
            "-f", "lavfi", "-i", "aevalsrc=0:s=16000:d=10",
            "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav),
        )
        for fmt in (MP3_FORMAT, WAV_FORMAT):
            with self.subTest(格式=fmt.name):
                loud = decode_samples(chunk_bytes(wav, Chunk(1, 2.0, 7.0), fmt))
                quiet = decode_samples(chunk_bytes(wav, Chunk(2, 11.0, 16.0), fmt))
                self.assertAlmostEqual(len(loud) / 16000, 5.0, delta=0.1)
                self.assertGreater(max(abs(sample) for sample in loud), 2000)
                self.assertLess(max(abs(sample) for sample in quiet), 8)

    def test_non_ascii_key_fails_with_a_clear_message(self):
        provider = replace(DEFAULT_PROVIDER, base_url=self.base_url)
        with self.assertRaises(AsrError) as caught:
            asr.transcribe(
                provider,
                "本地写法的密钥",
                b"RIFFfake-wav",
                "chunk.mp3",
                "audio/mpeg",
                timeout=5,
                attempts=3,
                sleep=lambda _seconds: None,
            )
        self.assertIn("装不下", str(caught.exception))
        self.assertEqual(self.fake.requests, [])

    def test_mp3_chunks_cost_much_less_than_wav(self):
        video = self.material(loud=6, quiet=2, rounds=4)
        audio = open_project(video, self.tmp).root / "audio.wav"
        chunk = Chunk(1, 0.0, 12.0)
        packed = chunk_bytes(audio, chunk, MP3_FORMAT)
        raw = chunk_bytes(audio, chunk, WAV_FORMAT)
        # 切片字节率要和常量对得上，否则服务商单次上限和流量预估都是算错的。
        self.assertLess(abs(len(raw) / chunk.duration - WAV_FORMAT.bytes_per_second), 500)
        self.assertLess(abs(len(packed) / chunk.duration - MP3_FORMAT.bytes_per_second), 800)
        self.assertLess(len(packed), len(raw) / 3)

    def test_falls_back_to_wav_without_lame(self):
        video = self.material(loud=6, quiet=2, rounds=6)
        with mock.patch(
            "note_transcription.transcribe.list_encoders", return_value=ENCODERS_WITHOUT_LAME
        ):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertIn("wav 未压缩", text)
        self.assertEqual(self.fake.requests[0]["filename"], "chunk.wav")
        self.assertEqual(self.fake.requests[0]["mime"], "audio/wav")
        transcript = json.loads(
            (open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8")
        )
        self.assertEqual(transcript["upload"]["format"], "wav")

    def test_format_switch_does_not_reuse_stale_cache(self):
        video = self.material(loud=6, quiet=2, rounds=6)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        uploaded = len(self.fake.requests)

        with mock.patch(
            "note_transcription.transcribe.list_encoders", return_value=ENCODERS_WITHOUT_LAME
        ):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertGreater(len(self.fake.requests), uploaded, "换了上传格式还复用旧缓存")
        self.assertIn("复用缓存 0", text)

    def test_silence_points_land_inside_the_gaps(self):
        video = self.material(loud=6, quiet=2, rounds=2)
        audio = open_project(video, self.tmp).root / "audio.wav"
        points = silence_points(audio)
        self.assertTrue(points, "静音扫描没找到任何切点")
        self.assertTrue(all(0.0 < point < 16.0 for point in points))
        for expected in (7.0, 15.0):
            self.assertTrue(
                any(abs(point - expected) < 0.8 for point in points),
                f"切点应落在 {expected} 秒附近的静音里，实际是 {points}",
            )

    def test_silence_scanned_once_per_run(self):
        video = self.material(loud=6, quiet=2, rounds=3)
        with mock.patch("note_transcription.transcribe.silence_points", wraps=silence_points) as spy:
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        # 两遍是故意的：切片用严阈值，句级对齐用松阈值。都不许按片段重复扫。
        self.assertEqual(spy.call_count, 2, "静音扫描很慢，一次转写每档只能跑一遍")
