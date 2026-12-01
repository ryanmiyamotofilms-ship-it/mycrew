#!/usr/bin/env python3
"""Transcribe every clip in a folder, with a timestamp for every word.

Runs on your own machine, so the video never leaves it. Only the small .json /
.txt transcripts come out, and those are what match.py reads.

One-time setup (macOS):
    brew install ffmpeg
    pip3 install faster-whisper

Usage:
    python3 transcribe.py "/path/to/Interview" -o transcripts

Re-running skips clips that already have a transcript (use --force to redo them).
The first run downloads the speech model (about 0.5 GB for the default).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

MEDIA_EXTS = {".mov", ".mp4", ".m4v", ".mxf", ".mkv", ".avi", ".mts", ".m2ts", ".mpg", ".mpeg",
              ".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac"}


def find_media(folder):
    found = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(files):
            if not f.startswith(".") and os.path.splitext(f)[1].lower() in MEDIA_EXTS:
                found.append(os.path.join(root, f))
    return found


def probe(path):
    """(duration_seconds, fps_or_None) via ffprobe."""
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                         capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    fps = None
    for s in info.get("streams", []):
        if s.get("codec_type") == "video" and s.get("avg_frame_rate", "0/0") not in ("0/0", "0"):
            n, _, d = s["avg_frame_rate"].partition("/")
            if float(d or 1):
                fps = round(float(n) / float(d or 1), 3)
            break
    return float(info.get("format", {}).get("duration") or 0), fps


def extract_audio(path, wav):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000",
                    "-f", "wav", wav], check=True)


def run_model(model, wav):
    """-> (words [{w,s,e}], segments [(start, text)])"""
    segments, _info = model.transcribe(wav, language="en", word_timestamps=True, vad_filter=True,
                                       condition_on_previous_text=False)
    words, lines = [], []
    for seg in segments:
        lines.append((seg.start, seg.text.strip()))
        for w in seg.words or []:
            if w.word.strip():
                words.append({"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)})
    return words, lines


def clock(sec):
    return "%d:%05.2f" % (int(sec // 60), sec - 60 * int(sec // 60))


def transcribe_file(model, path, root, out_dir, force=False):
    rel = os.path.relpath(path, root)
    stem = os.path.splitext(rel)[0].replace(os.sep, "__")
    json_path = os.path.join(out_dir, stem + ".json")
    if os.path.exists(json_path) and not force:
        return json_path, False
    duration, fps = probe(path)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "audio.wav")
        extract_audio(path, wav)
        words, lines = run_model(model, wav)
    data = {"file": os.path.basename(path), "rel": rel, "path": os.path.abspath(path),
            "duration": round(duration, 3), "fps": fps, "words": words}
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    with open(os.path.join(out_dir, stem + ".txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join("[%s] %s" % (clock(t), s) for t, s in lines) + "\n")
    return json_path, True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="folder of interview clips (searched recursively)")
    ap.add_argument("-o", "--out", default="transcripts")
    ap.add_argument("--model", default="small.en", help="faster-whisper model: tiny.en, base.en, small.en, medium.en, large-v3")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    media = find_media(a.folder)
    if not media:
        sys.exit("No video or audio files found under %s" % a.folder)
    os.makedirs(a.out, exist_ok=True)
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("faster-whisper isn't installed. Run: pip3 install faster-whisper")
    print("Loading model %s ..." % a.model)
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    for i, path in enumerate(media, 1):
        print("[%d/%d] %s" % (i, len(media), os.path.relpath(path, a.folder)), flush=True)
        try:
            out, did = transcribe_file(model, path, a.folder, a.out, a.force)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print("   ! skipped: %s (is ffmpeg installed? brew install ffmpeg)" % e)
            continue
        print("   %s" % ("wrote " + out if did else "already done, skipping"))
    print("Done. Next: python3 match.py <reference transcript> %s -o edit_plan.json" % a.out)


if __name__ == "__main__":
    main()
