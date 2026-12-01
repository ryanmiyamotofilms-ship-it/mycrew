# DaVinci Resolve — footage ideas on the timeline

`footage_ideas.py` writes footage / b-roll ideas onto the timeline that is
currently open in Resolve, as timeline markers (and optionally as Text+ titles).

## Run it

1. Resolve > Workspace > Console
2. Switch the console to the **Py3** tab
3. Paste the whole file in, press Enter

`resolve` is already defined in that console, so nothing else is needed.

To run it from a terminal instead, Resolve's scripting module has to be
importable (`RESOLVE_SCRIPT_API` / `RESOLVE_SCRIPT_LIB`), and
Preferences > System > General > *External scripting using* must be set to
**Local**.

## Settings

Everything is at the top of the file.

| Setting | What it does |
| --- | --- |
| `IDEAS` | Your list of `(label, note)` pairs. The label shows on the ruler, the note is inside the marker. |
| `MODE` | `markers` (default), `titles` for Text+ cards, or `both`. |
| `PLACEMENT` | `clip` puts one idea at the head of each clip; `even` spreads them across the timeline. |
| `SOURCE_TRACK` | Which video track `clip` placement reads from. |
| `TITLE_TRACK` | Track for Text+ cards. `None` adds a new track on top. |
| `MARKER_COLOR` | Any Resolve marker colour name, e.g. `Yellow`, `Sky`, `Fuchsia`. |
| `CYCLE_IDEAS` | Reuse the list from the top when there are more clips than ideas. |

## Notes

- Markers are placed relative to the timeline start frame, which is what
  Resolve's `AddMarker` expects.
- Only one marker can live on a given frame, so a collision steps forward up to
  24 frames before giving up on that idea.
- Text+ mode is best-effort: it inserts the generator and then tries to write
  into its `StyledText` input. If Resolve won't let it, the card is still placed
  and you type the text in yourself.
- Nothing here deletes or moves existing clips or markers.

# NHT Capital_06 rebuild scaffold

`nht_capital_06.py` is the starting point for rebuilding the *NHT Capital_06*
timeline from the interview transcript (`../nht/AB_NHT_RM_V02.txt`). It builds
a **new** timeline called `NHT Capital_06 REBUILD` and never touches the one you
have open.

It:

1. puts the interview clip on the head of the new timeline. It looks in a media pool bin called `Interview` first, then the whole pool, for a clip whose name contains `AB_NHT_RM_V02`. If it can't find one it lists what is in the bin so you can set `INTERVIEW_CLIP_NAME`.
2. adds a marker for every interview line (green, with the transcript in the note), music cue (purple), and pause between lines (sky blue).

Run it the same way as `footage_ideas.py` (Workspace > Console > Py3, paste,
Enter). Settings are at the top of the file; `PLAN_ONLY = True` prints the beat
map without needing Resolve.

Notes:

- The transcript's timecodes start at `01:00:00:00`, so the interview is assumed to sit at the very start of the timeline. Marker positions are measured from its first frame.
- Frame rate comes from the project's timeline setting; the transcript only tells us it is at least 22 fps.
- The picture edit itself (which cutaways went where) is not in the transcript. This only lays the structure down so the cutaways and b-roll can be rebuilt against it.
- The auto-transcript probably misspells the speaker's name and writes "breath" for "breadth"; the markers carry it verbatim.

# Rebuilding Capital_06 from the older video's transcript

This is the route that actually rebuilds the *edit*. It finds where every line of
the older video (`../nht/AB_NHT_RM_V02.txt`) was said in the raw clips in your
`Interview` folder, and cuts the new timeline from those takes.

Heavy video work stays on your Mac; only small text files move around.

```bash
brew install ffmpeg
pip3 install faster-whisper
python3 nht/transcribe.py "/path/to/Interview" -o nht/transcripts
python3 nht/match.py nht/AB_NHT_RM_V02.txt nht/transcripts -o nht/edit_plan.json
```

1. `transcribe.py` writes a word-level transcript (`.json`, plus a readable `.txt`) for every clip. It can take a while; it skips clips it has already done.
2. `match.py` prints a cut list: which clip, which in/out, and a match score per line. Lines it is unsure of are flagged. If two clips are the same take (two camera angles), `--prefer <text in the clip name>` breaks the tie.
3. In Resolve, import the Interview folder (a bin named `Interview` is searched first), then run `build_from_plan.py` the same way as the other scripts. It builds `NHT Capital_06 REBUILD` and leaves the open timeline alone. Cuts are marked green (confident), yellow (check it), or red (nothing placed). Music cues from the older video are purple markers.

`python3 nht/test_match.py` checks the matcher against synthetic interviews.

Limits: the cut points come from Whisper's word timestamps, which can be a few
tenths of a second off, so trim by eye. The old video's b-roll, music and graphics
are not in a transcript, so only the interview picture is rebuilt.

# Gentle zoom-in on every photo

`photo_zoom_in.py` gives every photo on the **current** timeline a slow push-in (default 8%,
about the frame centre, never a zoom-out). Videos and titles are left alone.

Resolve's scripting API can't set Inspector keyframes, so it adds a Fusion Transform node with a keyframed
Size to each photo. That route is **untested against real Resolve**, so the script runs in steps: it
lists the photos, applies the zoom to **one** photo (`MODE = "first"`), reads the keyframes back, and only
does the rest when you set `MODE = "all"`. Duplicate the timeline before running `all`. Photos that already
have a Fusion comp are skipped. `ZOOM_AMOUNT` sets how much.
