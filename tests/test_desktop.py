"""桌面入口的验收测试（工单 #9）：数据目录共用、只起一个实例、退出令牌、ffmpeg 检测。

这里测的是用户看得见的东西：页面有没有退出按钮、点下去服务是不是真停了、
老项目在桌面里能不能直接打开、没装 ffmpeg 时页面上写了什么。
"""

from __future__ import annotations

import json
import shutil
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from note_transcription import desktop, storage, tools, workbench
from note_transcription.storage import Project
from tests.http_support import start_server, stop_server

PROJECT = "a3b5ecfd27bf"
FAKE_TOOL = "nt-fake-tool"
REAL_FFMPEG = "C:/ffmpeg/bin/ffmpeg.exe"


def make_fake_exe(folder: Path, name: str = FAKE_TOOL) -> None:
    """在指定目录放一个能被判成「找到了」的假可执行文件，Windows 和 POSIX 各给一种名字。"""
    folder.mkdir(parents=True, exist_ok=True)
    for path in (folder / f"{name}.exe", folder / name):
        path.write_bytes(b"@echo off\n")
        path.chmod(0o755)


class DesktopCase(unittest.TestCase):
    """起一个真的桌面会话，用完把全局状态恢复成 `nt serve` 那套。"""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-desk-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(tools.set_search_dir, tools._search_dir)
        self.addCleanup(setattr, workbench, "DESKTOP", None)
        self.session: desktop.Session | None = None

    def launch(self, base_dir: Path | None = None) -> desktop.Session:
        session = desktop.start(base_dir or self.tmp, port=0, open_browser=False)
        thread = threading.Thread(target=session.server.serve_forever, daemon=True)
        thread.start()
        self.session, self.serve_thread = session, thread
        self.addCleanup(self.stop_harness)
        return session

    def stop_harness(self) -> None:
        if self.session is None:
            return
        self.session.server.shutdown()
        self.serve_thread.join(timeout=5)
        self.session.close()

    def request(
        self, path: str, method: str = "GET", headers: dict | None = None
    ) -> tuple[int, str]:
        request = urllib.request.Request(
            self.session.url.rstrip("/") + path, method=method, headers=headers or {}
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as reply:
                return reply.status, reply.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read().decode("utf-8")


class RunFileTest(DesktopCase):
    def test_stale_record_is_dropped(self):
        record = desktop.run_file(self.tmp)
        record.write_text(json.dumps({"port": _free_port(), "pid": 1}), encoding="utf-8")
        self.assertIsNone(desktop.running_url(self.tmp))
        self.assertFalse(record.exists())

    def test_broken_record_is_dropped(self):
        record = desktop.run_file(self.tmp)
        record.write_text("not json", encoding="utf-8")
        self.assertIsNone(desktop.running_url(self.tmp))
        self.assertFalse(record.exists())

    def test_live_session_is_reused(self):
        session = self.launch()
        self.assertEqual(desktop.running_url(session.base_dir), session.url)
        self.assertTrue(desktop.alive(session.url))

    def test_run_file_holds_no_token(self):
        """端口和 pid 可以让第二个实例看见，退出令牌不能落盘。"""
        session = self.launch()
        record = json.loads(desktop.run_file(session.base_dir).read_text(encoding="utf-8"))
        self.assertEqual(set(record), {"port", "pid", "started"})
        self.assertEqual(record["port"], session.port)
        disk = "".join(
            path.read_text(encoding="utf-8", errors="ignore")
            for path in session.base_dir.rglob("*")
            if path.is_file()
        )
        self.assertNotIn(session.token, disk)


class MainReuseTest(DesktopCase):
    def test_second_launch_reopens_the_page_instead_of_starting_over(self):
        session = self.launch()
        record = desktop.run_file(session.base_dir)
        opened: list[str] = []
        printed = StringIO()
        with mock.patch.object(desktop, "open_page", opened.append):
            with redirect_stdout(printed):
                code = desktop.main(["--data-dir", str(session.base_dir)])
        self.assertEqual(code, 0)
        self.assertIn("帧记已经在跑了", printed.getvalue())
        self.assertEqual(opened, [session.url])
        # 没起第二个服务：挂着的还是原来那个会话，记录也没被改写
        self.assertIs(workbench.DESKTOP, session)
        self.assertEqual(json.loads(record.read_text(encoding="utf-8"))["port"], session.port)

    def test_launch_then_quit_from_the_command_line(self):
        """命令行起的服务，靠页面上的退出按钮停下并收走运行记录。"""
        base = self.tmp / "data"
        opened: list[str] = []
        printed = StringIO()
        with mock.patch.object(desktop, "open_page", opened.append):
            with redirect_stdout(printed):
                thread = threading.Thread(
                    target=desktop.main,
                    args=(["--data-dir", str(base), "--no-browser"],),
                    daemon=True,
                )
                thread.start()
                self.addCleanup(thread.join, 5)
                record = _wait_for_record(desktop.run_file(base))
                url = f"http://127.0.0.1:{record['port']}/"
                status, _ = _post_quit(url, "wrong")
                self.assertEqual(status, 403)
                status, _ = _post_quit(url, _quit_token(_fetch(url)))
                self.assertEqual(status, 202)
                thread.join(timeout=5)

        self.assertFalse(thread.is_alive())
        self.assertEqual(opened, [])
        self.assertFalse(desktop.run_file(base).exists())
        self.assertIsNone(workbench.DESKTOP)
        self.assertIn("帧记桌面版已启动", printed.getvalue())
        self.assertIn(str(base), printed.getvalue())


class QuitTest(DesktopCase):
    def test_page_offers_quit_with_a_token(self):
        session = self.launch()
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('id="quit"', body)
        self.assertIn("退出桌面应用", body)
        self.assertEqual(_quit_token(body), session.token)

    def test_wrong_token_is_refused_and_server_keeps_running(self):
        self.launch()
        for headers in ({}, {"X-NT-Token": "guess"}, {"X-NT-Token": ""}):
            status, body = self.request("/quit", "POST", headers)
            self.assertEqual(status, 403, headers)
            self.assertIn("退出令牌不对", body)
        self.assertEqual(self.request("/")[0], 200)

    def test_wrong_token_answer_follows_the_page_language(self):
        self.launch()
        status, body = self.request(
            "/quit", "POST", {"X-NT-Token": "guess", "Cookie": "nt-lang=en"}
        )
        self.assertEqual(status, 403)
        self.assertIn("doesn't match", body)

    def test_right_token_stops_the_local_server(self):
        session = self.launch()
        status, body = self.request("/quit", "POST", {"X-NT-Token": session.token})
        self.assertEqual(status, 202)
        self.assertIn("正在退出", body)
        self.serve_thread.join(timeout=5)
        self.assertFalse(self.serve_thread.is_alive())
        # 运行记录和端口是 main 的 finally 收的，那条路径由命令行那个用例覆盖
        session.close()
        self.assertTrue(_refused(session.url))
        self.assertFalse(desktop.run_file(session.base_dir).exists())

    def test_serve_mode_has_no_quit_affordance(self):
        """`nt serve` 还是靠 Ctrl + C：页面上没有按钮，这条路由也不认。"""
        base = Path(tempfile.mkdtemp(prefix="nt-web-"))
        self.addCleanup(shutil.rmtree, base, True)
        server, thread = start_server(workbench.serve(base, 0))
        self.addCleanup(stop_server, server, thread)
        url = f"http://127.0.0.1:{server.server_address[1]}"
        body = _fetch(url + "/")
        self.assertNotIn('id="quit"', body)
        self.assertNotIn('"quit"', body)
        status, message = _post_quit(url, "anything")
        self.assertEqual(status, 404)
        self.assertIn("没有这个地址", message)


class FfmpegNoticeTest(DesktopCase):
    def test_missing_ffmpeg_shows_where_to_put_the_exe(self):
        session = self.launch()
        with mock.patch.object(tools, "which", return_value=None):
            status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('class="warn"', body)
        self.assertIn("winget install Gyan.FFmpeg", body)
        self.assertIn(str(session.base_dir / tools.TOOL_SUBDIR), body)
        self.assertIn('id="drop"', body)

    def test_notice_is_english_when_the_page_is_english(self):
        self.launch()
        with mock.patch.object(tools, "which", return_value=None):
            _, zh = self.request("/")
            _, en = self.request("/", headers={"Cookie": "nt-lang=en"})
        self.assertIn("没找到 ffmpeg", zh)
        self.assertNotIn("没找到 ffmpeg", en)
        self.assertIn("ffmpeg isn't installed", en)

    def test_no_notice_when_ffmpeg_is_there(self):
        self.launch()
        with mock.patch.object(tools, "which", return_value=REAL_FFMPEG):
            _, body = self.request("/")
        self.assertNotIn('class="warn"', body)

    def test_help_lines_carry_the_reminder(self):
        session = self.launch()
        with mock.patch.object(tools, "which", return_value=None):
            lines = desktop.help_lines(session)
        self.assertTrue(any(tools.TOOL_SUBDIR in line for line in lines))
        with mock.patch.object(tools, "which", return_value=REAL_FFMPEG):
            self.assertFalse(any("ffmpeg" in line for line in desktop.help_lines(session)))


class FfmpegDiscoveryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-desk-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(tools.set_search_dir, tools._search_dir)

    def test_tools_dir_beside_the_data_counts(self):
        make_fake_exe(self.tmp / tools.TOOL_SUBDIR)
        found = tools.which(FAKE_TOOL, self.tmp)
        self.assertIsNotNone(found)
        self.assertEqual(Path(found).parent.name, tools.TOOL_SUBDIR)

    def test_data_dir_from_the_environment_counts(self):
        """`NT_DATA_DIR` 指到哪儿，数据目录旁边那个 tools 文件夹就在哪儿，用户不用管 PATH。"""
        make_fake_exe(self.tmp / tools.TOOL_SUBDIR)
        tools.set_search_dir(self.tmp)
        self.assertIsNotNone(tools.which(FAKE_TOOL))

    def test_path_comes_first(self):
        make_fake_exe(self.tmp / tools.TOOL_SUBDIR)
        with mock.patch.object(tools.shutil, "which", return_value="C:/Windows/ffmpeg.exe"):
            self.assertEqual(tools.which(FAKE_TOOL, self.tmp), "C:/Windows/ffmpeg.exe")

    def test_absent_tool_is_absent(self):
        tools.set_search_dir(None)
        self.assertIsNone(tools.which(FAKE_TOOL, self.tmp / "没这个目录"))
        self.assertFalse(tools.in_path(FAKE_TOOL))
        self.assertEqual(tools.describe(FAKE_TOOL, None), "missing")

    def test_missing_dirs_are_skipped(self):
        make_fake_exe(self.tmp / tools.TOOL_SUBDIR)
        for folder in tools.extra_dirs(self.tmp):
            self.assertTrue(folder.is_dir())

    def test_state_names_the_drop_folder(self):
        with mock.patch.object(tools, "which", return_value=None):
            exe, hint = desktop.ffmpeg_state(self.tmp)
        self.assertIsNone(exe)
        self.assertEqual(hint, str(self.tmp / tools.TOOL_SUBDIR))
        with mock.patch.object(tools, "which", return_value=REAL_FFMPEG):
            exe, hint = desktop.ffmpeg_state(self.tmp)
        self.assertEqual(exe, REAL_FFMPEG)
        self.assertEqual(hint, "")


class SharedDataDirTest(DesktopCase):
    def test_projects_written_by_the_cli_open_in_the_desktop(self):
        base = self.tmp / "data"
        project = Project(base / storage.VIDEO_SUBDIR / PROJECT)
        project.root.mkdir(parents=True)
        project.write_source(
            {
                "schema_version": 1,
                "id": PROJECT,
                "source": {"path": str(self.tmp / "讲座.mp4"), "file_name": "讲座.mp4"},
                "media": {"duration_seconds": 33.2},
                "artifacts": {},
            }
        )
        project.write_text("note.md", "# 讲座笔记\n\n- 要点一条 [00:12](#seg-1)\n")
        self.launch(base)
        index = self.request("/")[1]
        self.assertIn("讲座.mp4", index)
        self.assertIn(f"/p/{PROJECT}", index)
        page = self.request(f"/p/{PROJECT}")[1]
        self.assertIn("讲座笔记", page)
        self.assertIn("00:12", page)

    def test_data_dir_env_var_moves_the_whole_desktop(self):
        base = self.tmp / "elsewhere"
        with mock.patch.dict("os.environ", {storage.DATA_DIR_ENV: str(base)}):
            session = desktop.start(None, port=0, open_browser=False)
        thread = threading.Thread(target=session.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(_close_session, session, thread)
        self.assertEqual(session.base_dir, Path(base).resolve())
        self.assertTrue(base.is_dir())
        self.assertTrue(desktop.run_file(base).is_file())


def _close_session(session: desktop.Session, thread: threading.Thread) -> None:
    """`shutdown()` 只在 serve_forever 真的在跑的时候才等得到回音。"""
    workbench.DESKTOP = None
    session.server.shutdown()
    thread.join(timeout=5)
    session.close()


def _quit_token(body: str) -> str:
    boot = body.split("window.NT=", 1)[1].split(";</script>", 1)[0]
    return json.loads(boot)["quit"]


def _post_quit(url: str, token: str) -> tuple[int, str]:
    request = urllib.request.Request(url.rstrip("/") + "/quit", method="POST")
    request.add_header("X-NT-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.read().decode("utf-8")


def _fetch(url: str, method: str = "GET") -> str:
    request = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.read().decode("utf-8")


def _wait_for_record(record: Path, timeout: float = 10.0) -> dict:
    while timeout > 0:
        if record.is_file():
            return json.loads(record.read_text(encoding="utf-8"))
        threading.Event().wait(0.05)
        timeout -= 0.05
    raise AssertionError(f"{record} 没出现，桌面入口没起来")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _refused(url: str) -> bool:
    _, _, rest = url[len("http://") :].partition(":")
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex((desktop.HOST, int(rest.rstrip("/")))) != 0


if __name__ == "__main__":
    unittest.main()
