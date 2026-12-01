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

## Pull a quote — `pull_quote.py`

Finds a spoken line on the open timeline and pulls it up: parks the playhead on it,
drops a range marker over it holding the full sentence, and prints IN / OUT
timecodes and the text. Paste it into the Py3 console like the script above.

- Set `QUOTE` at the top. The start of the line is enough; matching is fuzzy and
  can span several subtitle entries.
- It reads the timeline's subtitle track(s), so transcribe first (Timeline > Create
  Subtitles from Audio, Studio only) or set `TRANSCRIBE_IF_MISSING = True`.
- `EXTEND_TO_SENTENCE_END` runs the range on to the end of the sentence.
  In/out are caption-level, so expect to trim a few frames by eye.
- If nothing clears `MIN_SCORE` it prints the closest text it found instead.

## Reconnect footage — `relink_footage.py`

Relinks offline media pool clips to files on one drive (default `/Volumes/26_SwimCA`).
Timeline clips reconnect on their own because they point at the pool clips.

- Mount the drive first, then paste into the Py3 console. Set `DRY_RUN = True` to
  preview without changing anything.
- Matches by file name, case-insensitive. If a name exists in several places
  (camera files like `C0001.MP4`), it picks the copy whose parent folders best match
  the clip's old path. On a tie it **skips** the clip and lists it rather than guess.
- Only touches clips whose file is missing, unless `RELINK_ALL = True`.
- Clips with no file on the drive are listed at the end so you know what lives
  elsewhere. Image sequences aren't matched; relink those by hand.
- No-code alternative: select the offline clips in the Media Pool, right-click >
  Relink Selected Clips, and pick the drive's top folder.

## Notes

- Markers are placed relative to the timeline start frame, which is what
  Resolve's `AddMarker` expects.
- Only one marker can live on a given frame, so a collision steps forward up to
  24 frames before giving up on that idea.
- Text+ mode is best-effort: it inserts the generator and then tries to write
  into its `StyledText` input. If Resolve won't let it, the card is still placed
  and you type the text in yourself.
- Nothing here deletes or moves existing clips or markers.
