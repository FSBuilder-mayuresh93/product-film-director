#!/usr/bin/env python3
"""
contact_sheet.py — look at the footage before you cut it.

Generated shots fail in ways you cannot hear about second-hand: a hand with six
fingers, a logo that melted, a camera that drifts the wrong way on the last beat.
This pulls an evenly-spaced grid of frames out of every clip so the whole take can
be judged in one image, and writes a strip per shot for close reading.

  contact_sheet.py --shots-dir shots/ --out qc/                  # every clip
  contact_sheet.py --clip shots/03.mp4 --out qc/ --frames 12     # one clip, dense
  contact_sheet.py --shots-dir shots/ --out qc/ --film film.mp4  # + a whole-film sheet

Read the PNGs it writes. That is the point — the review stage is a looking stage.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv")


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,nb_frames",
         "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    try:
        j = json.loads(out.stdout)
        st = (j.get("streams") or [{}])[0]
        num, _, den = (st.get("r_frame_rate") or "30/1").partition("/")
        return {
            "w": int(st.get("width") or 0),
            "h": int(st.get("height") or 0),
            "fps": float(num) / float(den or 1),
            "dur": float((j.get("format") or {}).get("duration") or 0),
        }
    except Exception:
        return {"w": 0, "h": 0, "fps": 30.0, "dur": 0.0}


def sheet(clip: Path, out: Path, frames: int, cols: int, tile_w: int,
          label: bool) -> dict | None:
    meta = probe(clip)
    if meta["dur"] <= 0:
        print(f"  ! {clip.name}: unreadable", file=sys.stderr)
        return None

    # sample inside the clip, never on the very first/last frame (both are often
    # degenerate on generated footage)
    n = max(2, frames)
    times = [meta["dur"] * (i + 0.5) / n for i in range(n)]
    rows = math.ceil(n / cols)
    tile_h = int(round(tile_w * meta["h"] / max(1, meta["w"]) / 2) * 2)

    sel = "+".join(f"lt(prev_pts*TB,{t:.3f})*gte(pts*TB,{t:.3f})" for t in times)
    vf = [f"select='{sel}'", f"scale={tile_w}:{tile_h}"]
    if label:
        vf.append(
            "drawtext=text='%{pts\\:hms}':x=8:y=h-24:fontsize=16:fontcolor=white:"
            "box=1:boxcolor=black@0.55:boxborderw=4"
        )
    vf += [f"tile={cols}x{rows}:padding=6:margin=6:color=0x1a1a1a"]

    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", str(clip), "-vf", ",".join(vf),
         "-frames:v", "1", "-update", "1", str(out)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not out.is_file():
        # drawtext needs a font; retry without it before giving up
        if label:
            return sheet(clip, out, frames, cols, tile_w, label=False)
        print(f"  ! {clip.name}: {proc.stderr.strip().splitlines()[-1:]}", file=sys.stderr)
        return None

    print(f"  {clip.name}: {meta['dur']:.1f}s {meta['w']}x{meta['h']} "
          f"@{meta['fps']:.0f} → {out.name}", file=sys.stderr)
    return {"clip": str(clip), "sheet": str(out), **meta}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shots-dir")
    ap.add_argument("--clip", action="append", default=[])
    ap.add_argument("--film", help="also sheet the finished cut, wider sampling")
    ap.add_argument("--out", required=True)
    ap.add_argument("--frames", type=int, default=6, help="frames per clip (default 6)")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--tile-w", type=int, default=480)
    ap.add_argument("--no-labels", action="store_true")
    a = ap.parse_args()

    outdir = Path(a.out); outdir.mkdir(parents=True, exist_ok=True)
    clips = [Path(c) for c in a.clip]
    if a.shots_dir:
        clips += sorted(p for p in Path(a.shots_dir).iterdir()
                        if p.suffix.lower() in VIDEO_EXT)
    if not clips and not a.film:
        raise SystemExit("nothing to sheet: pass --shots-dir, --clip or --film")

    report = []
    for c in clips:
        r = sheet(c, outdir / f"{c.stem}.png", a.frames, a.cols, a.tile_w,
                  not a.no_labels)
        if r:
            report.append(r)

    if a.film:
        f = Path(a.film)
        r = sheet(f, outdir / f"FILM-{f.stem}.png", max(16, a.frames * 3), 4,
                  360, not a.no_labels)
        if r:
            report.append(r)

    (outdir / "contact-sheets.json").write_text(json.dumps(report, indent=2))
    print(f"\n{len(report)} sheets → {outdir}", file=sys.stderr)


if __name__ == "__main__":
    main()
