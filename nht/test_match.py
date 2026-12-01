#!/usr/bin/env python3
"""Checks match.py against synthetic "raw interviews" built from the V02 transcript.

The raw clips contain the V02 words (with ASR-style noise: dropped words, a
breath/breadth difference), interviewer filler between answers, and a worse retake of
the opening. We know exactly where every answer sits, so we can check the plan.

    python3 test_match.py
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "AB_NHT_RM_V02.txt")
FILLER = ("so tell me a little about how you came to this work and what first drew you in "
          "okay and then thinking about the future of the organization what would you say next").split()
WORD, SENT_PAUSE = 0.32, 0.55


def make_clip(name, pieces, rng, drop=0.03):
    """pieces: list of (kind, text). Returns (source dict, {piece index: (start, end)})."""
    words, truth, t = [], {}, 1.0
    for idx, (kind, text) in enumerate(pieces):
        start = t
        for sent in match.split_sentences(text) if kind == "talk" else [text]:
            for w in sent.split():
                if kind == "talk" and rng.random() < drop:
                    continue
                w = {"breath": "breadth"}.get(w.lower().strip(".,"), w)
                words.append({"w": w, "s": round(t, 2), "e": round(t + WORD * 0.9, 2)})
                t += WORD
            t += SENT_PAUSE
        truth[idx] = (start, words[-1]["e"])
        t += 2.0
    return {"file": name, "duration": round(t + 1, 2), "words": words}, truth


class MatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = random.Random(7)
        cls.ref = match.parse_reference(REF, 24)
        cls.talk = [s for s in cls.ref if s["kind"] == "talk"]
        pa, pb = [], []
        for i, s in enumerate(cls.talk):
            (pa if i < 4 else pb).append(("filler", " ".join(FILLER[:11 + i])))
            (pa if i < 4 else pb).append(("talk", s["text"]))
        retake = [("filler", "rolling again"), ("talk", " ".join(cls.talk[0]["text"].split()[:30]))]
        cls.a, cls.ta = make_clip("A001_interview_take1.mov", pa, rng)
        cls.b, cls.tb = make_clip("A002_interview_take2.mov", pb, rng)
        cls.c, _ = make_clip("A003_retake.mov", retake, rng, drop=0.2)
        srcs = [match.Source(d) for d in (cls.a, cls.b, cls.c)]
        cls.plan = match.build_plan(cls.ref, srcs)

    def test_every_answer_found_in_the_right_clip_and_place(self):
        cuts = [i for i in self.plan["items"] if i["type"] == "cut"]
        for k, s in enumerate(self.talk):
            clip = self.a if k < 4 else self.b
            truth = (self.ta if k < 4 else self.tb)[2 * (k % 4) + 1]
            mine = [c for c in cuts if c["segment"] == s["index"]]
            self.assertEqual({c["clip"] for c in mine}, {clip["file"]}, "segment %d wrong clip" % s["index"])
            self.assertAlmostEqual(min(c["src_in"] for c in mine), truth[0], delta=0.6, msg="in, seg %d" % s["index"])
            self.assertAlmostEqual(max(c["src_out"] for c in mine), truth[1], delta=0.6, msg="out, seg %d" % s["index"])

    def test_nothing_unmatched_and_cues_kept_in_order(self):
        self.assertEqual(self.plan["stats"]["unmatched"], 0)
        kinds = [i["type"] for i in self.plan["items"]]
        self.assertEqual(kinds.count("cue"), 3)
        self.assertEqual(self.plan["items"][0]["type"], "cue")

    def test_continuous_answer_becomes_few_cuts(self):
        cuts = [i for i in self.plan["items"] if i["type"] == "cut"]
        self.assertLessEqual(len(cuts), 12, "answers should merge into long cuts, got %d" % len(cuts))

    def test_off_topic_clip_gives_no_match(self):
        src = match.Source({"file": "x.mov", "words": [{"w": w, "s": i, "e": i + .3} for i, w in enumerate(FILLER)]})
        plan = match.build_plan(self.ref, [src])
        self.assertTrue(any(c.get("flag") == "NO MATCH" for c in plan["items"] if c["type"] == "cut"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
