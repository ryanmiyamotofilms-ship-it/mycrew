#!/usr/bin/env python3
"""Scaffold a rebuild of "NHT Capital_06" from the AB_NHT_RM_V02 interview transcript.

What it does
------------
1. Makes a NEW timeline (your open Capital_06 is never touched).
2. Drops the interview clip from the media pool (the "Interview" bin first) onto the
   start of that timeline.
3. Marks every interview line, music cue and pause between lines, with the transcript
   in the marker note, so you can read what is being said at any point and lay the
   cutaways / b-roll against it.

How to run it
-------------
Same as footage_ideas.py: Resolve > Workspace > Console > Py3 tab, paste this whole
file in, press Enter. `resolve` already exists in that console. See README.md.

Set PLAN_ONLY = True to just print the beat map without touching Resolve.
"""

# ---------------------------------------------------------------- settings --

TIMELINE_NAME = "NHT Capital_06 REBUILD"
INTERVIEW_CLIP_NAME = "AB_NHT_RM_V02"  # matched as a substring of the media pool clip name
INTERVIEW_BIN = "Interview"     # bin searched first (any depth); "" = search the whole pool
ADD_INTERVIEW = True            # put the interview clip on the new timeline
MARK_GAPS = True                # also mark the pauses between lines
MIN_GAP_SECONDS = 0.5           # ignore pauses shorter than this
PLAN_ONLY = False               # True = print the beat map and stop (no Resolve needed)
FALLBACK_FPS = 24.0             # only used if Resolve won't report the timeline frame rate
COLORS = {"interview": "Green", "music": "Purple", "gap": "Sky"}  # any Resolve marker colour

# ------------------------------------------------------------------- script --

# (in, out, kind, label, transcript) straight from AB_NHT_RM_V02.txt. Timecodes are the
# transcript's own; the interview is assumed to start at 01:00:00:00 and sit at the head of the
# timeline. Labels are mine, rename freely. Transcript text is verbatim from the
# auto-transcript. TODO: confirm the spoken name (likely "Jayachandran") and "breath" (likely "breadth").
SEGMENTS = [
    ("01:00:00:00", "01:00:02:08", "music", "Music - open",
     "(Music)"),
    ("01:00:03:13", "01:00:25:12", "interview", "Welcome - Priya joined 2018",
     "Hi, I'm Priya Jaya Chenran. I joined NHT in 2018 and I'm delighted to welcome you to our "
     "organization. Whether you're joining us as a new staff member or a new member of our board, "
     "I hope as you get to know us, you come to understand what makes this organization so special "
     "and why I believe our work is more important than ever."),
    ("01:00:25:12", "01:00:28:08", "music", "Music - sting",
     "(Music)"),
    ("01:00:28:08", "01:01:26:05", "interview", "Founded 1986 - preservation",
     "NHT was founded in 1986 around a relatively simple idea, holding on to the affordable homes "
     "that we work so hard to create. Preservation is in our DNA. Over time though, we've learned "
     "that preservation is much more than acquiring or rehabilitating a building. You need "
     "financing. You need thoughtful development and stewardship. You need public policy, "
     "advocacy, and action. You need to think about sustainability in the wake of rising operating "
     "costs. And most importantly, you need to listen to and partner with the residents who live "
     "in our communities. So, NHT has evolved. Today, we don't work on a single aspect of the "
     "affordable housing crisis. We work across all of the systems that make housing possible and "
     "that make it last for generations. That breath is what attracted me to NHT and continues to "
     "excite me about our work."),
    ("01:01:28:08", "01:01:29:14", "music", "Music - sting",
     "(Music)"),
    ("01:01:29:14", "01:02:57:20", "interview", "Systems challenge - the whole pie",
     "Most people think solving the affordable housing crisis means building more homes. We "
     "certainly need more housing, but I've spent enough time in this field to know that "
     "construction alone isn't going to solve the problem. Housing is a systems challenge. That's "
     "why NHT brings together different business lines and areas of expertise under one roof. We "
     "own, develop, preserve, and steward housing. Our lending team offers scarce capital to "
     "affordable housing owners and communities. Our policy team takes lessons from our work and "
     "translates them into new and better housing policy. Our work helps affordable homes stay "
     "healthy, resilient, and more cost-effective to operate. And our community outreach and "
     "impact team works directly with residents to provide services and opportunities for "
     "residents to directly shape their own homes and communities. Each of these areas is "
     "important in its own right, but the real opportunity and NHT's unique value or special "
     "sauce is what happens when we connect them. I think of these as the different ingredients "
     "required to make and keep homes affordable. Many organizations specialize in one "
     "ingredient. NHT has the unique opportunity and privilege to bring them together and to see "
     "the whole pie. It's what makes us so special."),
    ("01:03:01:17", "01:03:55:03", "interview", "What success means",
     "For me, success isn't simply about NHT getting bigger. It's about NHT having greater "
     "impact. I want us to be an organization that looks around corners, that understands that "
     "the housing landscape is changing and is willing to adapt along with it. I want us to ask "
     "hard questions about what works, what doesn't work, and how NHT can make a contribution "
     "that is uniquely ours. That means continuing to preserve affordable homes while finding new "
     "and better ways to create them. It means strengthening the financial sustainability of our "
     "work so that the homes we create today remain affordable for generations. It means testing "
     "new ideas and when they work, using our policy platform and partnerships to bring those "
     "ideas to scale. And it means continuing to put residents at the center of our work."),
    ("01:03:58:15", "01:04:08:16", "interview", "It will take all of us",
     "It will take all of us. One of the things I've learned about affordable housing is that no "
     "one organization, and certainly no one person, can solve these challenges alone."),
    ("01:04:09:20", "01:04:38:09", "interview", "Who it takes - people and partners",
     "It takes people who understand finance and people who understand communities, developers "
     "and policy experts, lenders and resident leaders, people who know how to operate buildings, "
     "and people who can imagine new and better ways of doing things. It also takes strong "
     "partners. Our residents, community organizations, funders, investors, policymakers, board "
     "members and peers across the affordable housing field."),
    ("01:04:39:10", "01:04:57:19", "interview", "What it asks of us internally",
     "It requires something from each of us internally too. We need to be curious. We need to "
     "collaborate across teams rather than thinking about our work in silos. We need to be "
     "willing to challenge assumptions and learn new things. And we need to remain focused on why "
     "we're here."),
    ("01:04:58:21", "01:05:21:19", "interview", "Close - a safe, decent home",
     "A safe, decent and affordable home is foundational. It affects people's health, economic "
     "opportunity, education and ability to thrive. Our job is not simply to create housing "
     "today. It's about helping people build better housing systems so that affordable homes "
     "remain strong and affordable for communities for generations."),
]


def get_resolve():
    try:
        return resolve  # noqa: F821 - predefined inside Resolve's console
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


def tc_to_frames(tc, fps):
    fps = int(round(fps)) or 24
    h, m, s, f = [int(p) for p in tc.split(":")]
    return ((h * 60 + m) * 60 + s) * fps + f


def frames_to_tc(frame, fps):
    fps = int(round(fps)) or 24
    h, rem = divmod(int(frame), 3600 * fps)
    m, rem = divmod(rem, 60 * fps)
    s, f = divmod(rem, fps)
    return "%02d:%02d:%02d:%02d" % (h, m, s, f)


def build_events(fps):
    """[(rel_frame, duration_frames, color, name, note), ...] with frames measured from the interview's first frame."""
    origin = tc_to_frames(SEGMENTS[0][0], fps)
    events, talk_n, prev_out = [], 0, None
    for tc_in, tc_out, kind, label, text in SEGMENTS:
        a, b = tc_to_frames(tc_in, fps), tc_to_frames(tc_out, fps)
        if prev_out is not None and MARK_GAPS and (a - prev_out) / float(fps) >= MIN_GAP_SECONDS:
            gap = (a - prev_out) / float(fps)
            events.append((prev_out - origin, a - prev_out, COLORS["gap"], "Pause %.1fs" % gap,
                           "Pause between lines (%.1fs). Likely a cut point: room for a cutaway, b-roll or a music swell." % gap))
        prev_out = b
        if kind == "interview":
            talk_n += 1
            name = "INT %d - %s" % (talk_n, label)
            note = "%s - %s  (%.1fs)\n\n%s" % (tc_in, tc_out, (b - a) / float(fps), text)
        else:
            name = label
            note = "%s - %s  (%.1fs)" % (tc_in, tc_out, (b - a) / float(fps))
        events.append((a - origin, max(1, b - a), COLORS[kind], name, note))
    return events


def print_plan(events, fps):
    print("Beat map (%d markers, %.3f fps):" % (len(events), fps))
    for rel, dur, color, name, _note in events:
        print("  +%s  %5.1fs  %-7s %s" % (frames_to_tc(rel, fps), dur / float(fps), color, name))


def find_folder(folder, name):
    if (folder.GetName() or "").lower() == name.lower():
        return folder
    for sub in folder.GetSubFolderList() or []:
        hit = find_folder(sub, name)
        if hit:
            return hit
    return None


def find_clip(folder, needle):
    for clip in folder.GetClipList() or []:
        if needle.lower() in (clip.GetName() or "").lower():
            return clip
    for sub in folder.GetSubFolderList() or []:
        hit = find_clip(sub, needle)
        if hit:
            return hit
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


def main():
    if PLAN_ONLY:
        print_plan(build_events(FALLBACK_FPS), FALLBACK_FPS)
        return
    app = get_resolve()
    project = app.GetProjectManager().GetCurrentProject()
    if not project:
        raise SystemExit("No project open.")
    pool = project.GetMediaPool()

    name = unique_timeline_name(project, TIMELINE_NAME)
    timeline = pool.CreateEmptyTimeline(name)
    if not timeline:
        raise SystemExit("Couldn't create a timeline called %r." % name)
    project.SetCurrentTimeline(timeline)
    try:
        fps = float(project.GetSetting("timelineFrameRate"))
    except (TypeError, ValueError):
        fps = FALLBACK_FPS
    print("New timeline: %s  (%.3f fps)" % (timeline.GetName(), fps))

    if ADD_INTERVIEW:
        root = pool.GetRootFolder()
        bin_ = find_folder(root, INTERVIEW_BIN) if INTERVIEW_BIN else None
        clip = (find_clip(bin_, INTERVIEW_CLIP_NAME) if bin_ else None) or find_clip(root, INTERVIEW_CLIP_NAME)
        if not clip:
            print("  ! No media pool clip matching %r. Drag the interview to the start of the "
                  "timeline yourself, or set INTERVIEW_CLIP_NAME. Markers will still go in." % INTERVIEW_CLIP_NAME)
            if bin_:
                print("    Clips in the %r bin: %s" % (INTERVIEW_BIN, ", ".join(c.GetName() for c in bin_.GetClipList() or []) or "(none)"))
            elif INTERVIEW_BIN:
                print("    No bin called %r found." % INTERVIEW_BIN)
        elif pool.AppendToTimeline([clip]):
            print("Interview placed: %s" % clip.GetName())
        else:
            print("  ! Found %s but couldn't place it. Drag it onto the start of the timeline." % clip.GetName())

    events = build_events(fps)
    print_plan(events, fps)
    added = 0
    for rel, dur, color, mname, note in events:
        # AddMarker takes a frame offset from the timeline's first frame.
        if timeline.AddMarker(rel, color, mname, note, dur):
            added += 1
        else:
            print("  ! Marker failed at %s: %s" % (frames_to_tc(rel, fps), mname))
    print("Markers: %d of %d added." % (added, len(events)))
    first = sorted((timeline.GetMarkers() or {}).keys())[:1]
    if first and first[0] != events[0][0]:
        print("  ! First marker landed at frame %s, expected %s. Marker offsets differ in this "
              "Resolve version; tell me and I'll adjust." % (first[0], events[0][0]))
    print("Done. Your open timeline was not touched.")


main()
