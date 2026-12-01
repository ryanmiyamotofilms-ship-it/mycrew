#!/usr/bin/env python3
"""Swap the "zoom" videos on the open DaVinci Resolve timeline for the photos they were made from.

Each zoom clip is replaced by its source photo on the same track, starting at the
same spot, for the same length. The photo goes in flat: no zoom, no keyframes, so
you can keyframe the move yourself.

How to run it
-------------
Run it twice.
  1. As it is. DRY_RUN = True only prints the plan: which clips it found and which
     photo each one will get. Check the list, fix anything it got wrong (see
     ZOOM_PATTERN / PHOTO_MAP below).
  2. Set DRY_RUN = False and run it again to make the swap.

In Resolve: Workspace > Console, switch the console to "Py3", paste this whole
file in and hit Enter. `resolve` already exists in that console.

Before you apply it, duplicate the timeline (right-click it in the Media Pool >
Duplicate Timeline). The script also tries to make a copy itself, but Ctrl+Z and
a manual duplicate are the safety nets you can trust.
"""

import os
import re

# ---------------------------------------------------------------- settings --

DRY_RUN = True      # True = only print the plan. False = actually swap the clips.

# A video clip counts as a "zoom video" when its timeline name, its file name or
# its folder name matches this (case-insensitive). The matched words are also
# stripped from the name to work out which photo it came from, so
# "IMG_1234_zoom_in.mp4" is looked up as "IMG_1234".
ZOOM_PATTERN = r"zoom[\s._-]*(?:in|out)?|push[\s._-]*in|ken[\s._-]*burns"

TRACKS = None       # None = every video track, or a list such as [1, 2]
PHOTO_FOLDERS = []  # extra folders on disk to look for photos in, e.g. ["/Users/me/Photos/shoot"]
                    # (the folder each zoom clip lives in is always searched too)

# Explicit pairs for anything the name matching can't work out:
#   zoom clip name (with or without extension) -> photo file name, or a full path
PHOTO_MAP = {
    # "beach_push.mp4": "DSC_0042.jpg",
}

MAKE_BACKUP = True  # try to duplicate the timeline before swapping anything

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif", ".webp",
              ".bmp", ".psd", ".exr", ".dng", ".cr2", ".cr3", ".nef", ".arw"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mxf", ".avi", ".mkv", ".webm"}

# ------------------------------------------------------------------- setup --

ZOOM_RE = re.compile(ZOOM_PATTERN, re.IGNORECASE)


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


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def strip_ext(name):
    root, ext = os.path.splitext(name)
    return root if ext.lower() in IMAGE_EXTS | VIDEO_EXTS else name


def norm(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def photo_key(name):
    """'IMG_1234_zoom_in.mp4' -> 'img1234': the name with the zoom words and extension removed."""
    return norm(ZOOM_RE.sub(" ", strip_ext(os.path.basename(name))))


# ----------------------------------------------------------------- finding --

def find_zoom_clips(timeline, tracks):
    """Video clips whose name, file or folder looks like a zoom video."""
    found, seen = [], []
    for track in tracks:
        for item in timeline.GetItemListInTrack("video", track) or []:
            pool_item = item.GetMediaPoolItem()
            if not pool_item:
                continue  # titles, generators, compound clips
            path = pool_item.GetClipProperty("File Path") or ""
            name = item.GetName() or os.path.basename(path)
            seen.append(name)
            if ext_of(path) in IMAGE_EXTS:
                continue  # already a photo
            haystack = [name, os.path.basename(path), os.path.basename(os.path.dirname(path))]
            if any(ZOOM_RE.search(h) for h in haystack if h):
                found.append({"item": item, "pool_item": pool_item, "track": track,
                              "name": name, "path": path,
                              "start": item.GetStart(), "dur": item.GetDuration()})
    return found, seen


def pool_stills(folder, out):
    """Every still image in the Media Pool (all bins) -> {path: MediaPoolItem}."""
    for clip in folder.GetClipList() or []:
        path = clip.GetClipProperty("File Path") or ""
        if ext_of(path) in IMAGE_EXTS:
            out.setdefault(path, clip)
    for sub in folder.GetSubFolderList() or []:
        pool_stills(sub, out)


def disk_stills(folders, out):
    """Image files on disk that aren't in the Media Pool yet -> {path: None}."""
    for folder in folders:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if ext_of(name) in IMAGE_EXTS:
                out.setdefault(os.path.join(folder, name), None)


def choose(paths, cands):
    """One path out of several equally good ones, preferring photos already in the project."""
    if len(paths) == 1:
        return paths[0]
    in_pool = [p for p in paths if cands[p] is not None]
    return in_pool[0] if len(in_pool) == 1 else None


def match_photo(entry, cands, keys):
    """-> (photo_path, how) on success, (None, why) when there's no confident match."""
    for clip_name in (entry["name"], os.path.basename(entry["path"])):
        for k, v in PHOTO_MAP.items():
            if norm(strip_ext(k)) == norm(strip_ext(clip_name)):
                if os.path.isfile(v):
                    cands.setdefault(v, None)
                    keys.setdefault(v, norm(strip_ext(os.path.basename(v))))
                    return v, "from PHOTO_MAP"
                hits = [p for p in cands
                        if os.path.basename(p).lower() == v.lower() or keys[p] == norm(strip_ext(v))]
                return (hits[0], "from PHOTO_MAP") if hits else (None, "PHOTO_MAP photo %r not found" % v)

    key = photo_key(entry["name"]) or photo_key(entry["path"])
    if not key:
        return None, "nothing left of the name once the zoom words are removed"

    exact = [p for p in cands if keys[p] == key]
    if exact:
        pick = choose(exact, cands)
        if pick:
            return pick, "name match"
        return None, "ambiguous: " + ", ".join(os.path.basename(p) for p in exact)

    fuzzy = [p for p in cands
             if len(keys[p]) >= 4 and len(key) >= 4 and (key.startswith(keys[p]) or keys[p].startswith(key))]
    if fuzzy:
        pick = choose(fuzzy, cands)
        if pick:
            return pick, "partial name match, check it"
        return None, "ambiguous: " + ", ".join(os.path.basename(p) for p in fuzzy)

    return None, "no photo named like %r" % key


# ----------------------------------------------------------------- swapping --

def source_range(entry):
    """Which part of the zoom video was on the timeline, so it can be put back if a swap fails."""
    first = getattr(entry["item"], "GetSourceStartFrame", None)
    last = getattr(entry["item"], "GetSourceEndFrame", None)
    if not first or not last:
        return None
    return {"mediaPoolItem": entry["pool_item"], "startFrame": int(first()), "endFrame": int(last()),
            "mediaType": 1, "trackIndex": entry["track"], "recordFrame": entry["start"]}


def item_at(timeline, track, frame):
    for it in timeline.GetItemListInTrack("video", track) or []:
        if it.GetStart() == frame:
            return it
    return None


def swap_one(timeline, pool, entry, photo):
    """Replace one zoom clip with a photo. Returns (status, message); status is ok / warn / fail."""
    track, start, dur = entry["track"], entry["start"], entry["dur"]
    undo = source_range(entry)

    if not timeline.DeleteClips([entry["item"]], False):
        return "fail", "couldn't remove the zoom clip (is V%d locked?)" % track

    placed = pool.AppendToTimeline([{
        "mediaPoolItem": photo, "startFrame": 0, "endFrame": dur - 1,
        "mediaType": 1, "trackIndex": track, "recordFrame": start,
    }])
    new = item_at(timeline, track, start) if placed else None
    if not new:
        restored = bool(undo and pool.AppendToTimeline([undo]))
        return "fail", ("couldn't place the photo; the zoom clip was put back" if restored
                        else "couldn't place the photo and the zoom clip is gone: press Ctrl+Z")
    if new.GetDuration() != dur:
        return "warn", "photo is %d frames, the zoom clip was %d: trim or extend it" % (new.GetDuration(), dur)
    return "ok", ""


def make_backup(project, timeline):
    duplicate = getattr(timeline, "DuplicateTimeline", None)
    if not duplicate:
        return None
    name = timeline.GetName() + " (before photos)"
    try:
        copy = duplicate(name)
    except Exception:
        copy = None
    # Duplicating can leave Resolve sitting on the copy; make sure the edits hit the original.
    project.SetCurrentTimeline(timeline)
    current = project.GetCurrentTimeline()
    if not current or current.GetName() != timeline.GetName():
        raise SystemExit("Backup left a different timeline open. Open %r and run again." % timeline.GetName())
    return name if copy else None


# --------------------------------------------------------------------- main --

def main():
    app = get_resolve()
    project = app.GetProjectManager().GetCurrentProject()
    if not project:
        raise SystemExit("No project open.")
    timeline = project.GetCurrentTimeline()
    if not timeline:
        raise SystemExit("No timeline open. Open the one you want and run again.")
    pool = project.GetMediaPool()

    try:
        fps = float(project.GetSetting("timelineFrameRate"))
    except (TypeError, ValueError):
        fps = 24.0

    print("Timeline: %s  (%.3f fps)  %s" % (timeline.GetName(), fps, "DRY RUN" if DRY_RUN else "APPLYING"))

    if not DRY_RUN and MAKE_BACKUP:
        name = make_backup(project, timeline)
        print("Backup timeline: %s" % (name or "couldn't make one: duplicate it by hand if you want a copy"))

    tracks = TRACKS or range(1, timeline.GetTrackCount("video") + 1)
    zooms, seen = find_zoom_clips(timeline, tracks)
    if not zooms:
        print("No zoom clips found with ZOOM_PATTERN = %r." % ZOOM_PATTERN)
        if seen:
            print("Clip names on those tracks (adjust ZOOM_PATTERN to catch yours):")
            for n in seen[:15]:
                print("   ", n)
        return
    print("Found %d zoom clip(s)." % len(zooms))

    # Where photos might be: already in the Media Pool, or sitting next to the zoom clips on disk.
    cands = {}
    pool_stills(pool.GetRootFolder(), cands)
    folders = list(PHOTO_FOLDERS) + [os.path.dirname(z["path"]) for z in zooms if z["path"]]
    disk_stills(dict.fromkeys(f for f in folders if f), cands)
    keys = {p: norm(strip_ext(os.path.basename(p))) for p in cands}
    print("Photos available: %d (%d already in the Media Pool)\n" %
          (len(cands), sum(1 for v in cands.values() if v is not None)))

    plan, unmatched = [], []
    for z in zooms:
        photo, how = match_photo(z, cands, keys)
        tag = "V%d  %s  %-34s %4df" % (z["track"], frames_to_tc(z["start"], fps), z["name"][:34], z["dur"])
        if photo:
            plan.append((z, photo))
            print("  %s  ->  %s  [%s%s]" % (tag, os.path.basename(photo), how,
                                           "" if cands[photo] is not None else ", will import"))
        else:
            unmatched.append((z, how))
            print("  %s  ->  ??  %s" % (tag, how))

    if unmatched:
        print("\n%d clip(s) have no photo and will be left alone. Point them at one with PHOTO_MAP."
              % len(unmatched))
    if DRY_RUN:
        print("\nDry run only, nothing was changed. Set DRY_RUN = False and run again to swap %d clip(s)."
              % len(plan))
        return

    counts = {"ok": 0, "warn": 0, "fail": 0}
    for z, path in plan:
        photo = cands[path]
        if photo is None:
            imported = pool.ImportMedia([path]) or []
            photo = cands[path] = imported[0] if imported else None
        if photo is None:
            status, msg = "fail", "couldn't import %s" % path
        else:
            status, msg = swap_one(timeline, pool, z, photo)
        counts[status] += 1
        if status != "ok":
            print("  ! V%d %s %s: %s" % (z["track"], frames_to_tc(z["start"], fps), z["name"], msg))

    print("\nSwapped %d, with a warning %d, failed %d, no photo found %d." %
          (counts["ok"], counts["warn"], counts["fail"], len(unmatched)))
    print("Photos are flat: add your keyframes in the Inspector (Zoom / Position). Ctrl+Z undoes a swap.")
    print("If the zoom videos carried audio, check the audio tracks: they weren't touched.")


main()
