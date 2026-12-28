"""界面中英切换的验收测试（工单 #8 / #11）。

对应工单的四条验收标准：选过语言刷新后保持、工作台操作与状态提示不中英夹生、
笔记正文和转写内容跟着视频语言走、中文模式现有流程继续可用。
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import string
import unittest
import urllib.error
import urllib.request

from note_transcription import i18n, jobs, pipeline, workbench
from tests.test_jobs import JobTest
from tests.test_workbench import PROJECT, SEGMENTS, SENTENCE_SEGMENTS, WorkbenchTest

SOURCE_KEYS = re.compile(r"[\"']([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)[\"']")
GROUPS = {key.split(".")[0] for key in i18n.COPY}
FILES = re.compile(r"\.(?:md|json|wav|mp4|txt|html|css|js|py)$")


def opener(follow_redirects: bool = True):
    """带 cookie jar 的 opener：点一次语言开关后，后续请求自己带上了 cookie，跟浏览器一样。"""
    jar = http.cookiejar.CookieJar()
    handlers: list = [urllib.request.HTTPCookieProcessor(jar)]
    if not follow_redirects:
        handlers.append(StopRedirect())
    return urllib.request.build_opener(*handlers), jar


class StopRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003 - 只为看到 303
        return None


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


class CopyTableTest(unittest.TestCase):
    def test_every_key_has_two_filled_forms(self):
        for key, pair in i18n.COPY.items():
            self.assertIsInstance(pair, tuple, key)
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(all(isinstance(value, str) and value.strip() for value in pair), key)

    def test_placeholders_match_between_languages(self):
        for key, (zh, en) in i18n.COPY.items():
            self.assertEqual(fields(zh), fields(en), f"{key} 的占位符对不上")

    def test_no_key_left_untranslated(self):
        same = [key for key, (zh, en) in i18n.COPY.items() if zh == en]
        self.assertEqual(same, [], "这些键没翻，或者不该进表")

    def copy_keys_in_code(self) -> set[str]:
        """代码里出现过的文案键字面量（i18n.py 自己的表和文件名一样的字面量除外）。"""
        import pathlib

        root = pathlib.Path(workbench.__file__).parent
        found: set[str] = set()
        for source in [*(root / "workbench.py").parent.glob("*.py"), root / "web" / "app.js"]:
            if source.name == "i18n.py":
                continue
            for key in SOURCE_KEYS.findall(source.read_text(encoding="utf-8")):
                if key.split(".")[0] in GROUPS and not FILES.search(key):
                    found.add(key)
        return found

    def test_no_dead_copy(self):
        # 调用点写错键名也会在这里露出来：那行文案就再没人用了，
        # 不然要等页面请求撞上 KeyError 才发现。
        used = self.copy_keys_in_code()
        self.assertEqual(sorted(key for key in i18n.COPY if key not in used), [])

    def test_every_referenced_key_exists(self):
        for key in sorted(self.copy_keys_in_code()):
            self.assertIn(key, i18n.COPY, f"{key} 没有定义")

    def test_brand_stays_frame_note(self):
        self.assertEqual(i18n.BRAND, "帧记")
        self.assertIn("帧记", i18n.t("title.index", "en"))
        self.assertIn("帧记", i18n.t("probe.no_video", "en", name="a.mp4"))


class ResolveTest(unittest.TestCase):
    def test_only_known_values_pass_resolve(self):
        for raw in (None, "", "fr", "ZH", "en-US"):
            self.assertEqual(i18n.resolve(raw), "zh", raw)
        self.assertEqual(i18n.resolve("en"), "en")

    def test_cookie_wins_over_browser_language(self):
        self.assertEqual(i18n.from_request("en", "zh-CN"), "en")
        self.assertEqual(i18n.from_request("zh", "en-US"), "zh")

    def test_first_visit_follows_accept_language(self):
        self.assertEqual(i18n.from_request(None, "en-US,en;q=0.9,zh-CN;q=0.8"), "en")
        self.assertEqual(i18n.from_request(None, "ja"), "zh")
        self.assertEqual(i18n.from_request(None, None), "zh")

    def test_unusable_cookie_falls_back_to_browser(self):
        self.assertEqual(i18n.from_request("de", "en"), "en")

    def test_client_copy_only_carries_client_keys(self):
        copy = i18n.client_copy("en")
        self.assertTrue(copy)
        self.assertTrue(all(key.startswith("js.") for key in copy))
        self.assertEqual(copy["js.uploading"], "Uploading {pct}%")
        self.assertEqual(i18n.client_copy("zh")["js.uploading"], "上传 {pct}%")


class WorkbenchLanguageTest(WorkbenchTest):
    def get(self, path: str, lang: str | None = None):
        headers = {"Cookie": f"{i18n.COOKIE}={lang}"} if lang else {}
        return super().get(path, headers)

    def text(self, path: str, lang: str | None = None) -> str:
        return self.get(path, lang)[2].decode("utf-8")

    def test_index_switches_between_languages(self):
        self.assertIn('lang="zh-CN"', self.text("/"))
        en = self.text("/", "en")
        self.assertIn('lang="en"', en)
        self.assertIn("My notes", en)
        self.assertIn("Drop a video here", en)
        self.assertNotIn("我的笔记", en)

    def test_choice_survives_reload(self):
        for _ in range(3):
            self.assertIn("Overwrite existing results", self.text(f"/p/{PROJECT}", "en"))

    def lang_switch(self, code: str, referer: str | None = None):
        """点一次语言开关，把 303 的响应头和带 cookie 的后续浏览器会话一起交回去。"""
        client, jar = opener(follow_redirects=False)
        request = urllib.request.Request(self.base + f"/lang/{code}")
        if referer:
            request.add_header("Referer", referer)
        try:
            reply = client.open(request, timeout=10)
        except urllib.error.HTTPError as exc:
            return exc, jar
        self.fail(f"应该停在 303，实际 {reply.status}")

    def test_lang_route_remembers_the_choice(self):
        exc, jar = self.lang_switch("en")
        self.assertEqual(exc.code, 303)
        self.assertIn(f"{i18n.COOKIE}=en", exc.headers["Set-Cookie"])
        self.assertIn("Path=/", exc.headers["Set-Cookie"])
        self.assertEqual(exc.headers["Location"], "/")
        exc.close()
        self.assertIn("nt-lang=en", [f"{c.name}={c.value}" for c in jar])
        # 同一个会话接着刷新，页面还是英文——这就是「设置语言后刷新仍保持选择」
        following = opener()[0]
        following.open(self.base + "/lang/en", timeout=10).close()
        for _ in range(3):
            with following.open(self.base + "/", timeout=10) as reply:
                self.assertIn("My notes", reply.read().decode("utf-8"))

    def test_lang_route_returns_where_the_user_came_from(self):
        exc, _ = self.lang_switch("zh", referer=self.base + f"/p/{PROJECT}")
        self.assertEqual(exc.headers["Location"], f"/p/{PROJECT}")
        exc.close()

    def test_lang_route_only_bounces_to_its_own_pages(self):
        # Referer 里的路径要能回跳，但别人的地址、别的路径、反斜杠花招都不认
        for referer in (
            "http://evil.example/x",
            self.base + "/../etc/passwd",
            self.base + "/\\evil.example/x",
            "//evil.example/x",
            self.base + "/export/" + PROJECT,
        ):
            with self.subTest(referer=referer):
                exc, _ = self.lang_switch("en", referer=referer)
                self.assertEqual(exc.headers["Location"], "/")
                exc.close()

    def test_unknown_language_code_falls_back_to_chinese(self):
        exc, _ = self.lang_switch("de")
        self.assertIn(f"{i18n.COOKIE}=zh", exc.headers["Set-Cookie"])
        exc.close()
        self.assertIn("我的笔记", self.text("/"))

    def test_toggle_link_offers_the_other_language(self):
        # 切换按钮永远显示另一种语言的名字，链接指向 /lang/<那个代码>
        self.assertIn('href="/lang/en" rel="nofollow">English<', self.text("/"))
        self.assertIn('href="/lang/zh" rel="nofollow">中文<', self.text("/", "en"))
        self.assertIn('href="/lang/en" rel="nofollow">English<', self.text(f"/p/{PROJECT}"))
        self.assertIn('href="/lang/zh" rel="nofollow">中文<', self.text(f"/p/{PROJECT}", "en"))

    def test_project_page_actions_do_not_mix_languages(self):
        en = self.text(f"/p/{PROJECT}", "en")
        for label in ("Prepare media", "Transcribe", "Generate note", "Download Markdown"):
            self.assertIn(label, en)
        for key in ("step.prepare", "step.transcribe", "step.note", "project.force", "project.source"):
            self.assertNotIn(i18n.COPY[key][0], en)
        zh = self.text(f"/p/{PROJECT}")
        for label in ("准备素材", "转写", "生成笔记", "覆盖已有结果", "编辑笔记"):
            self.assertIn(label, zh)
        self.assertNotIn("Prepare media", zh)

    def test_note_body_and_transcript_keep_their_own_language(self):
        self.materialize(transcript=SEGMENTS)
        zh = json.loads(self.text(f"/api/{PROJECT}"))
        en = json.loads(self.text(f"/api/{PROJECT}", "en"))
        self.assertEqual(zh["segments"], en["segments"])
        self.assertEqual([item["text"] for item in zh["sentences"]], [item["text"] for item in en["sentences"]])
        self.assertIn("整体优于 1214", self.text(f"/p/{PROJECT}", "en"))

    def test_precision_hint_follows_language(self):
        self.materialize(transcript=SEGMENTS)
        self.assertEqual(json.loads(self.text(f"/api/{PROJECT}"))["precision"], i18n.COPY["precision.chunk"][0])
        self.assertEqual(
            json.loads(self.text(f"/api/{PROJECT}", "en"))["precision"], i18n.COPY["precision.chunk"][1]
        )
        self.assertNotIn("片段起点", self.text(f"/p/{PROJECT}", "en"))

    def test_sentence_precision_hint_follows_language(self):
        self.materialize(transcript=SENTENCE_SEGMENTS)
        english = json.loads(self.text(f"/api/{PROJECT}", "en"))
        self.assertEqual(english["precision"], i18n.COPY["precision.sentence"][1])
        self.assertNotIn("句子", english["precision"])
        # 句级时间戳是内容，不是界面文案：换语言也不能改
        self.assertEqual(
            [(item["start"], item["end"], item["text"]) for item in english["sentences"]],
            [(item["start"], item["end"], item["text"]) for item in json.loads(self.text(f"/api/{PROJECT}"))["sentences"]],
        )

    def test_client_copy_is_inlined_for_app_js(self):
        page = self.text(f"/p/{PROJECT}", "en")
        self.assertIn('"lang": "en"', page)
        self.assertIn("Uploading {pct}%", page)
        self.assertIn('src="/static/app.js"', page)
        self.assertIn("window.NT=", page)

    def test_http_errors_follow_language(self):
        self.assertEqual(self.get(f"/api/{'0' * 12}", "en")[2].decode(), i18n.COPY["err.project"][1])
        self.assertEqual(self.get("/nope", "en")[2].decode(), i18n.COPY["err.route"][1])
        self.assertEqual(self.get(f"/api/{'0' * 12}")[2].decode(), i18n.COPY["err.project"][0])

    def test_export_still_works_in_english_mode(self):
        status, headers, body = self.get(f"/export/{PROJECT}", "en")
        self.assertEqual(status, 200)
        self.assertIn("Kmi 发布了 3.2flash 模型", body.decode("utf-8"))
        self.assertIn("note.md", headers["Content-Disposition"])


class JobLanguageTest(JobTest):
    def test_job_stage_names_follow_the_job_language(self):
        self.assertEqual(jobs.Job("a", "0123456789ab", "prepare", lang="en").stage, "Queued")
        self.assertEqual(jobs.Job("a", "0123456789ab", "prepare").stage, "排队中")
        english = jobs.Job("a", "0123456789ab", "prepare", lang="en")
        english.report("prepared media")
        self.assertEqual(english.stage, "Running")

    def test_registry_rejects_unknown_step_in_language(self):
        with self.assertRaises(jobs.JobError) as ctx:
            jobs.Registry().start(self.video, self.tmp, "nope", lang="en")
        self.assertIn("Unknown step nope", str(ctx.exception))
        with self.assertRaises(jobs.JobError) as ctx:
            jobs.Registry().start(self.video, self.tmp, "nope")
        self.assertIn("不认识的步骤 nope", str(ctx.exception))

    def test_prepare_job_reports_in_english(self):
        raw = json.dumps({"step": "prepare"}).encode("utf-8")
        status, text = self.request(
            f"/run/{self.project.root.name}", raw, {"Content-Type": "application/json", "Cookie": "nt-lang=en"}
        )
        self.assertEqual(status, 200, text)
        snap = self.wait(json.loads(text)["job"])
        self.assertEqual(snap["stage"], "Done", snap["log"])
        joined = "\n".join(snap["log"])
        self.assertIn("Prepared ", joined)
        self.assertNotIn("已准备", joined)

    def test_english_job_failure_message_is_english(self):
        raw = json.dumps({"step": "note"}).encode("utf-8")
        status, text = self.request(
            f"/run/{self.project.root.name}", raw, {"Content-Type": "application/json", "Cookie": "nt-lang=en"}
        )
        self.assertEqual(status, 200, text)
        snap = self.wait(json.loads(text)["job"])
        self.assertEqual(snap["stage"], "Failed", snap["log"])
        self.assertIn("Error: ", snap["log"][-1])
        self.assertNotIn("错误：", snap["log"][-1])


class PipelineLanguageTest(JobTest):
    def report(self, lang: str, step: str, **kwargs) -> str:
        lines: list[str] = []
        pipeline.run(step, self.video, self.tmp, lines.append, lang=lang, **kwargs)
        return "\n".join(lines)

    def test_import_report_switches(self):
        # JobTest 已经导入过一次，这里再导入走的是「重新导入」那条文案
        self.assertIn("重新导入", self.report("zh", "import"))
        english = self.report("en", "import")
        self.assertIn(f"Re-imported {self.video.name}", english)
        self.assertIn("  Project     ", english)
        for chinese in ("项目编号", "时长", "读回校验", "重新导入", "尚未转码"):
            self.assertNotIn(chinese, english)

    def test_prepare_report_switches(self):
        self.report("en", "import")
        english = self.report("en", "prepare")
        self.assertIn("Preparing playback and transcription media", english)
        self.assertIn("  Folder      ", english)
        self.assertNotIn("正在准备", english)

    def test_dry_run_plan_switches(self):
        self.report("en", "import")
        self.report("en", "prepare")
        english = self.report("en", "transcribe", dry_run=True)
        self.assertIn("Plan only", english)
        self.assertIn("Chunks    ", english)
        self.assertNotIn("切片", english)

    def test_missing_source_file_error_switches(self):
        gone = self.tmp / "没有这个文件.mp4"
        with self.assertRaises(pipeline.UserError) as ctx:
            pipeline.run("import", gone, self.tmp, lambda _line: None, lang="en")
        self.assertIn("File not found", str(ctx.exception))
        with self.assertRaises(pipeline.UserError) as ctx:
            pipeline.run("import", gone, self.tmp, lambda _line: None)
        self.assertIn("文件不存在", str(ctx.exception))

    def test_provider_label_switches(self):
        from note_transcription import config

        self.assertEqual(config.provider_label(config.DEFAULT_PROVIDER, "en"), "SiliconFlow")
        self.assertEqual(config.provider_label(config.DEFAULT_PROVIDER, "zh"), "硅基流动")
        self.assertEqual(config.provider_label(config.CUSTOM_PROVIDER, "en"), "Custom service")

    def test_key_description_switches(self):
        from note_transcription import config

        self.assertEqual(config.describe_key("abcdefghij", "en"), "configured (ends with ghij)")
        self.assertEqual(config.describe_key("abcdefghij"), "已配置（末 4 位 ghij）")
        self.assertEqual(config.describe_key("abc", "en"), "configured (3 characters)")


if __name__ == "__main__":
    unittest.main()
