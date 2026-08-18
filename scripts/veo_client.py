#!/usr/bin/env python3
"""
veo_client.py — submit, poll and download Google Veo generations on Vertex AI.

Auth resolution order (first that works wins):
  1. $GOOGLE_ACCESS_TOKEN            (an OAuth token, e.g. `gcloud auth print-access-token`)
  2. `gcloud auth print-access-token`  (if gcloud is on PATH)
  3. google.auth application default credentials (if google-auth is installed)

Nothing long-lived is written to disk. Prefer option 1 in ephemeral sandboxes.

Usage
-----
  # single shot, text-to-video
  veo_client.py generate --project P --prompt-file shots/03.txt --out shots/03.mp4 \
      --duration 8 --aspect 16:9 --resolution 1080p

  # image-to-video (first frame locks the look)
  veo_client.py generate --project P --prompt "..." --image ref/frame01.png --out shots/04.mp4

  # first-and-last-frame interpolation (deterministic in/out points)
  veo_client.py generate --project P --prompt "..." --image a.png --last-frame b.png --out s.mp4

  # style/character continuity across shots (up to 3 reference images)
  veo_client.py generate --project P --prompt "..." --ref-image style/look.png:style --out s.mp4

  # whole shot list, resumable, with a cost gate
  veo_client.py batch --project P --shotlist shotlist.json --outdir shots/ --max-parallel 3

  # what would this cost / what would be sent
  veo_client.py estimate --shotlist shotlist.json
  veo_client.py generate ... --dry-run
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API_HOST_TMPL = "https://{loc}-aiplatform.googleapis.com"
DEFAULT_LOCATION = "us-central1"
# Fast by default, on purpose. Almost every generation in a film's life is
# exploration — finding the composition, the move, the light — and doing that at a
# quarter of the price is the difference between iterating freely and rationing.
# Promote the two or three shots that carry the film to veo-3.1-generate-001 with
# --model once their prompt and seed are settled.
DEFAULT_MODEL = "veo-3.1-fast-generate-001"

# Indicative list prices, USD per generated video-second. VERIFY IN YOUR OWN CONSOLE —
# Google changes these and they vary by contract. Override with --rate or $VEO_RATE.
RATES = {
    "veo-3.1-generate-001": 0.40,
    "veo-3.1-generate-preview": 0.40,
    "veo-3.1-fast-generate-001": 0.15,
    "veo-3.1-fast-generate-preview": 0.15,
    "veo-3.1-lite-generate-001": 0.10,
    "veo-3.0-generate-001": 0.40,
    "veo-3.0-fast-generate-001": 0.15,
    "veo-2.0-generate-001": 0.35,
}

VALID_DURATIONS = {4, 6, 8}
VALID_RESOLUTIONS = {"720p", "1080p", "4k"}
VALID_ASPECTS = {"16:9", "9:16"}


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


def _post(url: str, body: dict, token: str, timeout: int = 180) -> dict:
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
        raise RuntimeError(f"HTTP {e.code} from Vertex AI:\n{detail}") from None


# ------------------------------------------------------------------- request build
def _image_field(path_or_uri: str) -> dict:
    """gs:// stays a reference; a local file is inlined as base64."""
    if path_or_uri.startswith("gs://"):
        return {"gcsUri": path_or_uri, "mimeType": _mime(path_or_uri)}
    p = Path(path_or_uri)
    if not p.is_file():
        raise SystemExit(f"image not found: {path_or_uri}")
    if p.stat().st_size > 20 * 1024 * 1024:
        raise SystemExit(f"image over the 20 MB Veo limit: {path_or_uri}")
    return {
        "bytesBase64Encoded": base64.b64encode(p.read_bytes()).decode(),
        "mimeType": _mime(path_or_uri),
    }


def _mime(path: str) -> str:
    return mimetypes.guess_type(path)[0] or "image/png"


def gen_seconds(shot: dict) -> int:
    """How long Veo generates for.

    `duration` is the shot's length in the *edit* and is rewritten by narrate.py to
    fit the voiceover, so it is a float like 7.42 and must never be sent to the API.
    `duration_seconds` is what we generate. When it is absent, round the edit length
    up to the next legal value — always generate longer than the cut needs.
    """
    if shot.get("duration_seconds") is not None:
        return int(shot["duration_seconds"])
    want = float(shot.get("duration") or 8)
    for d in sorted(VALID_DURATIONS):
        if d >= want:
            return d
    return max(VALID_DURATIONS)


def apply_look(shot: dict, look: dict | None) -> dict:
    """Fold the film's style bible into one shot. This is what keeps twelve
    generations looking like one film rather than twelve."""
    if not look:
        return shot
    s = dict(shot)
    suffix = (look.get("prompt_suffix") or "").strip()
    if suffix and s.get("prompt") and suffix not in s["prompt"]:
        s["prompt"] = s["prompt"].rstrip().rstrip(".") + ". " + suffix
    neg = [x for x in (look.get("negative_prompt"), s.get("negative_prompt")) if x]
    if neg:
        s["negative_prompt"] = ", ".join(neg)
    if not s.get("reference_images") and look.get("reference_images"):
        s["reference_images"] = [{"path": p, "type": "style"}
                                 for p in look["reference_images"][:3]]
    return s


def build_request(shot: dict) -> dict:
    """shot -> Vertex AI predictLongRunning body. See shotlist.schema.json."""
    dur = gen_seconds(shot)
    if dur not in VALID_DURATIONS:
        raise SystemExit(f"duration_seconds must be one of {sorted(VALID_DURATIONS)}, "
                         f"got {dur}")
    aspect = shot.get("aspect", "16:9")
    if aspect not in VALID_ASPECTS:
        raise SystemExit(f"aspect must be one of {sorted(VALID_ASPECTS)}")
    res = shot.get("resolution_veo") or shot.get("resolution") or "1080p"
    if not isinstance(res, str) or res not in VALID_RESOLUTIONS:
        raise SystemExit(f"resolution must be one of {sorted(VALID_RESOLUTIONS)}, "
                         f"got {res!r}")

    inst: dict = {"prompt": shot["prompt"]}
    if shot.get("image"):
        inst["image"] = _image_field(shot["image"])
    if shot.get("last_frame"):
        inst["lastFrame"] = _image_field(shot["last_frame"])
    refs = shot.get("reference_images") or []
    if refs:
        if len(refs) > 3:
            raise SystemExit("at most 3 reference images per generation")
        inst["referenceImages"] = [
            {"image": _image_field(r["path"]), "referenceType": r.get("type", "asset")}
            for r in refs
        ]
    extend = shot.get("extend_from") or shot.get("extend_video")
    if extend:
        inst["video"] = _image_field(extend)

    params: dict = {
        "sampleCount": int(shot.get("samples", 1)),
        "durationSeconds": dur,
        "aspectRatio": aspect,
        "resolution": res,
        "personGeneration": shot.get("person_generation", "allow_adult"),
        # Corporate films want a scripted VO, not model-invented dialogue.
        "generateAudio": bool(shot.get("generate_audio", False)),
    }
    if shot.get("negative_prompt"):
        params["negativePrompt"] = shot["negative_prompt"]
    if shot.get("seed") is not None:
        params["seed"] = int(shot["seed"])
    if shot.get("storage_uri"):
        params["storageUri"] = shot["storage_uri"]
    if shot.get("enhance_prompt") is not None:
        params["enhancePrompt"] = bool(shot["enhance_prompt"])
    return {"instances": [inst], "parameters": params}


def cost_of(shot: dict, model: str, rate: float | None = None) -> float:
    r = rate if rate is not None else RATES.get(model, 0.40)
    return r * gen_seconds(shot) * int(shot.get("samples", 1))


# ------------------------------------------------------------------------- runner
def submit(project: str, location: str, model: str, body: dict, token: str) -> str:
    url = (
        f"{API_HOST_TMPL.format(loc=location)}/v1/projects/{project}"
        f"/locations/{location}/publishers/google/models/{model}:predictLongRunning"
    )
    res = _post(url, body, token)
    op = res.get("name")
    if not op:
        raise RuntimeError(f"no operation name in response: {json.dumps(res)[:800]}")
    return op


def poll(project: str, location: str, model: str, op: str, token: str,
         timeout_s: int = 900, interval: int = 10, quiet: bool = False) -> dict:
    url = (
        f"{API_HOST_TMPL.format(loc=location)}/v1/projects/{project}"
        f"/locations/{location}/publishers/google/models/{model}:fetchPredictOperation"
    )
    waited = 0
    while waited < timeout_s:
        res = _post(url, {"operationName": op}, token, timeout=90)
        if res.get("done"):
            if "error" in res:
                raise RuntimeError(f"generation failed: {json.dumps(res['error'])[:800]}")
            return res
        time.sleep(interval)
        waited += interval
        if not quiet and waited % 30 == 0:
            print(f"    …{waited}s", file=sys.stderr)
    raise TimeoutError(f"operation still running after {timeout_s}s: {op}")


def save_videos(response: dict, out: Path) -> list[Path]:
    """Write returned videos. Multiple samples become out, out_v2, out_v3…"""
    payload = response.get("response", {})
    vids = payload.get("videos") or payload.get("generatedSamples") or []
    if not vids:
        rai = payload.get("raiMediaFilteredReasons")
        if rai:
            raise RuntimeError(f"all samples blocked by safety filters: {rai}")
        raise RuntimeError(f"no videos in response: {json.dumps(payload)[:800]}")
    written = []
    out.parent.mkdir(parents=True, exist_ok=True)
    for i, v in enumerate(vids):
        dest = out if i == 0 else out.with_name(f"{out.stem}_v{i+1}{out.suffix}")
        b64 = v.get("bytesBase64Encoded")
        if b64:
            dest.write_bytes(base64.b64decode(b64))
        elif v.get("gcsUri"):
            uri = v["gcsUri"]
            rc = subprocess.run(["gcloud", "storage", "cp", uri, str(dest)],
                                capture_output=True, text=True)
            if rc.returncode != 0:
                rc = subprocess.run(["gsutil", "cp", uri, str(dest)],
                                    capture_output=True, text=True)
            if rc.returncode != 0:
                raise RuntimeError(
                    f"video is at {uri} but could not be copied down "
                    f"(no gcloud/gsutil?): {rc.stderr[:400]}"
                )
        else:
            raise RuntimeError(f"unrecognised video payload keys: {list(v)}")
        written.append(dest)
    return written


def run_shot(shot: dict, project: str, location: str, model: str,
             out: Path, token: str, dry_run: bool = False,
             attempts: int = 2, quiet: bool = False) -> dict:
    body = build_request(shot)
    est = cost_of(shot, model)
    if dry_run:
        return {"id": shot.get("id"), "dry_run": True,
                "estimated_usd": round(est, 2), "request": body}
    last = None
    for attempt in range(1, attempts + 1):
        try:
            if not quiet:
                print(f"  [{shot.get('id','?')}] submit (try {attempt}) ~${est:.2f}",
                      file=sys.stderr)
            op = submit(project, location, model, body, token)
            res = poll(project, location, model, op, token, quiet=quiet)
            files = save_videos(res, out)
            return {"id": shot.get("id"), "ok": True,
                    "files": [str(f) for f in files],
                    "estimated_usd": round(est, 2), "operation": op}
        except Exception as e:  # noqa: BLE001 — surface, retry once, then record
            last = str(e)
            if attempt < attempts:
                time.sleep(15)
    return {"id": shot.get("id"), "ok": False, "error": last,
            "estimated_usd": round(est, 2)}


# --------------------------------------------------------------------------- CLI
def _shot_from_args(a) -> dict:
    prompt = a.prompt
    if a.prompt_file:
        prompt = Path(a.prompt_file).read_text().strip()
    if not prompt:
        raise SystemExit("need --prompt or --prompt-file")
    refs = []
    for r in a.ref_image or []:
        path, _, kind = r.partition(":")
        refs.append({"path": path, "type": kind or "asset"})
    return {
        "id": a.id or Path(a.out).stem,
        "prompt": prompt,
        "duration_seconds": a.duration,
        "aspect": a.aspect,
        "resolution_veo": a.resolution,
        "samples": a.samples,
        "seed": a.seed,
        "negative_prompt": a.negative,
        "image": a.image,
        "last_frame": a.last_frame,
        "reference_images": refs,
        "generate_audio": a.generate_audio,
        "storage_uri": a.storage_uri,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT"))
        p.add_argument("--location", default=os.environ.get("VEO_LOCATION", DEFAULT_LOCATION))
        p.add_argument("--model", default=os.environ.get("VEO_MODEL", DEFAULT_MODEL))
        p.add_argument("--rate", type=float,
                       default=float(os.environ["VEO_RATE"]) if os.environ.get("VEO_RATE") else None)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--quiet", action="store_true")

    g = sub.add_parser("generate", help="one shot")
    common(g)
    g.add_argument("--prompt"); g.add_argument("--prompt-file")
    g.add_argument("--shotlist", help="take the shot from a shot list instead")
    g.add_argument("--shot", help="shot id to pull from --shotlist")
    g.add_argument("--out")
    g.add_argument("--outdir", help="with --shot: writes <outdir>/<id>.mp4")
    g.add_argument("--id")
    g.add_argument("--duration", type=int, default=8)
    g.add_argument("--aspect", default="16:9")
    g.add_argument("--resolution", default="1080p")
    g.add_argument("--samples", type=int, default=1)
    g.add_argument("--seed", type=int)
    g.add_argument("--negative")
    g.add_argument("--image"); g.add_argument("--last-frame")
    g.add_argument("--ref-image", action="append", metavar="PATH[:style|asset]")
    g.add_argument("--generate-audio", action="store_true")
    g.add_argument("--storage-uri")

    b = sub.add_parser("batch", help="a whole shot list, resumable")
    common(b)
    b.add_argument("--shotlist", required=True)
    b.add_argument("--outdir", required=True)
    b.add_argument("--max-parallel", type=int, default=3)
    b.add_argument("--only", help="comma-separated shot ids")
    b.add_argument("--force", action="store_true", help="re-render shots already on disk")
    b.add_argument("--yes", action="store_true", help="skip the cost confirmation")

    e = sub.add_parser("estimate", help="cost only, no calls")
    e.add_argument("--shotlist", required=True)
    e.add_argument("--model", default=os.environ.get("VEO_MODEL", DEFAULT_MODEL))
    e.add_argument("--rate", type=float)

    a = ap.parse_args()

    if a.cmd == "estimate":
        sl = json.loads(Path(a.shotlist).read_text())
        shots = [s for s in sl["shots"] if s.get("kind", "veo") == "veo"]
        total = sum(cost_of(s, a.model, a.rate) for s in shots)
        secs = sum(gen_seconds(s) * int(s.get("samples", 1)) for s in shots)
        print(f"{len(shots)} Veo shots · {secs}s generated · model {a.model}")
        print(f"one clean pass  ≈ ${total:,.2f}")
        print(f"realistic (3x regens) ≈ ${total*3:,.2f}")
        print("\nRates are indicative — confirm against your own Cloud billing.")
        return

    if not a.project:
        sys.exit("--project (or $GOOGLE_CLOUD_PROJECT) is required")
    token = "DRY" if a.dry_run else access_token()

    if a.cmd == "generate":
        if a.shot:
            if not a.shotlist:
                sys.exit("--shot needs --shotlist")
            sl = json.loads(Path(a.shotlist).read_text())
            match = [s for s in sl["shots"] if str(s.get("id")) == str(a.shot)]
            if not match:
                sys.exit(f"shot {a.shot} not found in {a.shotlist}")
            shot = apply_look(match[0], sl.get("look"))
            out = Path(a.out) if a.out else Path(a.outdir or ".") / f"{a.shot}.mp4"
        else:
            if not a.out:
                sys.exit("--out is required (or use --shotlist/--shot)")
            shot = _shot_from_args(a)
            out = Path(a.out)
        res = run_shot(shot, a.project, a.location, a.model, out,
                       token, a.dry_run, quiet=a.quiet)
        print(json.dumps(res, indent=2)[:4000])
        sys.exit(0 if res.get("ok") or res.get("dry_run") else 1)

    # batch
    sl = json.loads(Path(a.shotlist).read_text())
    outdir = Path(a.outdir); outdir.mkdir(parents=True, exist_ok=True)
    only = set(a.only.split(",")) if a.only else None
    look = sl.get("look")
    shots = [apply_look(s, look) for s in sl["shots"]
             if s.get("kind", "veo") == "veo" and not s.get("disabled")]
    if only:
        shots = [s for s in shots if str(s.get("id")) in only]
    todo, skipped = [], []
    for s in shots:
        dest = outdir / f"{s['id']}.mp4"
        (skipped if dest.exists() and not a.force else todo).append(s)
    total = sum(cost_of(s, a.model, a.rate) for s in todo)
    print(f"{len(todo)} to render, {len(skipped)} already on disk. "
          f"Estimated ${total:,.2f} for this pass.", file=sys.stderr)
    if not todo:
        return
    if not (a.yes or a.dry_run):
        if input("proceed? [y/N] ").strip().lower() not in ("y", "yes"):
            sys.exit("aborted")

    results = []
    with ThreadPoolExecutor(max_workers=max(1, a.max_parallel)) as ex:
        futs = [
            ex.submit(run_shot, s, a.project, a.location, a.model,
                      outdir / f"{s['id']}.mp4", token, a.dry_run, 2, a.quiet)
            for s in todo
        ]
        for f in futs:
            r = f.result()
            results.append(r)
            print(json.dumps({k: v for k, v in r.items() if k != "request"}), flush=True)

    report = outdir / "render-report.json"
    report.write_text(json.dumps(results, indent=2))
    bad = [r for r in results if not (r.get("ok") or r.get("dry_run"))]
    print(f"\n{len(results)-len(bad)} ok, {len(bad)} failed → {report}", file=sys.stderr)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
