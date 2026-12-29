"""nt transcribe 的验收测试：切片计划、真实上传、断点续传、报错信息。"""

from __future__ import annotations

import array
import email
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

from note_transcription import asr
from note_transcription.asr import AsrError
from note_transcription.cli import main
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
from tests.http_support import start_server, stop_server

TEST_KEY = "sk-fake-local-test-key-9876543210"


class FakeAsr:
    """记录每次上传，按脚本返回结果或错误状态。"""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.fail_from: int | None = None
        self.reply: str | None = None
        self.words: list | None = None
        self.active = 0
        self.peak = 0
        self.lock = threading.Lock()

    def arrive(self) -> int:
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            return len(self.requests)

    def leave(self) -> None:
        with self.lock:
            self.active -= 1


FAKE = FakeAsr()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        body = self.rfile.read(int(self.headers["Content-Length"]))
        head = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
        message = email.message_from_bytes(head + body, policy=email_policy)

        def field(name: str):
            for part in message.iter_parts():
                if part.get_param("name", header="content-disposition") == name:
                    return part
            return None

        fields = {"model": field("model"), "file": field("file")}
        if fields["model"] is None or fields["file"] is None:
            self._respond(400, {"message": "缺少 model 或 file 字段"})
            return
        FAKE.arrive()
        try:
            FAKE.requests.append(
                {
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "model": fields["model"].get_content().strip(),
                    "filename": fields["file"].get_param("filename", header="content-disposition"),
                    "mime": fields["file"].get_content_type(),
                    "audio": fields["file"].get_content(),
                    "response_format": field("response_format").get_content().strip() if field("response_format") else None,
                    "granularity": field("timestamp_granularities[]").get_content().strip() if field("timestamp_granularities[]") else None,
                }
            )
            index = len(FAKE.requests)
            threading.Event().wait(0.15)
            if FAKE.fail_from is not None and index >= FAKE.fail_from:
                self._respond(503, {"message": "模拟限流故障"})
                return
            payload = {"text": FAKE.reply or f"第{index}段 转写结果"}
            if FAKE.words is not None:
                payload["words"] = FAKE.words
            self._respond(200, payload)
        finally:
            FAKE.leave()

    def _respond(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


ENCODERS_WITH_LAME = (
    "  A....D libmp3lame           libmp3lame MP3 (MPEG audio layer 3) (codec mp3)\n"
    "  A....D pcm_s16le            PCM signed 16-bit little-endian (codec pcm_s16le)\n"
)
ENCODERS_WITHOUT_LAME = (
    "  A....D pcm_s16le            PCM signed 16-bit little-endian (codec pcm_s16le)\n"
)


def ffmpeg(*args: str) -> None:
    subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", *args], check=True, capture_output=True)


def decode_samples(data: bytes) -> array.array:
    """把上传用的切片字节解码成采样，不假设容器格式。"""
    result = subprocess.run(
        [shutil.which("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error",
         "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", "16000", "pipe:1"],
        input=data,
        capture_output=True,
        check=True,
    )
    samples = array.array("h")
    samples.frombytes(result.stdout)
    return samples


def make_video(target: Path, loud: int, quiet: int, rounds: int) -> None:
    """交替生成说话段和静音段，配上视频轨，做成真实素材。"""
    sources: list[str] = []
    for _ in range(rounds):
        sources += [f"sine=frequency=520:duration={loud}", f"aevalsrc=0:s=16000:d={quiet}"]
    flags: list[str] = []
    for source in sources:
        flags += ["-f", "lavfi", "-i", source]
    joined = "".join(f"[{i}:a]" for i in range(len(sources)))
    wav = target.with_suffix(".wav")
    ffmpeg(*flags, "-filter_complex", f"{joined}concat=n={len(sources)}:v=0:a=1",
           "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav))
    ffmpeg("-f", "lavfi", "-i", f"testsrc=size=320x240:rate=10:duration={len(sources) // 2 * (loud + quiet)}",
           "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-shortest", str(target))


class TranscribeTest(unittest.TestCase):
    def setUp(self) -> None:
        global FAKE
        FAKE = FakeAsr()
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-transcribe-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.server, self.server_thread = start_server(Handler)
        self.addCleanup(stop_server, self.server, self.server_thread)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        self.environ = mock.patch.dict(
            "os.environ",
            {"NT_ASR_BASE_URL": self.base_url, "NT_ASR_API_KEY": TEST_KEY},
            clear=False,
        )
        self.environ.start()
        self.addCleanup(self.environ.stop)
        cwd_patch = mock.patch("note_transcription.config.Path.cwd", return_value=self.tmp / "空目录")
        cwd_patch.start()
        self.addCleanup(cwd_patch.stop)
        # 失败重试不该真的等退避时间；单线程让上传顺序和片段顺序一致，断言才靠得住。
        sleeping = mock.patch("note_transcription.asr.time.sleep")
        sleeping.start()
        self.addCleanup(sleeping.stop)
        workers = mock.patch("note_transcription.transcribe.MAX_WORKERS", 1)
        workers.start()
        self.addCleanup(workers.stop)
        encoders = mock.patch(
            "note_transcription.transcribe.list_encoders", return_value=ENCODERS_WITH_LAME
        )
        encoders.start()
        self.addCleanup(encoders.stop)

    def cli(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([*args, "--data-dir", str(self.tmp)])
        return code, out.getvalue() + err.getvalue()

    def material(self, loud: int = 6, quiet: int = 2, rounds: int = 3) -> Path:
        video = self.tmp / "素材.mp4"
        make_video(video, loud, quiet, rounds)
        code, text = self.cli("import", str(video))
        self.assertEqual(code, 0, text)
        code, text = self.cli("prepare", str(video))
        self.assertEqual(code, 0, text)
        return video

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

    def test_uploads_run_concurrently(self):
        video = self.material(loud=6, quiet=2, rounds=6)
        with mock.patch("note_transcription.transcribe.MAX_WORKERS", 4):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        transcript = json.loads(
            (open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(len(transcript["segments"]), 3)
        self.assertEqual(len(FAKE.requests), len(transcript["segments"]))
        self.assertEqual(
            sorted(segment["text"] for segment in transcript["segments"]),
            sorted(f"第{index}段 转写结果" for index in range(1, len(FAKE.requests) + 1)),
        )
        self.assertGreaterEqual(FAKE.peak, 2, "并发上传没有真的并发")

    def test_opt_in_word_times_survive_chunk_offsets_and_cached_reopen(self):
        video = self.material(rounds=6)
        FAKE.reply = "先看选型。再看部署。"
        FAKE.words = [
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
                self.assertEqual(seg["text"], FAKE.reply)
                self.assertEqual(seg["sentences"][0]["start"], round(seg["start"] + 0.4, 3))
                self.assertEqual(seg["sentences"][1]["words"][-1],
                                 {"text": "部署", "start": round(seg["start"] + 4.0, 3), "end": round(seg["start"] + 4.7, 3)})
            sent = len(FAKE.requests)
            self.assertTrue(all(r["response_format"] == "verbose_json" and r["granularity"] == "word" for r in FAKE.requests))
            code, text = self.cli("transcribe", str(video))
            self.assertEqual(code, 0, text)
            self.assertEqual(len(FAKE.requests), sent, "重开不应重新上传已缓存的词级结果")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["segments"], transcript["segments"])
        with mock.patch.dict(os.environ, {"NT_ASR_WORD_TIMESTAMPS": "0"}):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["schema_version"], 2)
        self.assertEqual(len(FAKE.requests), sent * 2)
        self.assertTrue(all(r["response_format"] is None and r["granularity"] is None for r in FAKE.requests[sent:]))

    def test_missing_invalid_or_incomplete_word_times_fall_back_without_losing_text(self):
        video = self.material(rounds=1)
        FAKE.reply = "先看选型。"
        invalid = [None, [], [{"word": "先看选型", "start": 3, "end": 2}],
                   [{"word": "先看选型", "start": 0, "end": 99}],
                   [{"word": "先看选型", "start": float("nan"), "end": 2}],
                   [{"word": "先看", "start": 0, "end": 1}]]
        with mock.patch.dict(os.environ, {"NT_ASR_WORD_TIMESTAMPS": "1"}):
            for words in invalid:
                with self.subTest(words=words):
                    FAKE.words = words
                    code, text = self.cli("transcribe", str(video), "--force")
                    self.assertEqual(code, 0, text)
                    result = json.loads((open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8"))
                    self.assertEqual(result["schema_version"], 2)
                    self.assertEqual(result["segments"][0]["text"], FAKE.reply)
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
        self.assertEqual(FAKE.requests, [])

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
        self.assertEqual(FAKE.requests[0]["filename"], "chunk.wav")
        self.assertEqual(FAKE.requests[0]["mime"], "audio/wav")
        transcript = json.loads(
            (open_project(video, self.tmp).root / "transcript.json").read_text(encoding="utf-8")
        )
        self.assertEqual(transcript["upload"]["format"], "wav")

    def test_format_switch_does_not_reuse_stale_cache(self):
        video = self.material(loud=6, quiet=2, rounds=6)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        uploaded = len(FAKE.requests)

        with mock.patch(
            "note_transcription.transcribe.list_encoders", return_value=ENCODERS_WITHOUT_LAME
        ):
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertGreater(len(FAKE.requests), uploaded, "换了上传格式还复用旧缓存")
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
        self.assertEqual(FAKE.requests, [])
        self.assertFalse((self.tmp / "videos" / open_project(video, self.tmp).root.name / "transcript.json").exists())

    def test_transcribe_writes_transcript_and_reuses_cache(self):
        video = self.material()
        project = open_project(video, self.tmp)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertIn("已转写 素材.mp4", text)

        transcript = json.loads((project.root / "transcript.json").read_text(encoding="utf-8"))
        segments = transcript["segments"]
        self.assertEqual(len(segments), len(FAKE.requests))
        self.assertGreater(len(segments), 1)
        self.assertEqual(FAKE.requests[0]["auth"], f"Bearer {TEST_KEY}")
        self.assertEqual(FAKE.requests[0]["path"], "/v1/audio/transcriptions")
        self.assertEqual(FAKE.requests[0]["model"], DEFAULT_PROVIDER.model)
        self.assertEqual(FAKE.requests[0]["filename"], "chunk.mp3")
        self.assertEqual(FAKE.requests[0]["mime"], "audio/mpeg")
        self.assertEqual(segments[0]["text"], "第1段 转写结果")
        self.assertEqual(segments[0]["index"], 1)
        self.assertEqual(segments[-1]["end"], transcript["audio"]["duration_seconds"])
        self.assertEqual(transcript["provider"]["base_url"], self.base_url)
        self.assertEqual(transcript["upload"]["format"], "mp3")
        for segment in segments:
            expected = int(segment["duration"] * MP3_FORMAT.bytes_per_second)
            received = len(FAKE.requests[segment["index"] - 1]["audio"])
            self.assertAlmostEqual(received, expected, delta=expected * 0.1 + 4000)

        record = project.read_source()
        self.assertEqual(record["artifacts"]["transcript"]["file"], "transcript.json")
        self.assertEqual(record["artifacts"]["transcript"]["segments"], len(segments))
        self.assertNotIn(TEST_KEY, json.dumps(record, ensure_ascii=False))
        self.assertNotIn(TEST_KEY, text)

        uploaded = len(FAKE.requests)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        self.assertEqual(len(FAKE.requests), uploaded)
        self.assertIn("复用缓存 " + str(uploaded), text)
        self.assertIn("新上传 0", text)

    def test_transcript_carries_sentence_ranges_that_land_on_the_speech(self):
        # 素材是 4 秒有声 + 1 秒静音交替，说话起点天然已知（0/5/10/15/20），
        # 句级时间准不准就用这个量（工单 #7 的「点击句子跳转误差可接受」）。
        video = self.material(loud=4, quiet=1, rounds=8)
        FAKE.reply = "第一句话在这里说完。第二句话跟在后头说。第三句话再说一点东西。第四句话还是能说。第五句话就说完了嘛。"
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
        FAKE.reply = "这一整段一个句末标点都没有所以切不出句子"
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
        uploaded = len(FAKE.requests)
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
        self.assertEqual(len(FAKE.requests), uploaded + 1)

    def test_failed_chunk_keeps_progress_and_resumes(self):
        video = self.material()
        project = open_project(video, self.tmp)
        FAKE.fail_from = 2
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("重跑会接着这里继续", text)
        self.assertIn("模拟限流故障", text)
        self.assertFalse((project.root / "transcript.json").exists())

        cached = json.loads((project.root / ".transcribe-cache.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cached["chunks"]), 1)
        requests_after_failure = len(FAKE.requests)

        FAKE.fail_from = None
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 0, text)
        transcript = json.loads((project.root / "transcript.json").read_text(encoding="utf-8"))
        self.assertIn("复用缓存 1", text)
        self.assertEqual(len(transcript["segments"]) - 1, len(FAKE.requests) - requests_after_failure)
        self.assertEqual([segment["index"] for segment in transcript["segments"]],
                         list(range(1, len(transcript["segments"]) + 1)))

    def test_repeated_server_failure_is_reported_without_leaking_key(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        FAKE.fail_from = 1
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("重试 3 次仍失败", text)
        self.assertIn("模拟限流故障", text)
        self.assertNotIn(TEST_KEY, text)
        self.assertEqual(len(FAKE.requests), 3)

    def test_transcribe_before_prepare_says_what_to_run(self):
        video = self.tmp / "未转码.mp4"
        make_video(video, loud=4, quiet=1, rounds=1)
        code, text = self.cli("import", str(video))
        self.assertEqual(code, 0, text)
        code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("nt prepare", text)
        self.assertEqual(FAKE.requests, [])

    def test_missing_key_fails_before_any_slow_work(self):
        video = self.material(loud=6, quiet=2, rounds=2)
        import os

        os.environ.pop("NT_ASR_API_KEY", None)
        with mock.patch("note_transcription.transcribe.silence_points", wraps=silence_points) as spy:
            code, text = self.cli("transcribe", str(video))
        self.assertEqual(code, 2)
        self.assertIn("没找到转写用的 API key", text)
        self.assertEqual(spy.call_count, 0, "缺 key 时不该先跑一遍静音扫描")
        self.assertEqual(FAKE.requests, [])

    def test_service_emoji_never_reaches_transcript(self):
        video = self.material(loud=6, quiet=2, rounds=1)
        FAKE.reply = "小壁虎  🎼太可爱了😊  是吧"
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
        FAKE.reply = "🎼😊"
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
        self.assertEqual(FAKE.requests, [])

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
        self.assertGreater(len(FAKE.requests), 0)
        self.assertNotIn(TEST_KEY, text)


if __name__ == "__main__":
    unittest.main()
