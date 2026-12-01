#!/usr/bin/env python3
"""Reconnect offline footage in the current DaVinci Resolve project to files on one drive.

How it works
------------
1. Walks DRIVE_ROOT once and indexes every file by name.
2. Walks the whole media pool and picks out clips whose file is missing on disk.
3. Finds each one by file name on the drive and relinks it with MediaPool.RelinkClips.
   Timeline clips follow automatically because they point at the media pool clips.

If the same file name exists in more than one place (camera files like C0001.MP4 do),
it picks the copy whose folder path best matches where the clip used to live. If that
is still a tie it SKIPS the clip and tells you, rather than guessing.

How to run it
-------------
In Resolve: Workspace > Console, switch to "Py3", paste this whole file, hit Enter.
`resolve` already exists in that console. The drive has to be mounted first.

Set DRY_RUN = True to print what it would do without touching the project.
"""

import os

# ---------------------------------------------------------------- settings --

DRIVE_ROOT = "/Volumes/26_SwimCA"   # Windows: "E:\\26_SwimCA" or whatever letter it mounts as
RELINK_ALL = False                  # False = only clips whose file is missing. True = repoint every clip found on the drive.
DRY_RUN = False                     # True = report only, change nothing.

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


# ----------------------------------------------------------------- helpers --

def index_drive(root):
    """{lowercase file name: [full path, ...]} for everything under root."""
    index = {}
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "$RECYCLE.BIN"]
        for name in filenames:
            if name.startswith("."):
                continue
            index.setdefault(name.lower(), []).append(os.path.join(dirpath, name))
            count += 1
    print("Indexed %d files on %s." % (count, root))
    return index


def collect_clips(folder, out):
    """Every media pool clip under `folder`, recursively."""
    out.extend(folder.GetClipList() or [])
    for sub in folder.GetSubFolderList() or []:
        collect_clips(sub, out)
    return out


def trail_score(a, b):
    """How many trailing path components (file name, parent folder, ...) agree."""
    pa = a.replace("\\", "/").lower().split("/")
    pb = b.replace("\\", "/").lower().split("/")
    n = 0
    while n < min(len(pa), len(pb)) and pa[-1 - n] == pb[-1 - n]:
        n += 1
    return n


def pick_candidate(old_path, candidates):
    """Return (path, None) for a clear winner, or (None, reason)."""
    if len(candidates) == 1:
        return candidates[0], None
    ranked = sorted(((trail_score(old_path, c), c) for c in candidates), reverse=True)
    if ranked[0][0] > ranked[1][0]:
        return ranked[0][1], None
    return None, "%d copies on the drive, none matches the old folder better" % len(candidates)


# --------------------------------------------------------------------- main --

def main():
    app = get_resolve()
    project = app.GetProjectManager().GetCurrentProject()
    if not project:
        raise SystemExit("No project open.")
    pool = project.GetMediaPool()

    if not os.path.isdir(DRIVE_ROOT):
        vols = "/Volumes"
        found = sorted(os.listdir(vols)) if os.path.isdir(vols) else []
        raise SystemExit("%s isn't mounted. Drives I can see in %s: %s" % (DRIVE_ROOT, vols, found or "none"))

    print("Project: %s" % project.GetName())
    index = index_drive(DRIVE_ROOT)

    clips = collect_clips(pool.GetRootFolder(), [])
    todo = []          # (clip, old_path, new_path)
    ambiguous = []     # (old_path, reason)
    missing = []       # old_path
    online = skipped = 0
    for clip in clips:
        old = clip.GetClipProperty("File Path") or ""
        if not old:
            skipped += 1   # timelines, compound clips, generators have no file
            continue
        if os.path.exists(old) and not RELINK_ALL:
            online += 1
            continue
        candidates = index.get(os.path.basename(old.replace("\\", "/")).lower(), [])
        if not candidates:
            missing.append(old)
            continue
        new, why = pick_candidate(old, candidates)
        if new is None:
            ambiguous.append((old, why))
        elif os.path.normpath(new) != os.path.normpath(old):
            todo.append((clip, old, new))
        else:
            online += 1

    print("Media pool: %d clips with files, %d already online, %d without a file."
          % (len(clips) - skipped, online, skipped))
    print("To relink: %d   Ambiguous: %d   Not on the drive: %d" % (len(todo), len(ambiguous), len(missing)))

    # RelinkClips takes a folder, so batch the clips by the folder their new file lives in.
    by_dir = {}
    for clip, old, new in todo:
        by_dir.setdefault(os.path.dirname(new), []).append((clip, new))

    relinked = failed = 0
    for folder, group in sorted(by_dir.items()):
        if DRY_RUN:
            print("  [dry run] %d clip(s) -> %s" % (len(group), folder))
            relinked += len(group)
            continue
        ok = pool.RelinkClips([c for c, _ in group], folder)
        # Don't trust the return value alone: re-read the path and see if it's really there.
        good = sum(1 for c, new in group if os.path.exists(c.GetClipProperty("File Path") or ""))
        if ok and good == len(group):
            relinked += good
        else:
            relinked += good
            failed += len(group) - good
            print("  ! only %d of %d relinked in %s" % (good, len(group), folder))

    print("")
    print("%s %d clip(s).%s" % ("Would relink" if DRY_RUN else "Relinked", relinked,
                               ("  Failed: %d." % failed) if failed else ""))
    for old, why in ambiguous:
        print("  ? skipped %s  (%s)" % (old, why))
    for old in missing[:30]:
        print("  - not on %s: %s" % (os.path.basename(DRIVE_ROOT), old))
    if len(missing) > 30:
        print("  ... and %d more not on the drive." % (len(missing) - 30))
    print("Done.")


main()
