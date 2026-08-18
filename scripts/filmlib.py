#!/usr/bin/env python3
"""
filmlib.py — the few rules that more than one stage has to agree on.

There is exactly one thing in this pipeline that silently breaks the film when
two scripts disagree about it: how long a clip has to be. A crossfade overlaps
two shots, so a clip cut to exactly its `duration` advances the timeline by less
than that. The voiceover was timed against those durations laid end to end, so
any mismatch shows up as the voice drifting later and later behind the picture —
a film that renders perfectly and is wrong.

So the rule lives here, once, and assemble.py and motion_render.py both import it.
"""
from __future__ import annotations

# xfade needs a nonzero duration; two frames reads as a hard cut.
CUT_FRAMES = 0.05


def shot_overlap(shot: dict, is_first: bool = False) -> float:
    """Seconds this shot spends crossfading up from the one before it.

    The first shot has nothing to fade from, so it is zero.
    """
    if is_first:
        return 0.0
    kind = (shot or {}).get("transition", "fade")
    if kind == "cut":
        return CUT_FRAMES
    return float((shot or {}).get("transition_dur", 0.5))


def clip_length(shot: dict, is_first: bool = False) -> float:
    """How much material this shot needs on disk.

    Its length in the finished film, plus the overlap it fades up through. Render
    graphics to this, trim generated footage to this, and every shot lands fully
    up at exactly the moment its line begins.
    """
    dur = float((shot or {}).get("duration") or 0.0)
    return dur + shot_overlap(shot, is_first)


def find_shot(shotlist: dict, shot_id: str) -> tuple[dict, bool]:
    """Look up a shot by id. Returns the shot and whether it is the first enabled
    one, since that changes its length."""
    enabled = [s for s in shotlist.get("shots", []) if not s.get("disabled")]
    for i, s in enumerate(enabled):
        if str(s.get("id")) == str(shot_id):
            return s, i == 0
    raise SystemExit(f"shot {shot_id} not found (or disabled) in the shot list")
