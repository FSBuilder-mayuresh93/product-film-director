#!/usr/bin/env python3
"""
narrate.py — scratch voiceover + timing + captions from the script.

Produces a temp VO so the edit can be cut to real timings long before anyone
books a booth. Also emits an SRT and a per-beat timing report, so when the real
voice is recorded the shot durations barely move.

  narrate.py --script script.json --outdir audio/ --voice en_US-ryan-high
  narrate.py --script script.json --outdir audio/ --align-shotlist shotlist.json

script.json:
  {"beats": [{"id": "01", "vo": "IT operations today runs on people..."}, ...],
   "lead": 0.55, "tail": 0.95}

Pace matters more than it looks. Piper reads at about 3.3 words/second — a good
half faster than anyone narrating a corporate film, who lands around 2.5. Left
uncorrected, every shot is timed a third too short and the durations collapse the
moment a real voice replaces the scratch. So the synthesiser is calibrated to
--target-wps before the timings are trusted.

Voices download on first use to $PIPER_VOICES (default ~/.cache/piper-voices).
Swap in a real recording later: drop it at audio/vo.wav and skip this entirely.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

DEFAULT_VOICE = "en_US-ryan-high"


def voices_dir() -> Path:
    d = Path(os.environ.get("PIPER_VOICES", Path.home() / ".cache" / "piper-voices"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_voice(name: str) -> Path:
    d = voices_dir()
    onnx = d / f"{name}.onnx"
    if not onnx.is_file():
        print(f"downloading voice {name}…", file=sys.stderr)
        subprocess.run([sys.executable, "-m", "piper.download_voices", name,
                        "--data-dir", str(d)], check=True)
    return onnx


def srt_time(t: float) -> str:
    h, rem = divmod(max(0.0, t), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s%1)*1000)):03d}"


def synth(voice, text: str, path: Path, length_scale: float) -> float:
    """One beat to disk. Returns its duration in seconds."""
    cfg = None
    if length_scale and abs(length_scale - 1.0) > 1e-6:
        try:
            from piper import SynthesisConfig
            cfg = SynthesisConfig(length_scale=length_scale)
        except Exception:
            cfg = None
    with wave.open(str(path), "wb") as w:
        if cfg is not None:
            try:
                voice.synthesize_wav(text, w, syn_config=cfg)
            except TypeError:  # older piper without syn_config
                voice.synthesize_wav(text, w)
        else:
            voice.synthesize_wav(text, w)
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--align-shotlist", help="rewrite shot durations to fit the VO")
    ap.add_argument("--target-wps", type=float, default=2.5,
                    help="words/second the scratch read should land at "
                         "(2.3-2.6 is comfortable narration; default 2.5)")
    ap.add_argument("--length-scale", type=float,
                    help="set Piper's pace directly and skip calibration "
                         "(1.0 = raw, higher = slower)")
    a = ap.parse_args()

    from piper import PiperVoice  # imported late so --help works without it

    spec = json.loads(Path(a.script).read_text())
    lead, tail = float(spec.get("lead", 0.55)), float(spec.get("tail", 0.95))
    outdir = Path(a.outdir); outdir.mkdir(parents=True, exist_ok=True)
    voice = PiperVoice.load(str(ensure_voice(a.voice)))

    words = {b["id"]: len(b["vo"].split()) for b in spec["beats"]}
    scale = a.length_scale if a.length_scale else 1.0

    # Calibration pass. Raw Piper runs fast enough that timings built on it do not
    # survive a real recording, so measure the whole script and correct once.
    if not a.length_scale and a.target_wps > 0:
        probe = 0.0
        for b in spec["beats"]:
            probe += synth(voice, b["vo"], outdir / f"vo_{b['id']}.wav", 1.0)
        raw_wps = (sum(words.values()) / probe) if probe else a.target_wps
        scale = min(1.8, max(0.7, raw_wps / a.target_wps))
        print(f"pace: {raw_wps:.2f} w/s raw → target {a.target_wps:.2f} "
              f"(length_scale {scale:.2f})", file=sys.stderr)
        if abs(scale - 1.0) < 0.03:
            scale = 1.0  # already there; do not re-synthesise for nothing

    beats, sr, nch, sw = [], 22050, 1, 2
    for b in spec["beats"]:
        p = outdir / f"vo_{b['id']}.wav"
        d = synth(voice, b["vo"], p, scale)
        with wave.open(str(p), "rb") as w:
            sr, nch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        wps = words[b["id"]] / d if d else 0.0
        beats.append({"id": b["id"], "file": str(p), "speech": round(d, 3),
                      "shot": round(d + lead + tail, 3), "words": words[b["id"]],
                      "wps": round(wps, 2)})
        flag = "  ← dense, trim this line" if wps > 2.8 else ""
        print(f"  {b['id']}: {d:5.2f}s speech → {d+lead+tail:5.2f}s on screen "
              f"({wps:.2f} w/s){flag}", file=sys.stderr)

    # continuous track with each beat parked at its own start
    starts, acc = [], 0.0
    for b in beats:
        starts.append(acc + lead)
        acc += b["shot"]
    track = outdir / "vo.wav"
    with wave.open(str(track), "wb") as out:
        out.setnchannels(nch); out.setsampwidth(sw); out.setframerate(sr)
        cursor = 0
        for b, st in zip(beats, starts):
            want = int(round(st * sr))
            if want > cursor:
                out.writeframes(b"\x00" * ((want - cursor) * nch * sw))
                cursor = want
            with wave.open(b["file"], "rb") as w:
                fr = w.readframes(w.getnframes())
            out.writeframes(fr); cursor += len(fr) // (nch * sw)
        pad = int(round(acc * sr)) - cursor
        if pad > 0:
            out.writeframes(b"\x00" * (pad * nch * sw))

    srt = outdir / "captions.srt"
    with srt.open("w") as f:
        for i, (b, st) in enumerate(zip(beats, starts), 1):
            text = next(x["vo"] for x in spec["beats"] if x["id"] == b["id"])
            f.write(f"{i}\n{srt_time(st)} --> {srt_time(st + b['speech'])}\n{text}\n\n")

    report = {"total": round(acc, 3), "lead": lead, "tail": tail,
              "voice": a.voice, "length_scale": round(scale, 3),
              "track": str(track), "srt": str(srt), "beats": beats,
              "starts": [round(s, 3) for s in starts]}
    (outdir / "timing.json").write_text(json.dumps(report, indent=2))
    print(f"\ntotal {acc:.1f}s → {track}, {srt}", file=sys.stderr)

    if a.align_shotlist:
        sl_p = Path(a.align_shotlist)
        sl = json.loads(sl_p.read_text())
        want = {b["id"]: b["shot"] for b in beats}

        # A shot serves the beat named in its `beat` field; when that is absent the
        # shot id is assumed to be the beat id, which covers one-shot-per-beat films.
        groups: dict[str, list[dict]] = {}
        orphans: list[str] = []
        for s in sl.get("shots", []):
            if s.get("disabled"):
                continue
            key = str(s.get("beat") or s.get("id"))
            if key in want:
                groups.setdefault(key, []).append(s)
            else:
                orphans.append(str(s.get("id")))

        moved = 0
        for bid, group in groups.items():
            if len(group) == 1:
                shares = [want[bid]]
            else:
                # Several shots cover one line: divide that line's screen time
                # between them, keeping the relative lengths the designer chose.
                wts = [max(0.1, float(s.get("duration") or 1)) for s in group]
                tot = sum(wts)
                shares = [round(want[bid] * w / tot, 3) for w in wts]
            for s, d in zip(group, shares):
                if abs(float(s.get("duration") or 0) - d) > 0.01:
                    s["duration"] = d
                    moved += 1

        sl.setdefault("audio", {})["vo"] = str(track)
        sl.setdefault("captions", {})["srt"] = str(srt)
        sl_p.write_text(json.dumps(sl, indent=2))
        print(f"aligned {moved} shot durations in {sl_p}", file=sys.stderr)
        if orphans:
            print(f"WARNING: {len(orphans)} shot(s) match no beat and keep their "
                  f"hand-set duration: {', '.join(orphans)}\n"
                  f"         set each shot's \"beat\" to a beat id in {a.script}.",
                  file=sys.stderr)
        silent = [b for b in want if b not in groups]
        if silent:
            print(f"WARNING: {len(silent)} beat(s) have no shot: {', '.join(silent)}",
                  file=sys.stderr)


if __name__ == "__main__":
    main()
