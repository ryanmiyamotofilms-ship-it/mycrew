#!/usr/bin/env python3
"""Find a spoken line on the timeline that is currently open in DaVinci Resolve and pull it up.

"Pull it up" means: it finds the line in the timeline's subtitles/transcript, parks the
playhead on it, drops a range marker over it holding the full sentence, and prints the
in/out timecodes plus the full text. Nothing is deleted or moved.

How to run it
-------------
In Resolve: Workspace > Console, switch to "Py3", paste this whole file, hit Enter.
`resolve` already exists in that console.

It reads the timeline's subtitle track(s), so the timeline needs a transcript first:
Timeline > Create Subtitles from Audio (Resolve Studio), or set TRANSCRIBE_IF_MISSING
below and let the script do it.

Edit QUOTE below. You only need the first part of the line; the match is fuzzy, so
small transcription differences ("we're" vs "we are") are fine.
"""

import re
from difflib import SequenceMatcher

# ---------------------------------------------------------------- settings --

QUOTE = "And so now we're building an audience that's not just average audience"

MIN_SCORE = 0.78               # 0-1. Lower it if the transcript words differ a lot from QUOTE.
EXTEND_TO_SENTENCE_END = True  # QUOTE is usually the start of a line; run on to the end of the sentence.
MAX_EXTEND_WORDS = 60          # safety stop when the transcript has no punctuation.
MARKER_COLOR = "Green"
MARKER_NAME = "PULL"
MOVE_PLAYHEAD = True           # park the playhead on the start of the line.
TRANSCRIBE_IF_MISSING = False  # run Create Subtitles from Audio if the timeline has none (Studio only).

# ------------------------------------------------------------------- setup --

def get_resolve():
    try:
        return resolve  # noqa: F821 — predefined inside Resolve's console
    except NameError:
        pass
    try:
        import DaVinciResolveScript as dvr
    except ImportError:
        raise SystemExit(
            "Couldn't import DaVinciResolveScript. Run this from Resolve's console "
            "(Workspace > Console, Py3 tab) or set RESOLVE_SCRIPT_API and "
            "RESOLVE_SCRIPT_LIB first."
        )
    app = dvr.scriptapp("Resolve")
    if app is None:
        raise SystemExit("Resolve isn't running, or external scripting is off "
                         "(Preferences > System > General > External scripting using: Local).")
    return app


def frames_to_tc(frame, fps):
    fps = int(round(fps)) or 24
    frame = int(frame)
    h, rem = divmod(frame, 3600 * fps)
    m, rem = divmod(rem, 60 * fps)
    s, f = divmod(rem, fps)
    return "%02d:%02d:%02d:%02d" % (h, m, s, f)


# ----------------------------------------------------------------- reading --

def collect_tracks(timeline):
    """Return {label: [(start_frame, end_frame, text), ...]} for every subtitle track."""
    tracks = {}
    for t in range(1, (timeline.GetTrackCount("subtitle") or 0) + 1):
        entries = []
        for item in timeline.GetItemListInTrack("subtitle", t) or []:
            text = (item.GetName() or "").strip()
            if text:
                entries.append((item.GetStart(), item.GetEnd(), text))
        if entries:
            entries.sort(key=lambda e: e[0])
            tracks["subtitle track %d" % t] = entries
    return tracks


def collect_marker_text(timeline):
    """Fallback: people often paste transcript lines into marker notes."""
    base = timeline.GetStartFrame()
    entries = []
    for rel, m in sorted((timeline.GetMarkers() or {}).items()):
        text = ("%s %s" % (m.get("name", ""), m.get("note", ""))).strip()
        if text:
            start = base + int(rel)
            entries.append((start, start + max(1, int(m.get("duration", 1))), text))
    return {"markers": entries} if entries else {}


# ---------------------------------------------------------------- matching --

def norm_word(word):
    return re.sub(r"[^a-z0-9']", "", word.lower().replace("’", "'"))


def find_quote(entries, quote):
    """Fuzzy-find `quote` in a run of (start, end, text) entries.

    The line can span several subtitle entries, so match over a flat word list and map
    back to entries afterwards. Returns a dict, or None if there is nothing to search.
    """
    words = []  # (raw_token, normalised, entry_index)
    for i, (_s, _e, text) in enumerate(entries):
        for raw in text.split():
            nw = norm_word(raw)
            if nw:
                words.append((raw, nw, i))

    q = [w for w in (norm_word(w) for w in quote.split()) if w]
    if not q or not words:
        return None
    target = " ".join(q)

    sm = SequenceMatcher(autojunk=False)
    sm.set_seq2(target)
    best_score, best_start, best_end = 0.0, 0, 0
    for size in sorted({max(1, len(q) - 1), len(q), len(q) + 1}):
        for a in range(0, max(1, len(words) - size + 1)):
            b = min(len(words), a + size)
            sm.set_seq1(" ".join(w[1] for w in words[a:b]))
            if sm.real_quick_ratio() < best_score or sm.quick_ratio() < best_score:
                continue
            score = sm.ratio()
            if score > best_score:
                best_score, best_start, best_end = score, a, b - 1

    start_w, end_w = best_start, best_end
    if EXTEND_TO_SENTENCE_END:
        limit = min(len(words) - 1, end_w + MAX_EXTEND_WORDS)
        # Already ends on a sentence stop? Then there's nothing to add.
        while end_w < limit and not re.search(r"[.?!][\"')\]]*$", words[end_w][0]):
            end_w += 1

    first, last = entries[words[start_w][2]], entries[words[end_w][2]]
    return {
        "score": best_score,
        "start": first[0],
        "end": last[1],
        "text": " ".join(w[0] for w in words[start_w:end_w + 1]),
        "matched": " ".join(w[0] for w in words[best_start:best_end + 1]),
    }


# --------------------------------------------------------------------- main --

def main():
    app = get_resolve()
    project = app.GetProjectManager().GetCurrentProject()
    if not project:
        raise SystemExit("No project open.")
    timeline = project.GetCurrentTimeline()
    if not timeline:
        raise SystemExit("No timeline open. Open the one you want searched and run again.")

    try:
        fps = float(project.GetSetting("timelineFrameRate"))
    except (TypeError, ValueError):
        fps = 24.0

    print("Timeline: %s  (%.3f fps)" % (timeline.GetName(), fps))
    print("Looking for: %r" % QUOTE)

    tracks = collect_tracks(timeline)
    if not tracks and TRANSCRIBE_IF_MISSING:
        print("No subtitles on this timeline; transcribing the audio (this can take a while)...")
        try:
            timeline.CreateSubtitlesFromAudio()
        except Exception as exc:  # older builds / Resolve free
            print("Transcribing failed: %s" % exc)
        tracks = collect_tracks(timeline)
    if not tracks:
        tracks = collect_marker_text(timeline)
    if not tracks:
        raise SystemExit(
            "Nothing to search: this timeline has no subtitles (and no marker text). "
            "Run Timeline > Create Subtitles from Audio, or set TRANSCRIBE_IF_MISSING = True."
        )

    best_label, best = None, None
    for label, entries in tracks.items():
        hit = find_quote(entries, QUOTE)
        if hit and (best is None or hit["score"] > best["score"]):
            best_label, best = label, hit

    if best is None or best["score"] < MIN_SCORE:
        print("No confident match (best score %.2f, needs %.2f)."
              % (best["score"] if best else 0.0, MIN_SCORE))
        if best:
            print("Closest text I found: %r" % best["matched"])
            print("Lower MIN_SCORE or edit QUOTE to match what's in the transcript.")
        return

    fps_i = int(round(fps)) or 24
    start_tc, end_tc = frames_to_tc(best["start"], fps), frames_to_tc(best["end"], fps)
    print("")
    print("Found in %s (match %.0f%%)" % (best_label, best["score"] * 100))
    print("  IN : %s" % start_tc)
    print("  OUT: %s   (%.1fs)" % (end_tc, (best["end"] - best["start"]) / float(fps_i)))
    print("  \"%s\"" % best["text"])

    # AddMarker takes a frame offset from the timeline's start, not an absolute frame.
    rel = int(best["start"] - timeline.GetStartFrame())
    duration = max(1, int(best["end"] - best["start"]))
    if timeline.AddMarker(rel, MARKER_COLOR, MARKER_NAME, best["text"], duration):
        print("Marker added (%s) over the line." % MARKER_COLOR)
    else:
        print("Couldn't add a marker (there may already be one on %s)." % start_tc)

    if MOVE_PLAYHEAD:
        timeline.SetCurrentTimecode(start_tc)
        print("Playhead parked at %s." % start_tc)
    print("Done.")


main()
