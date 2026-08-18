#!/usr/bin/env python3
"""
lyria_client.py — generate the film's music bed with Google Lyria on Vertex AI.

Lyria 3 is the default. `lyria-3-pro-preview` writes one continuous scored track
of up to about three minutes and respects timestamp prompting, which is the whole
reason to use it: the music can be told to change *where the film changes*, so the
bed lands its swell on your turn instead of somewhere near it.

Auth resolution order (identical to veo_client.py — same token works for both):
  1. $GOOGLE_ACCESS_TOKEN            (e.g. `gcloud auth print-access-token`)
  2. `gcloud auth print-access-token`  (if gcloud is on PATH)
  3. google.auth application default credentials

Usage
-----
  # what would this cost, and what prompt would actually be sent
  lyria_client.py estimate --directions 4 --runtime 92
  lyria_client.py score --project P --direction directions/restrained-systems.json \
      --shotlist shotlist.json --dry-run

  # cheap 30s auditions of the shortlist — listen before committing
  # (one comma-separated value, not shell brace expansion)
  lyria_client.py audition --project P --outdir audio/auditions/ \
      --directions dir/restrained-systems.json,dir/quiet-urgency.json

  # the real bed, timed to the film's beats, fitted to length, ending resolved
  lyria_client.py score --project P --direction directions/restrained-systems.json \
      --shotlist shotlist.json --out audio/bed.wav --write-shotlist

  # re-fit an existing piece of audio to a new runtime without regenerating
  lyria_client.py fit --in audio/raw.wav --out audio/bed.wav --runtime 92
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

API_HOST_TMPL = "https://{loc}-aiplatform.googleapis.com"
DEFAULT_LOCATION = "us-central1"

# Lyria 3 Pro is the default on purpose. A film's bed is one continuous piece of
# music that has to breathe with the cut; a 30-second clip looped four times is a
# ringtone. Use lyria-3-clip-preview for auditions, where 30 seconds is the point.
DEFAULT_MODEL = "lyria-3-pro-preview"
AUDITION_MODEL = "lyria-3-clip-preview"

# How each model is called. Lyria 3 speaks generateContent; Lyria 2 speaks predict.
MODELS = {
    "lyria-3-pro-preview":  {"api": "generateContent", "max_seconds": 184, "rate": 0.30},
    "lyria-3-clip-preview": {"api": "generateContent", "max_seconds": 30,  "rate": 0.06},
    "lyria-002":            {"api": "predict",         "max_seconds": 30,  "rate": 0.06},
}

# Indicative list prices, USD per generation. VERIFY IN YOUR OWN CONSOLE — Google
# changes these and they vary by contract. Override with --rate or $LYRIA_RATE.

# The degradation ladder. Lyria 3 is in paid preview and a project that is not
# allowlisted gets a 403 or 404 rather than anything useful, so rather than dying
# we walk down: full scored track → 30s clip from the same model family → the GA
# model. Each rung is worse than the last in a specific way, and the caller is told
# which one actually answered — a silent downgrade is how a film ends up with a
# looped bed and nobody noticing until the review.
FALLBACK_LADDER = ["lyria-3-pro-preview", "lyria-3-clip-preview", "lyria-002"]


def next_rung(model: str) -> str | None:
    """The model to try when `model` refuses the call. None if we are at the bottom."""
    if model not in FALLBACK_LADDER:
        return None
    i = FALLBACK_LADDER.index(model)
    return FALLBACK_LADDER[i + 1] if i + 1 < len(FALLBACK_LADDER) else None

CROSSFADE = 2.0   # seconds of overlap when looping a short clip to length
RESOLVE   = 3.5   # seconds of fade at the end, so the bed resolves rather than stops


# --------------------------------------------------------------------------- auth
def access_token() -> str:
    tok = os.environ.get("GOOGLE_ACCESS_TOKEN", "").strip()
    if tok:
        return tok
    try:
        out = subprocess.run(
            ["gcloud", "auth", "print-access-token"],
            capture_output=True, text=True, timeout=45,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    try:
        import google.auth  # type: ignore
        from google.auth.transport.requests import Request  # type: ignore

        creds, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        creds.refresh(Request())
        return creds.token
    except Exception:
        pass
    sys.exit(
        "No credentials. Do one of:\n"
        "  export GOOGLE_ACCESS_TOKEN=$(gcloud auth print-access-token)   # 1-hour token\n"
        "  gcloud auth application-default login\n"
    )


def _post(url: str, body: dict, token: str, timeout: int = 600) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:2000]
        raise LyriaHTTPError(e.code, detail) from None


class LyriaHTTPError(RuntimeError):
    def __init__(self, code: int, detail: str):
        self.code = code
        self.detail = detail
        super().__init__(f"HTTP {code} from Vertex AI:\n{detail}")

    @property
    def is_access_problem(self) -> bool:
        """403/404 on a preview model almost always means 'not allowlisted yet',
        which is the one failure worth silently routing around."""
        return self.code in (403, 404)


# ------------------------------------------------------------------ prompt building
def load_direction(path: str | Path) -> dict:
    """A direction is the creative decision, saved. See references/directions.md."""
    d = json.loads(Path(path).read_text())
    if not d.get("prompt"):
        raise SystemExit(f"{path}: direction has no 'prompt'")
    return d


def _shot_key(shot: dict) -> str:
    """How a shot names the beat it serves.

    Must match narrate.py exactly — the two walk the same shot list and a
    disagreement here puts the music's cue clock and the voice's timing on
    different maps. `"beat": null` and `"beat": ""` both fall back to the shot id,
    which is what narrate.py does.
    """
    return str(shot.get("beat") or shot.get("id"))


def beat_starts(shotlist: dict) -> tuple[dict, list[str]]:
    """Where on the timeline each beat actually begins.

    Walks the shots in edit order rather than summing per beat, because a shot that
    serves no beat — a cutaway, a title card, an insert — still occupies time. Summing
    only beat-owned shots makes every later cue land early by however much of the film
    those orphans account for.

    Returns the start time of each beat's *first* shot, and the ids of any shots that
    matched no beat, so the caller can say so out loud.
    """
    beat_ids = {str(b.get("id")) for b in (shotlist.get("beats") or [])}
    starts: dict = {}
    orphans: list[str] = []
    t = 0.0
    for s in shotlist.get("shots") or []:
        if s.get("disabled"):
            continue
        key = _shot_key(s)
        if key in beat_ids:
            starts.setdefault(key, t)
        else:
            orphans.append(str(s.get("id", "?")))
        t += _shot_duration(s)
    return starts, orphans


def beat_timestamps(shotlist: dict, runtime: float) -> list[tuple[float, str]]:
    """Turn the film's beats into music cues.

    Only beats that carry a `music` note become cues. A cue on every beat produces
    music that fidgets; the bed should change three or four times in ninety seconds,
    at the moments the argument turns.
    """
    starts, _ = beat_starts(shotlist)
    cues: list[tuple[float, str]] = []
    for b in shotlist.get("beats") or []:
        note = (b.get("music") or "").strip()
        if not note:
            continue
        bid = str(b.get("id"))
        if bid in starts:
            cues.append((min(starts[bid], runtime), note))
    return sorted(cues, key=lambda c: c[0])


def _shot_duration(shot: dict) -> float:
    return float(shot.get("duration") or 0.0)


def undurated_shots(shotlist: dict) -> list[str]:
    """Enabled shots with no positive duration.

    These are the ones assemble.py will silently substitute a probed length (or 5s
    for a still) for. The bed is generated before the assembler runs, so any such
    shot means the music is written to a runtime the finished film will not have —
    and a short bed gets looped by the assembler, which drops the resolved ending
    this whole script exists to produce.
    """
    return [
        str(s.get("id", "?"))
        for s in (shotlist.get("shots") or [])
        if not s.get("disabled") and _shot_duration(s) <= 0
    ]


def film_runtime(shotlist: dict) -> float:
    total = sum(
        _shot_duration(s)
        for s in (shotlist.get("shots") or [])
        if not s.get("disabled")
    )
    return round(total, 2)


def build_prompt(direction: dict, runtime: float, cues: list[tuple[float, str]]) -> str:
    """Assemble the text actually sent to Lyria.

    Structure follows Google's documented formula — genre and style, mood,
    instrumentation, tempo — with 'Instrumental.' stated explicitly, because a bed
    with a vocal in it will fight the voiceover every single time.
    """
    parts = [direction["prompt"].strip().rstrip(".")]

    if direction.get("instrumentation"):
        parts.append(direction["instrumentation"].strip().rstrip("."))
    if direction.get("tempo"):
        parts.append(direction["tempo"].strip().rstrip("."))

    body = ". ".join(p for p in parts if p) + "."
    body += " Instrumental, no vocals, no lyrics."
    body += (
        " Sustained and even in dynamics, suitable as an underscore beneath a"
        " spoken voiceover — no strong melodic hook, no sudden transients."
    )

    if cues:
        lines = [f"\n\nStructure, timed to {int(round(runtime))} seconds:"]
        for t, note in cues:
            lines.append(f"[{int(t)//60}:{int(t)%60:02d}] {note}")
        end = int(round(runtime))
        lines.append(
            f"[{end//60}:{end%60:02d}] Resolve and settle — the final phrase must "
            f"land and decay, not cut off."
        )
        body += "\n".join(lines)
    else:
        body += (
            f" About {int(round(runtime))} seconds long, ending on a resolved phrase"
            f" that decays rather than stopping."
        )
    return body


def negative_prompt(direction: dict) -> str:
    base = [
        "vocals", "singing", "spoken word", "lyrics",
        "heavy drums", "prominent percussion",
        "sudden dynamic changes", "abrupt stops",
    ]
    extra = (direction.get("avoid") or "").strip()
    if extra:
        base.append(extra.rstrip("."))
    return ", ".join(base)


# --------------------------------------------------------------------- generation
def _endpoint(project: str, location: str, model: str) -> str:
    api = MODELS[model]["api"]
    host = API_HOST_TMPL.format(loc=location)
    return (
        f"{host}/v1/projects/{project}/locations/{location}"
        f"/publishers/google/models/{model}:{api}"
    )


def _body_generate_content(prompt: str, neg: str, seed: int | None) -> dict:
    cfg: dict = {"responseModalities": ["AUDIO", "TEXT"]}
    if seed is not None:
        cfg["seed"] = seed
    text = prompt
    if neg:
        text += f"\n\nAvoid entirely: {neg}."
    return {
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": cfg,
    }


def _body_predict(prompt: str, neg: str, seed: int | None) -> dict:
    inst: dict = {"prompt": prompt}
    if neg:
        inst["negative_prompt"] = neg
    if seed is not None:
        inst["seed"] = seed
    return {"instances": [inst], "parameters": {}}


def _extract_audio(resp: dict) -> bytes:
    """Pull raw audio bytes out of either response shape."""
    # generateContent
    for cand in resp.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            blob = part.get("inlineData") or part.get("inline_data")
            if blob and blob.get("data"):
                return base64.b64decode(blob["data"])
    # predict
    for pred in resp.get("predictions") or []:
        if pred.get("audioContent"):
            return base64.b64decode(pred["audioContent"])
        if pred.get("bytesBase64Encoded"):
            return base64.b64decode(pred["bytesBase64Encoded"])
    raise RuntimeError(
        "No audio in the response. Body was:\n" + json.dumps(resp)[:1200]
    )


def generate(project: str, location: str, model: str, prompt,
             neg: str, seed: int | None, token: str,
             allow_fallback: bool = False) -> tuple[bytes, str, str]:
    """Generate once. Returns (audio bytes, model actually used, prompt actually sent).

    `prompt` may be a string, or a callable taking the model id and returning one.
    Pass a callable whenever the prompt depends on the model's maximum length —
    a 92-second cue list sent to a 30-second model describes a piece it cannot
    write, and the result is worse than having sent no structure at all.

    The sent text comes back with the audio because on the fallback path it is not
    the text the caller built: recording the pre-fallback prompt as "what we sent"
    makes the shot list a lie, and re-scoring from it produces a different bed.
    """
    text = prompt(model) if callable(prompt) else prompt
    url = _endpoint(project, location, model)
    body = (_body_generate_content(text, neg, seed)
            if MODELS[model]["api"] == "generateContent"
            else _body_predict(text, neg, seed))
    try:
        return _extract_audio(_post(url, body, token)), model, text
    except LyriaHTTPError as e:
        nxt = next_rung(model) if allow_fallback and e.is_access_problem else None
        if nxt:
            print(
                f"  ! {model} refused the call (HTTP {e.code}) — the project is most\n"
                f"    likely not allowlisted for it. Dropping to {nxt}: "
                f"{_downgrade_cost(model, nxt)}",
                file=sys.stderr,
            )
            return generate(project, location, nxt, prompt, neg, seed,
                            token, allow_fallback=True)
        raise


def _downgrade_cost(frm: str, to: str) -> str:
    """Say plainly what is lost, so a silent downgrade is never actually silent."""
    losses = []
    if MODELS[to]["max_seconds"] < MODELS[frm]["max_seconds"]:
        losses.append(
            f"{MODELS[to]['max_seconds']}s max, so a longer bed is crossfade-looped "
            f"to length rather than scored, and the timestamp cues are dropped"
        )
    if MODELS[to]["max_seconds"] <= 30 and MODELS[frm]["max_seconds"] <= 30:
        losses.append("an older model generation — same 30s clip, less control")
    return "; ".join(losses) or "no material difference"


# ------------------------------------------------------------------- audio fitting
def _ffprobe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise SystemExit(f"could not read duration of {path}:\n{out.stderr[:400]}")


def _run_ffmpeg(args: list[str]) -> None:
    log = Path(tempfile.gettempdir()) / "lyria-ffmpeg.log"
    proc = subprocess.run(["ffmpeg", "-y", "-hide_banner", *args],
                          capture_output=True, text=True)
    log.write_text(proc.stdout + "\n" + proc.stderr)
    if proc.returncode != 0:
        raise SystemExit(
            f"ffmpeg failed (exit {proc.returncode}). Full log: {log}\n"
            + proc.stderr[-1500:]
        )


def fit_to_length(src: Path, dst: Path, runtime: float,
                  crossfade: float = CROSSFADE, resolve: float = RESOLVE) -> None:
    """Make `src` exactly `runtime` seconds, ending on a decay.

    Short source is looped with overlapping crossfades rather than butt-joined —
    a hard loop point is audible on the second pass and instantly cheapens the film.
    Long source is trimmed. Either way the last `resolve` seconds fade out, which is
    what stops the bed sounding cancelled when the picture ends.
    """
    src_len = _ffprobe_duration(src)
    dst.parent.mkdir(parents=True, exist_ok=True)

    # ffmpeg cannot read and write the same file, and re-fitting a bed in place is
    # the normal thing to want after a re-cut. Render beside it, then move.
    if src.resolve() == dst.resolve():
        tmp = dst.with_name(f".{dst.stem}.refit{dst.suffix}")
        fit_to_length(src, tmp, runtime, crossfade=crossfade, resolve=resolve)
        tmp.replace(dst)
        return

    if src_len >= runtime:
        _run_ffmpeg([
            "-i", str(src),
            "-filter_complex",
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{runtime:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=out:st={max(0.0, runtime - resolve):.3f}:d={resolve:.2f}[a]",
            "-map", "[a]", "-c:a", "pcm_s24le", "-ar", "48000", str(dst),
        ])
        return

    # n copies, each overlapping the previous by `crossfade`:
    #   effective = n*src_len - (n-1)*crossfade
    xf = min(crossfade, max(0.5, src_len / 4))
    n = math.ceil((runtime - xf) / max(0.1, src_len - xf))
    n = max(2, n)

    inputs: list[str] = []
    for _ in range(n):
        inputs += ["-i", str(src)]

    chains = [
        f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo[c{i}]"
        for i in range(n)
    ]
    prev = "c0"
    for i in range(1, n):
        out = f"x{i}"
        chains.append(f"[{prev}][c{i}]acrossfade=d={xf:.2f}:c1=tri:c2=tri[{out}]")
        prev = out
    chains.append(
        f"[{prev}]atrim=0:{runtime:.3f},asetpts=PTS-STARTPTS,"
        f"afade=t=out:st={max(0.0, runtime - resolve):.3f}:d={resolve:.2f}[a]"
    )

    print(f"  looping {src_len:.1f}s × {n} with {xf:.1f}s crossfades → {runtime:.1f}s")
    _run_ffmpeg([*inputs, "-filter_complex", ";".join(chains),
                 "-map", "[a]", "-c:a", "pcm_s24le", "-ar", "48000", str(dst)])


# ------------------------------------------------------------------------ commands
def cmd_estimate(a) -> None:
    model = a.model or DEFAULT_MODEL
    rate = a.rate or float(os.environ.get("LYRIA_RATE", MODELS[model]["rate"]))
    aud_rate = MODELS[AUDITION_MODEL]["rate"]

    n_aud = a.directions
    aud_cost = n_aud * aud_rate
    # A bed usually takes two or three rolls before one sits right under the voice.
    bed_cost = rate
    print(f"Music budget for a {a.runtime:.0f}s film")
    print(f"  {n_aud} × 30s audition ({AUDITION_MODEL}) ....... ${aud_cost:.2f}")
    print(f"  1 × full bed ({model}) ................. ${bed_cost:.2f}")
    print(f"  realistic, with 2–3 rolls of the bed ......... "
          f"${aud_cost + bed_cost * 3:.2f}")
    print(f"\n  Rates are indicative — verify in your own console. "
          f"Override with --rate.")


def _write_raw(data: bytes, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def cmd_audition(a) -> None:
    dirpath = Path(a.directions)
    whole_library = dirpath.is_dir()
    files = (sorted(dirpath.glob("*.json")) if whole_library
             else [Path(x) for x in a.directions.split(",")])
    if not files:
        raise SystemExit(f"no direction files found at {a.directions}")
    missing = [f for f in files if not f.is_file()]
    if missing:
        raise SystemExit("direction file(s) not found: "
                         + ", ".join(str(m) for m in missing))

    rate = MODELS[AUDITION_MODEL]["rate"]
    print(f"{len(files)} audition(s) × ${rate:.2f} = ${len(files) * rate:.2f}")
    if whole_library and len(files) > 3 and not a.all:
        raise SystemExit(
            f"\nThat is the whole library. Auditioning everything is rarely the right\n"
            f"call — shortlist first, then let the user hear the three that are\n"
            f"actually in contention:\n\n"
            f"  --directions {files[0]},{files[1]},{files[2]}\n\n"
            f"Pass --all to audition all {len(files)} anyway."
        )

    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    token = None if a.dry_run else access_token()

    for f in files:
        d = load_direction(f)
        name = d.get("name") or f.stem
        prompt = build_prompt(d, 30.0, [])
        neg = negative_prompt(d)
        out = outdir / f"{f.stem}.wav"
        print(f"\n▸ {name}")
        if a.dry_run:
            print(f"  → {out}\n  prompt:\n{prompt}\n  negative: {neg}")
            continue
        if out.is_file() and not a.force:
            print(f"  exists, skipping ({out}) — use --force to re-roll")
            continue
        data, used, _sent = generate(a.project, a.location, AUDITION_MODEL, prompt,
                                     neg, d.get("seed"), token, allow_fallback=True)
        raw = _write_raw(data, outdir / f".{f.stem}.raw")
        fit_to_length(raw, out, 30.0, resolve=2.0)
        raw.unlink(missing_ok=True)
        print(f"  ✓ {out}  ({used})")

    if not a.dry_run:
        print(f"\nListen to all of them under the voice, not on their own. The one that")
        print(f"is easiest to ignore is usually the right one — a bed you notice is a")
        print(f"bed that loses.")


def cmd_score(a) -> None:
    d = load_direction(a.direction)
    shotlist = json.loads(Path(a.shotlist).read_text()) if a.shotlist else {}
    runtime = a.runtime or (film_runtime(shotlist) if shotlist else None)
    if not runtime:
        raise SystemExit(
            "Cannot tell how long the film is. Pass --runtime, or --shotlist after "
            "narrate.py --align-shotlist has set the shot durations."
        )

    model = a.model or DEFAULT_MODEL
    cues = beat_timestamps(shotlist, runtime) if shotlist else []

    if shotlist:
        undurated = undurated_shots(shotlist)
        if undurated:
            print(
                f"  ! shot(s) {', '.join(undurated[:6])}"
                f"{'…' if len(undurated) > 6 else ''} have no duration. The assembler"
                f" will substitute a probed\n    length for each, so the finished film"
                f" will be longer than the {runtime:.0f}s this bed\n    is being written"
                f" to — and a short bed gets looped, which throws away the resolved\n"
                f"    ending. Run narrate.py --align-shotlist first.",
                file=sys.stderr,
            )
        _, orphans = beat_starts(shotlist)
        if orphans and cues:
            print(
                f"  ! shot(s) {', '.join(orphans[:6])}"
                f"{'…' if len(orphans) > 6 else ''} serve no beat. They are counted in"
                f" the cue clock, so the\n    timestamps below reflect the real edit —"
                f" but check that is what you meant.",
                file=sys.stderr,
            )

    def prompt_for(m: str) -> str:
        """Rebuild the prompt for whichever rung of the ladder we land on.

        A model that can only write 30 seconds is asked for 30 seconds of the same
        material with no timed structure — cues describing a 92-second arc would
        just be noise to it.
        """
        cap = MODELS[m]["max_seconds"]
        return build_prompt(d, min(runtime, cap), cues if runtime <= cap else [])

    prompt = prompt_for(model)
    neg = negative_prompt(d)

    print(f"▸ {d.get('name') or Path(a.direction).stem}  →  {a.out}")
    print(f"  film runtime {runtime:.1f}s, model {model}, "
          f"{len(cues) if runtime <= MODELS[model]['max_seconds'] else 0} timed cue(s)")
    if runtime > MODELS[model]["max_seconds"]:
        print(f"  ! film is {runtime:.0f}s but {model} tops out at "
              f"{MODELS[model]['max_seconds']}s — the bed will be crossfade-looped "
              f"to length and the cues dropped.")
    if a.dry_run:
        print(f"\n--- prompt ---\n{prompt}\n\n--- negative ---\n{neg}")
        return

    token = access_token()
    data, used, sent = generate(a.project, a.location, model, prompt_for, neg,
                                d.get("seed"), token,
                                allow_fallback=not a.no_fallback)
    if used != model:
        print(f"  → answered by {used}, not {model}")
    out = Path(a.out)
    raw = _write_raw(data, out.with_suffix(".raw"))
    fit_to_length(raw, out, runtime, crossfade=a.crossfade, resolve=a.resolve)
    raw.unlink(missing_ok=True)
    print(f"  ✓ {out}  ({used}, {_ffprobe_duration(out):.2f}s)")

    if a.write_shotlist and a.shotlist:
        p = Path(a.shotlist)
        sl = json.loads(p.read_text())
        audio = sl.setdefault("audio", {})
        try:
            audio["music"] = str(out.relative_to(p.parent))
        except ValueError:
            audio["music"] = str(out)
        # The direction's level is part of the musical decision, so it wins on a
        # re-score. setdefault would pin the film to whatever the first pass wrote
        # and silently ignore every direction chosen after it.
        if d.get("gain_db") is not None:
            audio["music_gain_db"] = d["gain_db"]
        else:
            audio.setdefault("music_gain_db", -22)
        audio["music_direction"] = d.get("name") or Path(a.direction).stem
        # `sent`, not `prompt` — on the fallback path they differ, and the whole
        # point of storing this is that re-running it reproduces the same bed.
        audio["music_prompt"] = sent
        audio["music_negative_prompt"] = neg
        audio["music_model"] = used
        if d.get("seed") is not None:
            audio["music_seed"] = d["seed"]
        p.write_text(json.dumps(sl, indent=2) + "\n")
        print(f"  ✓ {p} updated: audio.music, gain {audio['music_gain_db']} dB")

    print("\nNow re-cut and listen to the film, not the track. If you can follow the")
    print("tune while someone is speaking, drop music_gain_db by 4 and cut again.")


def cmd_fit(a) -> None:
    fit_to_length(Path(a.inp), Path(a.out), a.runtime,
                  crossfade=a.crossfade, resolve=a.resolve)
    print(f"✓ {a.out}  ({_ffprobe_duration(Path(a.out)):.2f}s)")


# ---------------------------------------------------------------------------- cli
def main() -> None:
    p = argparse.ArgumentParser(
        description="Generate a film's music bed with Google Lyria on Vertex AI.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT"))
        sp.add_argument("--location", default=os.environ.get("GOOGLE_CLOUD_LOCATION",
                                                             DEFAULT_LOCATION))
        sp.add_argument("--dry-run", action="store_true",
                        help="print the prompt that would be sent, generate nothing")

    e = sub.add_parser("estimate", help="what the music for this film will cost")
    e.add_argument("--directions", type=int, default=4)
    e.add_argument("--runtime", type=float, default=90)
    e.add_argument("--model", choices=sorted(MODELS))
    e.add_argument("--rate", type=float)
    e.set_defaults(fn=cmd_estimate)

    a_ = sub.add_parser("audition", help="30s clip per direction, to listen to")
    common(a_)
    a_.add_argument("--directions", required=True,
                    help="comma-separated shortlist of direction .json files "
                         "(preferred), or a directory to audition everything in it")
    a_.add_argument("--outdir", default="audio/auditions")
    a_.add_argument("--force", action="store_true", help="re-roll clips that exist")
    a_.add_argument("--all", action="store_true",
                    help="allow auditioning a whole directory of more than three")
    a_.set_defaults(fn=cmd_audition)

    s = sub.add_parser("score", help="the real bed, timed to the film")
    common(s)
    s.add_argument("--direction", required=True)
    s.add_argument("--shotlist")
    s.add_argument("--runtime", type=float)
    s.add_argument("--out", default="audio/bed.wav")
    s.add_argument("--model", choices=sorted(MODELS))
    s.add_argument("--crossfade", type=float, default=CROSSFADE,
                   help="overlap when a short bed is looped to length. Raise it if "
                        "the loop point is audible (default %(default)s)")
    s.add_argument("--resolve", type=float, default=RESOLVE)
    s.add_argument("--no-fallback", action="store_true",
                   help="fail rather than dropping to lyria-002 when preview access "
                        "is refused")
    s.add_argument("--write-shotlist", action="store_true",
                   help="patch audio.music and music_gain_db into the shot list")
    s.set_defaults(fn=cmd_score)

    f = sub.add_parser("fit", help="loop/trim existing audio to the film's length")
    f.add_argument("--in", dest="inp", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--runtime", type=float, required=True)
    f.add_argument("--crossfade", type=float, default=CROSSFADE)
    f.add_argument("--resolve", type=float, default=RESOLVE)
    f.set_defaults(fn=cmd_fit)

    a = p.parse_args()
    if getattr(a, "project", None) is None and a.cmd in ("audition", "score") \
            and not a.dry_run:
        sys.exit("--project is required (or set $GOOGLE_CLOUD_PROJECT)")
    a.fn(a)


if __name__ == "__main__":
    main()
