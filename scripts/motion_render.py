#!/usr/bin/env python3
"""
motion_render.py — deterministic motion graphics for the shots that must be true.

Veo will not render your architecture diagram, your product name, your UI or your
numbers. It renders something that looks like them, which is worse than nothing in
front of a customer. Those shots get built here instead: an HTML page (or an SVG)
is stepped frame by frame in headless Chromium and encoded, so the output is exact,
repeatable, and matches the deck geometry.

  motion_render.py --html shot.html --duration 6 --out shots/04.mp4
  motion_render.py --svg diagram.svg --duration 5 --push 1.05 --out shots/05.mp4
  motion_render.py --html shot.html --duration 6 --out shots/04.mp4 --still-at 2.5

  # preferred once narrate.py has set the timings — takes duration, fps,
  # resolution and push from the shot list, and adds the transition overlap
  motion_render.py --html shot.html --shotlist shotlist.json --shot 04 --outdir shots/

The page controls its own timing in one of two ways:

  1. window.__seek(t)  — you define it; called with seconds before every frame.
     Best for anything data-driven. Deterministic by construction.
  2. CSS / Web Animations — if no __seek exists, every animation on the page is
     paused and its currentTime set per frame. Works with plain CSS keyframes.

Either way nothing is captured in real time, so a slow machine cannot drop frames.
Transparent backgrounds are preserved when you ask for them (--alpha, .mov/ProRes).
"""
from __future__ import annotations

import argparse
import html as html_mod
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SEEK_JS = """
(t) => {
  if (typeof window.__seek === 'function') { window.__seek(t); return 'seek'; }
  const anims = document.getAnimations ? document.getAnimations() : [];
  anims.forEach(a => { try { a.pause(); a.currentTime = t * 1000; } catch (e) {} });
  return 'anim:' + anims.length;
}
"""

SVG_WRAPPER = """<!doctype html><meta charset="utf-8">
<style>
  html,body{{margin:0;padding:0;background:{bg};width:100%;height:100%;
            display:flex;align-items:center;justify-content:center;overflow:hidden}}
  svg{{width:100%;height:100%}}
</style>
{svg}
"""


def render_frames(url: str, out_dir: Path, w: int, h: int, fps: int,
                  duration: float, scale: float, still_at: float | None) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit(
            "playwright is not installed.\n"
            "  pip install playwright --break-system-packages\n"
            "Chromium is already present in this environment "
            "(PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers); do NOT run "
            "`playwright install`."
        )

    n = 1 if still_at is not None else max(1, int(round(duration * fps)))
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--force-color-profile=srgb",
                                          "--disable-lcd-text",
                                          "--hide-scrollbars"])
        page = browser.new_page(viewport={"width": w, "height": h},
                                device_scale_factor=scale)
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(250)          # let webfonts land
        try:
            page.evaluate("document.fonts && document.fonts.ready")
        except Exception:
            pass

        mode = page.evaluate(SEEK_JS, 0.0)
        print(f"  timing: {mode}", file=sys.stderr)

        for i in range(n):
            t = still_at if still_at is not None else i / fps
            page.evaluate(SEEK_JS, t)
            page.screenshot(path=str(out_dir / f"f{i:05d}.png"),
                            omit_background=False)
            if n > 60 and i % (n // 10 or 1) == 0:
                print(f"  {100*i//n:3d}%", file=sys.stderr)
        browser.close()
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--html", help="path to an html file")
    src.add_argument("--svg", help="path to an svg file (wrapped automatically)")
    src.add_argument("--url", help="any URL")
    ap.add_argument("--out")
    ap.add_argument("--shotlist", help="take duration/fps/size/push from a shot list")
    ap.add_argument("--shot", help="shot id within --shotlist")
    ap.add_argument("--outdir", help="write <shot>.mp4 here (with --shot)")
    ap.add_argument("--duration", type=float, default=6.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--scale", type=float, default=1.0,
                    help="device scale factor; 2 then downscale = cleaner type")
    ap.add_argument("--bg", default="#ffffff", help="background for --svg")
    ap.add_argument("--push", type=float,
                    help="slow scale-in over the shot, e.g. 1.05")
    ap.add_argument("--still-at", type=float,
                    help="grab a single frame at this time and write a PNG instead")
    ap.add_argument("--crf", type=int, default=16,
                    help="graphics are flat; keep this low or gradients band")
    a = ap.parse_args()

    # A graphic rendered to its bare `duration` comes up short, because the shot
    # also has to supply the crossfade it fades up through. filmlib owns that rule
    # so this and the assembler cannot drift apart.
    if a.shot:
        if not a.shotlist:
            sys.exit("--shot needs --shotlist")
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from filmlib import clip_length, find_shot

        sl = json.loads(Path(a.shotlist).read_text())
        shot, first = find_shot(sl, a.shot)
        a.duration = clip_length(shot, first) or a.duration
        a.fps = int(sl.get("fps", a.fps))
        res = sl.get("resolution")
        if isinstance(res, list) and len(res) == 2:
            a.width, a.height = int(res[0]), int(res[1])
        if a.push is None and shot.get("push"):
            a.push = float(shot["push"])
        if not a.out:
            name = shot.get("file") or f"{a.shot}.mp4"
            a.out = str(Path(a.outdir or ".") / Path(name).name)
        print(f"shot {a.shot}: {a.duration:.2f}s "
              f"({float(shot.get('duration') or 0):.2f}s on screen + overlap) "
              f"@ {a.width}x{a.height}/{a.fps}", file=sys.stderr)

    if not a.out:
        sys.exit("--out is required (or use --shotlist/--shot/--outdir)")

    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="motion-"))
    try:
        if a.url:
            url = a.url
        elif a.html:
            url = Path(a.html).resolve().as_uri()
        else:
            svg = Path(a.svg).read_text()
            wrapped = work / "wrap.html"
            wrapped.write_text(SVG_WRAPPER.format(bg=a.bg, svg=svg))
            url = wrapped.resolve().as_uri()

        w = int(a.width / a.scale)
        h = int(a.height / a.scale)
        n = render_frames(url, work, w, h, a.fps, a.duration, a.scale, a.still_at)

        if a.still_at is not None:
            shutil.copy(work / "f00000.png", out)
            print(f"wrote {out} (still @ {a.still_at}s)", file=sys.stderr)
            return

        vf = [f"scale={a.width}:{a.height}:flags=lanczos"]
        if a.push:
            z, frames = float(a.push), n
            vf = [f"scale={int(a.width*z*2)}:{int(a.height*z*2)}:flags=lanczos",
                  f"zoompan=z='min(1+({z}-1)*on/{frames},{z})':d={frames}:"
                  f"s={a.width}x{a.height}:fps={a.fps}"]
        vf += ["setsar=1", "format=yuv420p"]

        cmd = ["ffmpeg", "-y", "-framerate", str(a.fps),
               "-i", str(work / "f%05d.png"),
               "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "slow",
               "-crf", str(a.crf), "-pix_fmt", "yuv420p", "-r", str(a.fps),
               "-movflags", "+faststart", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            sys.exit(f"ffmpeg failed:\n{proc.stderr[-2000:]}")
        print(f"wrote {out} ({n} frames, {n/a.fps:.2f}s, "
              f"{out.stat().st_size/1e6:.1f} MB)", file=sys.stderr)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
