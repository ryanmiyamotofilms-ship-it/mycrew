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

# DaVinci Resolve — swap zoom videos for the original photos

`zoom_to_photos.py` replaces the "zoom" videos on the open timeline with the
still photos they were made from. Each photo lands on the same track, at the same
spot, for the same length, with no zoom or keyframes on it, so you can keyframe
the move yourself.

## Run it

Same console as above (Workspace > Console > **Py3**, paste the file, Enter). Run
it twice:

1. **As it is.** `DRY_RUN = True` only prints the plan: every zoom clip it found
   and the photo it will use. Nothing changes.
2. Check the list, then set `DRY_RUN = False` and run again to make the swap.

Duplicate the timeline first (right-click it in the Media Pool > Duplicate
Timeline). The script also tries to make a `(before photos)` copy, and Ctrl+Z
undoes a swap.

## How it finds clips and photos

- A video clip counts as a zoom video when its timeline name, file name or
  folder name matches `ZOOM_PATTERN` (default: `zoom`, `zoom in/out`, `push in`,
  `ken burns`).
- The zoom words are stripped from the name to get the photo's name, so
  `IMG_1234_zoom_in.mp4` looks for `IMG_1234`. Photos are searched in the Media
  Pool first, then in the folder the zoom clip lives in and in `PHOTO_FOLDERS`.
  Photos found only on disk are imported into the Media Pool.
- Anything it can't match with confidence (no photo, or several equally good
  ones) is listed and left on the timeline untouched. Pair those by hand with
  `PHOTO_MAP`.

## Settings

| Setting | What it does |
| --- | --- |
| `DRY_RUN` | `True` prints the plan only. `False` makes the swap. |
| `ZOOM_PATTERN` | Regex that identifies zoom videos (and is stripped to find the photo name). |
| `TRACKS` | `None` for every video track, or a list like `[1, 2]`. |
| `PHOTO_FOLDERS` | Extra folders on disk to look for photos in. |
| `PHOTO_MAP` | Explicit `zoom clip name -> photo name or path` pairs. |
| `MAKE_BACKUP` | Try to duplicate the timeline before swapping. |

## Notes

- Clips are removed without rippling, so nothing downstream moves.
- If a photo comes in shorter than the zoom clip was, the script says which one;
  stills can be trimmed or extended on the timeline.
- Audio on the zoom clips (if they had any) is not touched.
- Written against Resolve's scripting API (`AppendToTimeline` with `trackIndex` /
  `recordFrame` needs a fairly recent Resolve 18.x or 19). Only the logic was
  tested here, against a stand-in for Resolve, not inside Resolve itself.
