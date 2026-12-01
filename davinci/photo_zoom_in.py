#!/usr/bin/env python3
"""Give every photo on the CURRENT Resolve timeline a slow, gentle push-in (never a zoom-out).

Each photo gets a Fusion Transform node whose Size is keyframed from 1.00 at the first
frame to 1.00 + ZOOM_AMOUNT at the last, zooming about the centre of the frame. Videos,
titles and anything else are not touched.

Resolve's scripting API can't set Inspector keyframes, so this goes through a Fusion
comp on each photo. That route is untested against a real Resolve install, so the script
is built to fail safely:

  MODE = "list"   just lists the photos it found
  MODE = "first"  (default) lists them, then applies the zoom to the FIRST photo only and
                  reads the keyframes back to check they took. Look at it in the viewer.
  MODE = "all"    applies to every photo; stops at the first one that doesn't verify.

Before running "all", duplicate the timeline (Media Pool > right-click it > Duplicate Timeline).
To undo a photo by hand: Fusion page > select the clip > File > Clear (or delete the comp
in the Inspector's Fusion tab).

How to run it: Workspace > Console > Py3, paste this whole file in, press Enter.
"""

# ---------------------------------------------------------------- settings --

MODE = "first"                  # "list" | "first" | "all"
ZOOM_AMOUNT = 0.08              # total push-in over the photo: 0.08 = ends 8% bigger. Keep it > 0.
SKIP_PHOTOS_WITH_FUSION = True  # leave photos alone that already have a Fusion comp
PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".webp", ".bmp", ".psd")

# ------------------------------------------------------------------- script --


def get_resolve():
    try:
        return resolve  # noqa: F821 - predefined inside Resolve's console
    except NameError:
        pass
    try:
        import DaVinciResolveScript as dvr
    except ImportError:
        raise SystemExit("Couldn't import DaVinciResolveScript. Run this from Resolve's console "
                         "(Workspace > Console, Py3 tab) or set RESOLVE_SCRIPT_API and RESOLVE_SCRIPT_LIB first.")
    app = dvr.scriptapp("Resolve")
    if app is None:
        raise SystemExit("Resolve isn't running, or external scripting is off "
                         "(Preferences > System > General > External scripting using: Local).")
    return app


def is_photo(item):
    mpi = item.GetMediaPoolItem()
    if mpi is None:
        return False
    path = (mpi.GetClipProperty("File Path") or mpi.GetClipProperty("File Name") or "").lower()
    kind = (mpi.GetClipProperty("Type") or "").lower()
    return path.endswith(PHOTO_EXTS) or "still" in kind


def photo_items(timeline):
    found = []
    for track in range(1, (timeline.GetTrackCount("video") or 0) + 1):
        for item in timeline.GetItemListInTrack("video", track) or []:
            if is_photo(item):
                found.append((track, item))
    return found


def wired(dst, src):
    """True if dst's main Input is fed by src."""
    try:
        out = dst.Input.GetConnectedOutput()
        return out is not None and out.GetTool().Name == src.Name
    except Exception:
        return False


def connect(dst, src):
    attempts = (lambda: setattr(dst, "Input", src.Output),
                lambda: dst.Input.ConnectTo(src.Output),
                lambda: dst.ConnectInput("Input", src))
    for attempt in attempts:
        try:
            attempt()
        except Exception:
            pass
        if wired(dst, src):
            return True
    return False


def remove_new_comp(item, count_before):
    try:
        names = item.GetFusionCompNameList() or []
        if len(names) > count_before:
            item.DeleteFusionCompByName(names[-1])
    except Exception:
        pass


def add_push_in(item):
    """Returns (ok, message). Leaves the photo as it was if anything fails."""
    before = item.GetFusionCompCount() or 0
    if before and SKIP_PHOTOS_WITH_FUSION:
        return False, "already has a Fusion comp, left alone"
    comp = item.AddFusionComp()
    if not comp:
        return False, "Resolve wouldn't add a Fusion comp"
    try:
        mi, mo = comp.FindTool("MediaIn1"), comp.FindTool("MediaOut1")
        if not mi or not mo:
            raise RuntimeError("new comp has no MediaIn1/MediaOut1")
        tr = comp.AddTool("Transform", -32768, -32768)
        if not tr:
            raise RuntimeError("couldn't add a Transform node")
        if not (connect(tr, mi) and connect(mo, tr)):
            raise RuntimeError("couldn't wire the Transform between MediaIn1 and MediaOut1")
        try:
            start = int(comp.GetAttrs()["COMPN_RenderStart"])
        except Exception:
            start = 0
        end = start + max(2, int(item.GetDuration())) - 1
        tr.AddModifier("Size", "BezierSpline")
        tr.SetInput("Size", 1.0, start)
        tr.SetInput("Size", 1.0 + ZOOM_AMOUNT, end)
        a, mid, b = tr.GetInput("Size", start), tr.GetInput("Size", (start + end) / 2.0), tr.GetInput("Size", end)
        if not (abs(a - 1.0) < 0.001 and abs(b - (1.0 + ZOOM_AMOUNT)) < 0.001 and a < mid < b):
            raise RuntimeError("keyframes didn't read back as a zoom-in (start %s, middle %s, end %s)" % (a, mid, b))
    except Exception as e:
        remove_new_comp(item, before)
        return False, "%s; removed the comp I added" % e
    return True, "zoom 1.00 -> %.2f" % (1.0 + ZOOM_AMOUNT)


def main():
    if ZOOM_AMOUNT <= 0:
        raise SystemExit("ZOOM_AMOUNT must be above 0 (a zoom-in).")
    project = get_resolve().GetProjectManager().GetCurrentProject()
    timeline = project.GetCurrentTimeline() if project else None
    if not timeline:
        raise SystemExit("No timeline open.")
    photos = photo_items(timeline)
    print("Timeline: %s - %d photos found." % (timeline.GetName(), len(photos)))
    for track, item in photos:
        print("  V%d  %s" % (track, item.GetName()))
    if MODE == "list" or not photos:
        return
    fresh = [p for p in photos if not (SKIP_PHOTOS_WITH_FUSION and p[1].GetFusionCompCount())]
    targets = fresh[:1] if MODE == "first" else photos
    done, stopped = 0, False
    for track, item in targets:
        ok, msg = add_push_in(item)
        print("  %s V%d %s: %s" % ("ok " if ok else "!! ", track, item.GetName(), msg))
        if ok:
            done += 1
        elif "left alone" not in msg:
            print("Stopping: this didn't work, so I won't try the rest.")
            stopped = True
            break
    if stopped:
        print("Nothing else was changed. Tell me the message above and I'll adjust the script.")
    elif MODE == "first":
        print("Check that photo in the viewer. If it zooms in smoothly, set MODE = \"all\" and run again "
              "(duplicate the timeline first). The photo you just did is skipped on the next run.")
    else:
        print("Done: %d of %d photos." % (done, len(photos)))


main()
