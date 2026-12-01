#!/usr/bin/env python3
"""Build a new timeline in DaVinci Resolve from nht/edit_plan.json (written by nht/match.py).

For every cut in the plan it takes the matched piece of the raw interview clip and
appends it to a NEW timeline, in the order the older video used them. Each cut gets a
marker with the line that is spoken: green = confident match, yellow = check it,
red = no match found (nothing placed there). Music cues from the older video become
purple markers at the point they sat in it. Your open timeline is never touched.

How to run it
-------------
1. Put the interview clips in the media pool (a bin called "Interview" is searched first).
2. Resolve > Workspace > Console > Py3, paste this whole file in, press Enter.
   (Or: exec(open("/full/path/to/build_from_plan.py").read()))
3. If it can't find edit_plan.json, set PLAN_PATH below to its full path.
"""
import json
import os

# ---------------------------------------------------------------- settings --

PLAN_PATH = ""                           # full path to edit_plan.json; blank = look in the usual places
TIMELINE_NAME = "NHT Capital_06 REBUILD"
INTERVIEW_BIN = "Interview"              # bin searched first (any depth); "" = whole media pool
COLORS = {"ok": "Green", "check": "Yellow", "none": "Red", "cue": "Purple"}
FALLBACK_FPS = 24.0

# ------------------------------------------------------------------- script --

SEARCH = ["edit_plan.json", "nht/edit_plan.json", "~/mycrew/nht/edit_plan.json", "~/Documents/mycrew/nht/edit_plan.json",
          "~/Downloads/edit_plan.json", "~/Desktop/edit_plan.json"]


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


def load_plan():
    for p in ([PLAN_PATH] if PLAN_PATH else SEARCH):
        p = os.path.expanduser(p)
        if os.path.exists(p):
            print("Plan: %s" % p)
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
    raise SystemExit("Couldn't find edit_plan.json. Set PLAN_PATH at the top of this script to its full path.")


def find_folder(folder, name):
    if (folder.GetName() or "").lower() == name.lower():
        return folder
    for sub in folder.GetSubFolderList() or []:
        hit = find_folder(sub, name)
        if hit:
            return hit
    return None


def collect_clips(folder, out):
    out.extend(folder.GetClipList() or [])
    for sub in folder.GetSubFolderList() or []:
        collect_clips(sub, out)
    return out


def clip_index(pool):
    root = pool.GetRootFolder()
    bin_ = find_folder(root, INTERVIEW_BIN) if INTERVIEW_BIN else None
    clips = collect_clips(bin_ or root, [])
    index = {}
    for c in clips:
        for key in (c.GetName(), c.GetClipProperty("File Name")):
            if key:
                index.setdefault(key.lower(), c)
    return index, bin_ is not None, len(clips)


def lookup(index, name):
    hit = index.get(name.lower())
    if hit:
        return hit
    stem = os.path.splitext(name)[0].lower()
    for key, clip in index.items():
        if os.path.splitext(key)[0] == stem:
            return clip
    return None


def unique_timeline_name(project, base):
    taken = set()
    for i in range(1, (project.GetTimelineCount() or 0) + 1):
        tl = project.GetTimelineByIndex(i)
        if tl:
            taken.add(tl.GetName())
    name, n = base, 2
    while name in taken:
        name = "%s (%d)" % (base, n)
        n += 1
    return name


def clip_fps(clip):
    try:
        return float(clip.GetClipProperty("FPS")) or FALLBACK_FPS
    except (TypeError, ValueError):
        return FALLBACK_FPS


def add_marker(timeline, rel, color, name, note):
    for nudge in range(0, 12):  # one marker per frame: step off a collision
        if timeline.AddMarker(rel + nudge, color, name, note, 1):
            return True
    return False


def main():
    plan = load_plan()
    app = get_resolve()
    project = app.GetProjectManager().GetCurrentProject()
    if not project:
        raise SystemExit("No project open.")
    pool = project.GetMediaPool()
    index, in_bin, n_clips = clip_index(pool)
    print("%d clips visible in %s." % (n_clips, "the %r bin" % INTERVIEW_BIN if in_bin else "the media pool"))
    if not index:
        raise SystemExit("No clips found. Import the interview clips into the media pool first.")
    needed = sorted(set(i["clip"] for i in plan["items"] if i["type"] == "cut" and i["clip"]))
    missing = [n for n in needed if not lookup(index, n)]
    if missing:
        print("  ! Not in the media pool (those cuts will be skipped): %s" % ", ".join(missing))

    name = unique_timeline_name(project, TIMELINE_NAME)
    timeline = pool.CreateEmptyTimeline(name)
    if not timeline:
        raise SystemExit("Couldn't create a timeline called %r." % name)
    project.SetCurrentTimeline(timeline)
    origin = timeline.GetStartFrame()
    try:
        tl_fps = float(project.GetSetting("timelineFrameRate"))
    except (TypeError, ValueError):
        tl_fps = FALLBACK_FPS
    print("New timeline: %s  (%.3f fps)" % (timeline.GetName(), tl_fps))

    end_rel, placed, flagged, skipped = 0, 0, 0, 0
    for item in plan["items"]:
        if item["type"] == "cue":
            add_marker(timeline, end_rel, COLORS["cue"], item["label"],
                       "%s (%.1fs in the older video). Music / sting goes here." % (item["label"], item["ref_seconds"]))
            continue
        label = "%d.%d" % (item["segment"], item["n"])
        clip = lookup(index, item["clip"]) if item["clip"] else None
        if clip is None:
            skipped += 1
            why = "NO MATCH in the interview transcripts" if not item["clip"] else "clip %s not in the media pool" % item["clip"]
            add_marker(timeline, end_rel, COLORS["none"], "%s MISSING" % label, "%s\n\n%s" % (why, item["text"]))
            continue
        fps = clip_fps(clip)
        start_f, end_f = int(round(item["src_in"] * fps)), int(round(item["src_out"] * fps))
        placed_items = pool.AppendToTimeline([{"mediaPoolItem": clip, "startFrame": start_f, "endFrame": end_f}])
        if not placed_items:
            skipped += 1
            add_marker(timeline, end_rel, COLORS["none"], "%s FAILED" % label, "Resolve wouldn't place this cut.\n\n%s" % item["text"])
            continue
        placed += 1
        first = placed_items[0]
        rel = first.GetStart() - origin
        end_rel = max(end_rel, first.GetStart() + first.GetDuration() - origin)
        check = bool(item["flag"])
        flagged += 1 if check else 0
        note = "%s  %.1f-%.1fs  match %.2f\n\n%s" % (item["clip"], item["src_in"], item["src_out"], item["score"], item["text"])
        for alt in item.get("alts", [])[:2]:
            note += "\n\nAlso found: %s  %.1f-%.1fs  (%.2f)" % (alt["clip"], alt["src_in"], alt["src_out"], alt["score"])
        add_marker(timeline, rel, COLORS["check" if check else "ok"], ("CHECK " if check else "") + label, note)

    print("Placed %d cuts (%d to check), %d skipped. Timeline is %.1fs long." % (placed, flagged, skipped, end_rel / tl_fps))
    print("Done. Your open timeline was not touched.")


main()
