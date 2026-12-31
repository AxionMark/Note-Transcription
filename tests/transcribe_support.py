"""nt transcribe 的验收测试：切片计划、真实上传、断点续传、报错信息。"""

from __future__ import annotations

import array
import email
import io
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

from note_transcription.cli import main
from tests.http_support import start_server, stop_server
from tests.provider_support import isolate_providers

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
        self.wait_for_overlap = False
        self.overlap = threading.Event()

    def arrive(self, request: dict) -> int:
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            if self.active > 1:
                self.overlap.set()
            self.requests.append(request)
            return len(self.requests)

    def leave(self) -> None:
        with self.lock:
            self.active -= 1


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
        fake = self.server.fake
        index = fake.arrive(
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
        try:
            if fake.wait_for_overlap:
                fake.overlap.wait(timeout=3)
            if fake.fail_from is not None and index >= fake.fail_from:
                self._respond(503, {"message": "模拟限流故障"})
                return
            payload = {"text": fake.reply or f"第{index}段 转写结果"}
            if fake.words is not None:
                payload["words"] = fake.words
            self._respond(200, payload)
        finally:
            fake.leave()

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


class TranscribeCase(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeAsr()
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-transcribe-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.server, self.server_thread = start_server(Handler)
        self.addCleanup(stop_server, self.server, self.server_thread)
        self.server.fake = self.fake
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        isolate_providers(
            self, self.tmp / "空目录",
            NT_ASR_BASE_URL=self.base_url, NT_ASR_API_KEY=TEST_KEY,
        )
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
