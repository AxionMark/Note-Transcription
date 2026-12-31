"""工单 #45：损坏视频导入失败带 unreadable_video 标记，原始诊断保留在任务日志里。"""

import time
import unittest

from note_transcription import jobs, pipeline
from tests import temp_dir
from tests.provider_support import isolate_providers


class UnreadableVideoJobTest(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self, "nt-badvid-")
        isolate_providers(self, self.tmp / "空目录")
        self.bad = self.tmp / "损坏样本.mp4"
        self.bad.write_bytes(b"\x00\x01\x02not-a-real-mp4-at-all" * 64)

    def test_corrupt_mp4_job_marks_unreadable_and_keeps_raw_diagnostic(self):
        reg = jobs.Registry()
        job = reg.start(self.bad, self.tmp, ("import", "prepare"), lang="zh")
        deadline = time.time() + 20
        while time.time() < deadline and job.status == "running":
            time.sleep(0.05)
        snap = job.snapshot()
        self.assertEqual(snap["status"], "failed", snap)
        self.assertEqual(snap["error_kind"], "unreadable_video")
        raw = "\n".join(snap["log"])
        self.assertIn("损坏样本.mp4", raw)
        self.assertNotEqual(snap["detail"], "")
        self.assertEqual(pipeline.UserError("x").kind, "")


if __name__ == "__main__":
    unittest.main()
