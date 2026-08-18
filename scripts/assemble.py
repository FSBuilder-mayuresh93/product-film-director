#!/usr/bin/env python3
"""
assemble.py — cut a finished film from a shot list.

Reads the same shotlist.json the rest of the pipeline uses, conforms every shot
to one master format, chains the transitions, lays the voiceover, ducks the music
bed under it, optionally burns captions, and exports the masters.

  assemble.py --shotlist shotlist.json --shots-dir shots/ --out film.mp4
  assemble.py --shotlist shotlist.json --shots-dir shots/ --out film.mp4 --vertical
  assemble.py --shotlist shotlist.json --shots-dir shots/ --out film.mp4 --burn-captions

Every shot needs `duration` (seconds on screen). Video shots may set `in` to trim
from their source. `transition` is "cut" or "fade" (default), `transition_dur`
defaults to 0.5s for fades. Stills accept `push: 1.06` for a slow scale-in.
"""
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from filmlib import CUT_FRAMES, shot_overlap  # noqa: E402


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def resolve(shot: dict, shots_dir: Path) -> Path:
    p = Path(shot.get("file") or "")
    if not p.is_absolute():
        for base in (shots_dir, shots_dir.parent, Path.cwd()):
            if (base / p).is_file():
                return base / p
    if p.is_file():
        return p
    for ext in (".mp4", ".mov", ".png", ".jpg"):
        cand = shots_dir / f"{shot['id']}{ext}"
        if cand.is_file():
            return cand
    raise SystemExit(f"shot {shot['id']}: no media found "
                     f"(looked for {shot.get('file') or shot['id']+'.*'} in {shots_dir})")


def build(shotlist: dict, shots_dir: Path, out: Path, *, vertical: bool,
          burn_captions: bool, crf: int, preview: bool) -> None:
    fps = int(shotlist.get("fps", 30))
    W, H = (1080, 1920) if vertical else tuple(shotlist.get("resolution", [1920, 1080]))
    if preview:
        W, H = W // 2, H // 2
    shots = [s for s in shotlist["shots"] if not s.get("disabled")]
    if not shots:
        raise SystemExit("no enabled shots")

    # Transitions first, because they change how much material each clip needs.
    # A crossfade overlaps two shots, so a clip cut to exactly its `duration`
    # advances the timeline by less than that — and the voiceover, which was timed
    # to those durations laid end to end, drifts later and later behind the
    # picture. Feeding each clip its own incoming transition as extra material
    # cancels that exactly: every shot is fully up at its beat's start, the
    # crossfade happens inside the previous beat's tail silence, and the film
    # comes out the same length as the voice.
    overlaps = [shot_overlap(s, is_first=(i == 0)) for i, s in enumerate(shots)]

    inputs: list[str] = []
    chains: list[str] = []
    durations: list[float] = []   # timeline contribution, per shot
    clip_lens: list[float] = []   # material actually decoded, per shot

    for i, s in enumerate(shots):
        src = resolve(s, shots_dir)
        still = src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
        dur = float(s.get("duration") or (probe_duration(src) if not still else 5.0))
        start = float(s.get("in", 0))
        clip = dur + overlaps[i]
        durations.append(dur)
        clip_lens.append(clip)

        if still:
            inputs += ["-loop", "1", "-t", f"{clip:.3f}", "-i", str(src)]
        else:
            have = probe_duration(src) - start
            if have > 0 and have < clip - 0.02:
                print(f"  ! shot {s['id']}: needs {clip:.2f}s from {start:.2f}s in, "
                      f"only {have:.2f}s available — the join will be short",
                      file=sys.stderr)
            inputs += ["-ss", f"{start:.3f}", "-t", f"{clip:.3f}", "-i", str(src)]

        f = [f"[{i}:v]"]
        vf = []
        if still and s.get("push"):
            # slow scale-in on a still: render oversized, then zoompan
            z = float(s["push"])
            frames = max(1, int(round(clip * fps)))
            vf.append(
                f"scale={int(W*z*2)}:{int(H*z*2)}:force_original_aspect_ratio=increase,"
                f"zoompan=z='min(1+({z}-1)*on/{frames},{z})':"
                f"d={frames}:s={W}x{H}:fps={fps}"
            )
        else:
            vf.append(f"scale={W}:{H}:force_original_aspect_ratio=decrease")
            vf.append(f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={s.get('pad_color','white')}")
        if s.get("speed") and float(s["speed"]) != 1.0:
            vf.append(f"setpts={1/float(s['speed']):.4f}*PTS")
        if s.get("grade"):
            vf.append(s["grade"])  # raw ffmpeg filter, e.g. eq=saturation=0.92:contrast=1.04
        vf += [f"fps={fps}", "setsar=1", "format=yuv420p"]
        chains.append("".join(f) + ",".join(vf) + f"[v{i}]")

    # Transition chain. offset is where the crossfade begins; because each clip
    # carries its overlap as extra material, shot i lands fully up at exactly
    # sum(durations[:i]) — the same clock the voiceover was timed against.
    prev, offset = "v0", clip_lens[0]
    for i in range(1, len(shots)):
        d = overlaps[i]
        offset -= d
        chains.append(
            f"[{prev}][v{i}]xfade=transition=fade:duration={d:.3f}:"
            f"offset={offset:.3f}[x{i}]"
        )
        prev = f"x{i}"
        offset += clip_lens[i]
    total = offset

    tail = [f"[{prev}]"]
    op = shotlist.get("open", {})
    if op.get("fade_in", 0.6):
        tail.append(f"fade=t=in:st=0:d={float(op.get('fade_in',0.6)):.2f}:"
                    f"c={op.get('color','black')},")
    cl = shotlist.get("close", {})
    fo = float(cl.get("fade_out", 0.9))
    tail.append(f"fade=t=out:st={max(0,total-fo):.3f}:d={fo:.2f}:c={cl.get('color','black')}")
    vout = "".join(tail)

    # ---- audio -------------------------------------------------------------
    audio = shotlist.get("audio", {}) or {}
    vo = audio.get("vo")
    music = audio.get("music")
    a_inputs, a_idx = [], len(shots)
    vo_i = mu_i = None
    if vo:
        vo_p = Path(vo)
        if not vo_p.is_absolute():
            vo_p = shots_dir.parent / vo if (shots_dir.parent / vo).is_file() else Path(vo)
        a_inputs += ["-i", str(vo_p)]; vo_i = a_idx; a_idx += 1
    if music:
        mu_p = Path(music)
        if not mu_p.is_absolute():
            mu_p = shots_dir.parent / music if (shots_dir.parent / music).is_file() else Path(music)
        a_inputs += ["-stream_loop", "-1", "-i", str(mu_p)]; mu_i = a_idx; a_idx += 1

    aout = None
    if vo_i is not None and mu_i is not None:
        gain = float(audio.get("music_gain_db", -22))
        chains.append(f"[{vo_i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                      f"apad,atrim=0:{total:.3f},asplit=2[vo1][vokey]")
        chains.append(f"[{mu_i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                      f"atrim=0:{total:.3f},volume={gain}dB[mu0]")
        chains.append(f"[mu0][vokey]sidechaincompress=threshold=0.03:ratio=8:"
                      f"attack=20:release=400[muduck]")
        chains.append(f"[vo1][muduck]amix=inputs=2:normalize=0:duration=first,"
                      f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        aout = "[aout]"
    elif vo_i is not None:
        chains.append(f"[{vo_i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                      f"apad,atrim=0:{total:.3f},loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        aout = "[aout]"
    elif mu_i is not None:
        gain = float(audio.get("music_gain_db", -16))
        chains.append(f"[{mu_i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                      f"atrim=0:{total:.3f},volume={gain}dB,"
                      f"loudnorm=I=-18:TP=-1.5:LRA=11[aout]")
        aout = "[aout]"

    # ---- captions ----------------------------------------------------------
    caps = shotlist.get("captions", {}) or {}
    srt = caps.get("srt")
    if burn_captions and srt:
        srt_p = Path(srt)
        if not srt_p.is_absolute() and not srt_p.is_file():
            srt_p = shots_dir.parent / srt
        style = caps.get("style", (
            "FontName=Helvetica,Fontsize=22,PrimaryColour=&H00FFFFFF,"
            "BorderStyle=3,Outline=0,Shadow=0,BackColour=&HA0000000,"
            "Alignment=2,MarginV=48"
        ))
        vout += f",subtitles={shlex.quote(str(srt_p))}:force_style='{style}'"
    vout += "[vout]"
    chains.append(vout)

    cmd = ["ffmpeg", "-y", *inputs, *a_inputs,
           "-filter_complex", ";".join(chains),
           "-map", "[vout]"]
    if aout:
        cmd += ["-map", aout, "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-preset", "medium" if not preview else "veryfast",
            "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", str(fps),
            "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]

    print(f"→ {len(shots)} shots · {total:.1f}s · {W}x{H}@{fps} → {out}", file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        Path("/tmp/assemble-ffmpeg.log").write_text(proc.stderr)
        sys.exit(f"ffmpeg failed (tail below, full log /tmp/assemble-ffmpeg.log)\n"
                 f"{proc.stderr[-2500:]}")
    print(f"wrote {out} ({out.stat().st_size/1e6:.1f} MB)", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shotlist", required=True)
    ap.add_argument("--shots-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--vertical", action="store_true", help="9:16 cutdown")
    ap.add_argument("--burn-captions", action="store_true")
    ap.add_argument("--crf", type=int, default=19)
    ap.add_argument("--preview", action="store_true", help="half-res, fast encode")
    a = ap.parse_args()
    build(json.loads(Path(a.shotlist).read_text()), Path(a.shots_dir), Path(a.out),
          vertical=a.vertical, burn_captions=a.burn_captions, crf=a.crf, preview=a.preview)


if __name__ == "__main__":
    main()
