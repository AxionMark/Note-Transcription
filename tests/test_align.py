"""句级对齐的验收：连续讲话切成句子、时间落在片段里、切不出来就整段算一句（工单 #7）。"""

from __future__ import annotations

import unittest

from note_transcription.align import MAX_ALIGN_PULL, align_sentences, number_sentences, split_units

SPEECH = "第一句说选型。第二句说部署！第三句反问一句？后面这一句没有标点"


class SplitTest(unittest.TestCase):
    def test_continuous_speech_splits_at_every_terminator(self):
        units = split_units("选型先看团队熟悉度。部署先容器化！那监控呢？行。")
        self.assertEqual([text for _, _, text in units], ["选型先看团队熟悉度。", "部署先容器化！", "那监控呢？行。"])

    def test_english_period_only_ends_a_sentence_before_a_space(self):
        units = split_units("This runs DLSS 4.0 and it works! 第二句。")
        self.assertEqual([text for _, _, text in units], ["This runs DLSS 4.0 and it works!", "第二句。"])

    def test_text_without_punctuation_stays_one_unit(self):
        self.assertEqual([text for _, _, text in split_units("一整段没有句末标点的转写")], ["一整段没有句末标点的转写"])
        self.assertEqual(split_units("   "), [])


class TimingTest(unittest.TestCase):
    def test_sentence_times_cover_the_chunk_in_reading_order(self):
        got = align_sentences(10.0, 35.0, SPEECH)
        self.assertEqual(len(got), 4)
        self.assertEqual(got[0]["start"], 10.0)
        self.assertEqual(got[-1]["end"], 35.0)
        for current, following in zip(got, got[1:]):
            self.assertLess(current["start"], following["start"])
            self.assertEqual(current["end"], following["start"])

    def test_boundary_snaps_to_a_nearby_speech_gap_but_not_a_far_one(self):
        # 第一句 7 个字、全文 31 个字，按字数推算的边界是 25 × 7/31 = 5.645 秒。
        estimated = round(25.0 * 7 / 31, 3)
        near = align_sentences(0.0, 25.0, SPEECH, [4.9])[1]["start"]
        self.assertEqual(near, 4.9)
        far = align_sentences(0.0, 25.0, SPEECH, [estimated + MAX_ALIGN_PULL * 2])[1]["start"]
        self.assertEqual(far, estimated)

    def test_snapping_leaves_every_sentence_a_real_span(self):
        # 真素材踩到的坑：60/15/80 字的片段里停顿在 362.269，
        # 第一句的边界吸上去就盖过了第二句自己的推算位置，第二句成了负长度。
        text = "甲" * 60 + "。" + "乙" * 15 + "。" + "丙" * 79 + "。"
        got = align_sentences(350.0, 375.0, text, [362.269, 366.81])
        for sentence in got:
            self.assertGreater(round(sentence["end"] - sentence["start"], 3), 0.0, sentence["text"])
        self.assertEqual(got[1]["start"], round(350.0 + 25.0 * 61 / 157, 3), "宁可留在推算位置，也不能吃掉下一句")
        self.assertEqual(got[1]["end"], 362.269, "停顿留给第二个边界")

    def test_numbers_run_across_chunks_and_keep_their_segment(self):
        got = number_sentences([(0.0, 10.0, "先说选型。再说部署。"), (10.0, 20.0, "最后说监控。")], [])
        self.assertEqual(
            [(s["id"], s["seg"], s["text"]) for s in got],
            [(1, 1, "先说选型。"), (2, 1, "再说部署。"), (3, 2, "最后说监控。")],
        )
        self.assertEqual(got[2]["start"], 10.0)

    def test_short_fragment_joins_the_sentence_before_it(self):
        self.assertEqual([text for _, _, text in split_units("先看选型。行。再看部署。")],
                         ["先看选型。行。", "再看部署。"])


if __name__ == "__main__":
    unittest.main()
