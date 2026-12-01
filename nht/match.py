#!/usr/bin/env python3
"""Find where each line of a finished video was said in the raw interview clips.

Inputs
  REFERENCE   transcript of the finished (older) video, e.g. nht/AB_NHT_RM_V02.txt
  SOURCES     folder of per-clip word transcripts written by transcribe.py

Output
  an edit plan (JSON) listing, in order, which clip and which in/out seconds
  to use for every line, plus a readable report. build_from_plan.py (in ../davinci)
  turns the plan into a Resolve timeline.

    python3 match.py AB_NHT_RM_V02.txt transcripts -o edit_plan.json
"""
import argparse
import glob
import json
import os
import re
import sys
from difflib import SequenceMatcher

HDR = re.compile(r"^\[(\d\d:\d\d:\d\d:\d\d) - (\d\d:\d\d:\d\d:\d\d)\]\s*$")
CUE = re.compile(r"^\(.*\)$")
STOP = set("""a an and are as at be but by can do for from has have how i in is it its me my not of on or
our so that the their them they this to us was we what who will with you your""".split())

PAD_IN, PAD_OUT = 0.12, 0.15      # seconds of room around the first / last matched word
CONTIG_BONUS = 0.25               # prefer picking neighbouring words in one take
CONTIG_MAX_SKIP = 6               # ...allowing this many skipped words between sentences
MIN_SENTENCE_WORDS = 4            # shorter sentences are glued to a neighbour (too ambiguous alone)
MIN_CANDIDATE_SCORE = 0.45        # below this a candidate is treated as noise
TOP_K = 6                         # candidates kept per sentence


def norm_words(text):
    text = text.lower().replace("\u2019", "'")
    return [w.replace("'", "") for w in re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text)]


def tc_seconds(tc, fps):
    h, m, s, f = [int(p) for p in tc.split(":")]
    return ((h * 60 + m) * 60 + s) + f / float(fps)


def parse_reference(path, fps):
    """[{index, kind: talk|cue, text, seconds}] in file order."""
    segs, cur = [], None
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for line in lines:
        m = HDR.match(line)
        if m:
            cur = {"in": m.group(1), "out": m.group(2), "text": ""}
            segs.append(cur)
        elif cur is not None and line.strip() and not line.strip().startswith("Speaker"):
            cur["text"] = (cur["text"] + " " + line.strip()).strip()
    out = []
    for i, s in enumerate(segs, 1):
        out.append({"index": i, "kind": "cue" if CUE.match(s["text"]) else "talk", "text": s["text"],
                    "seconds": round(tc_seconds(s["out"], fps) - tc_seconds(s["in"], fps), 2)})
    return out


def split_sentences(text):
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    merged = []
    for p in parts:
        if merged and len(norm_words(merged[-1])) < MIN_SENTENCE_WORDS:
            merged[-1] = merged[-1] + " " + p
        else:
            merged.append(p)
    if len(merged) > 1 and len(norm_words(merged[-1])) < MIN_SENTENCE_WORDS:
        merged[-2] = merged[-2] + " " + merged.pop()
    return merged


class Source:
    def __init__(self, data):
        self.file = data["file"]
        self.duration = float(data.get("duration") or 0)
        self.tokens, self.ts, self.te = [], [], []
        for w in data["words"]:
            for t in norm_words(w["w"]):
                self.tokens.append(t)
                self.ts.append(float(w["s"]))
                self.te.append(float(w["e"]))
        if not self.duration and self.te:
            self.duration = self.te[-1]


class Cand:
    def __init__(self, src, first, last, score, bias=0.0):
        self.src, self.first, self.last, self.score, self.bias = src, first, last, score, bias


def find_candidates(target, src, prefer):
    L = len(target)
    content = set(t for t in target if t not in STOP) or set(target)
    n = len(src.tokens)
    if n == 0:
        return []
    W = int(L * 1.5) + 3
    pre = [0]
    for t in src.tokens:
        pre.append(pre[-1] + (1 if t in content else 0))
    hits = [pre[min(n, p + W)] - pre[p] for p in range(n)]
    need = max(1, int(0.35 * len(content)))
    order = sorted((p for p in range(n) if hits[p] >= need), key=lambda p: -hits[p])
    chosen, spacing = [], max(2, L // 2)
    for p in order:
        if all(abs(p - q) >= spacing for q in chosen):
            chosen.append(p)
        if len(chosen) >= 8:
            break
    found = {}
    for p in chosen:
        lo = max(0, p - 3)
        window = src.tokens[lo:p + W]
        blocks = [b for b in SequenceMatcher(None, target, window, autojunk=False).get_matching_blocks() if b.size]
        while len(blocks) > 1 and blocks[0].size == 1 and blocks[1].b - (blocks[0].b + 1) > 2:
            blocks.pop(0)
        while len(blocks) > 1 and blocks[-1].size == 1 and blocks[-1].b - (blocks[-2].b + blocks[-2].size) > 2:
            blocks.pop()
        if not blocks:
            continue
        matched = sum(b.size for b in blocks)
        first, last = lo + blocks[0].b, lo + blocks[-1].b + blocks[-1].size - 1
        score = 2.0 * matched / (L + (last - first + 1))
        if score >= MIN_CANDIDATE_SCORE and (first, last) not in found:
            found[(first, last)] = Cand(src, first, last, score, 0.01 if prefer and prefer in src.file.lower() else 0.0)
    return list(found.values())


def contiguous(a, b):
    return bool(a and b and a.src is b.src and 1 <= b.first - a.last <= CONTIG_MAX_SKIP)


def choose(cand_lists):
    """Viterbi over sentences: best score, with a bonus for staying in one take."""
    best = []
    for i, cl in enumerate(cand_lists):
        row = []
        for c in cl:
            base = (c.score + c.bias) if c else 0.0
            if i == 0:
                row.append((base, -1))
                continue
            top = None
            for k, pc in enumerate(cand_lists[i - 1]):
                v = best[i - 1][k][0] + (CONTIG_BONUS if contiguous(pc, c) else 0.0)
                if top is None or v > top[0]:
                    top = (v, k)
            row.append((base + top[0], top[1]))
        best.append(row)
    j = max(range(len(best[-1])), key=lambda x: best[-1][x][0])
    picks = []
    for i in range(len(cand_lists) - 1, -1, -1):
        picks.append(cand_lists[i][j])
        j = best[i][j][1]
    return picks[::-1]


def span_times(src, first, last):
    prev_end = src.te[first - 1] if first > 0 else 0.0
    next_start = src.ts[last + 1] if last + 1 < len(src.ts) else (src.duration or src.te[last] + PAD_OUT)
    t_in = max(min(prev_end, src.ts[first]), src.ts[first] - PAD_IN)
    t_out = min(max(next_start, src.te[last]), src.te[last] + PAD_OUT)
    return round(max(0.0, t_in), 2), round(t_out, 2)


def build_plan(reference, sources, prefer="", flag_below=0.8):
    items, stats = [], {"sentences": 0, "unmatched": 0, "low": 0}
    cut_n = 0
    for seg in reference:
        if seg["kind"] == "cue":
            items.append({"type": "cue", "label": seg["text"], "ref_seconds": seg["seconds"]})
            continue
        sentences = split_sentences(seg["text"])
        cand_lists = []
        for s in sentences:
            target = norm_words(s)
            cands = []
            for src in sources:
                cands += find_candidates(target, src, prefer)
            cands.sort(key=lambda c: -(c.score + c.bias))
            cand_lists.append(cands[:TOP_K] + [None])
        picks = choose(cand_lists)
        groups = []
        for s, pick, cl in zip(sentences, picks, cand_lists):
            stats["sentences"] += 1
            if groups and pick and contiguous(groups[-1]["last_pick"], pick):
                g = groups[-1]
                g["last"], g["last_pick"], g["text"] = pick.last, pick, g["text"] + " " + s
                g["scores"].append(pick.score)
            else:
                groups.append({"src": pick.src if pick else None, "first": pick.first if pick else 0,
                               "last": pick.last if pick else 0, "last_pick": pick, "text": s,
                               "scores": [pick.score if pick else 0.0], "alts": cl})
        for g in groups:
            cut_n += 1
            score = round(min(g["scores"]), 3)
            cut = {"type": "cut", "n": cut_n, "segment": seg["index"], "text": g["text"], "score": score}
            if g["src"] is None:
                stats["unmatched"] += 1
                cut.update(clip=None, src_in=None, src_out=None, flag="NO MATCH", alts=[])
            else:
                t_in, t_out = span_times(g["src"], g["first"], g["last"])
                flag = "check" if score < flag_below else ""
                stats["low"] += 1 if flag else 0
                alts = [{"clip": c.src.file, "src_in": span_times(c.src, c.first, c.last)[0],
                         "src_out": span_times(c.src, c.first, c.last)[1], "score": round(c.score, 3)}
                        for c in g["alts"] if c and not (c.src is g["src"] and c.first <= g["last"] and c.last >= g["first"])][:3]
                cut.update(clip=g["src"].file, src_in=t_in, src_out=t_out, flag=flag, alts=alts)
            items.append(cut)
    return {"items": items, "stats": stats}


def mmss(sec):
    return "%d:%04.1f" % (int(sec // 60), sec - 60 * int(sec // 60))


def report(plan):
    cuts = [i for i in plan["items"] if i["type"] == "cut"]
    print("%-3s %-3s %-22s %-15s %-5s %s" % ("#", "seg", "clip", "in - out", "score", "text"))
    for i in plan["items"]:
        if i["type"] == "cue":
            print("    ---- %s (%.1fs in the old video)" % (i["label"], i["ref_seconds"]))
            continue
        span = "-" if i["clip"] is None else "%s-%s" % (mmss(i["src_in"]), mmss(i["src_out"]))
        text = i["text"] if len(i["text"]) < 48 else i["text"][:45] + "..."
        print("%-3d %-3d %-22s %-15s %-5.2f %s%s" % (i["n"], i["segment"], (i["clip"] or "NO MATCH")[:22], span,
                                                    i["score"], text, "   <-- " + i["flag"] if i["flag"] else ""))
    used = sum(c["src_out"] - c["src_in"] for c in cuts if c["clip"])
    st = plan["stats"]
    print("\n%d cuts, %.0fs of footage. %d sentences: %d unmatched, %d low-confidence (<0.8) to check."
          % (len(cuts), used, st["sentences"], st["unmatched"], st["low"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reference")
    ap.add_argument("sources", help="folder of *.json written by transcribe.py")
    ap.add_argument("-o", "--out", default="edit_plan.json")
    ap.add_argument("--ref-fps", type=float, default=24.0, help="frame rate of the reference timecodes (only affects music durations)")
    ap.add_argument("--prefer", default="", help="when two clips match equally (e.g. two camera angles), prefer names containing this")
    ap.add_argument("--flag-below", type=float, default=0.8)
    a = ap.parse_args()
    sources = []
    for p in sorted(glob.glob(os.path.join(a.sources, "*.json"))):
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("words"):
            sources.append(Source(data))
    if not sources:
        sys.exit("No transcripts with words found in %s. Run transcribe.py first." % a.sources)
    plan = build_plan(parse_reference(a.reference, a.ref_fps), sources, a.prefer.lower(), a.flag_below)
    plan["reference"] = os.path.basename(a.reference)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, indent=1)
    report(plan)
    print("Wrote %s from %d clip transcripts." % (a.out, len(sources)))


if __name__ == "__main__":
    main()
