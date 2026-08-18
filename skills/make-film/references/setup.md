# Setup — Google Cloud, auth, tooling

One-time work before the first film, then a token refresh per session.

## Google Cloud, once

1. **Project** — any project with billing enabled. Note the project id (not the
   number, not the display name).
2. **Enable Vertex AI** — `aiplatform.googleapis.com`. In console:
   APIs & Services → Enable APIs → "Vertex AI API" → Enable.
3. **Permissions** — the account generating video needs `roles/aiplatform.user`
   on the project. Being project Owner also works.
4. **Region** — `us-central1` has the widest Veo model availability. If a model
   404s, it is usually a region problem before it is a name problem.

A 404 on the model, a 403 on the call, and "model not found in location" are the
three first-run failures, in that order of likelihood.

## Auth, per session

The client tries three sources in order and uses the first that works.

**In a cloud sandbox — short-lived token.** There is no `gcloud` binary in an
ephemeral container, and a service-account JSON key should not be written into one.
Have the user run this on their own machine:

```bash
gcloud auth print-access-token
```

and paste the result here:

```bash
export GOOGLE_ACCESS_TOKEN='ya29....'
export GOOGLE_CLOUD_PROJECT='their-project-id'
export GOOGLE_CLOUD_LOCATION='us-central1'      # optional, this is the default
```

Tokens last about an hour. `batch` is resumable, so when one expires mid-run the
fix is always: export a fresh token, re-run the identical command.

**On the user's own machine — ADC.** Nothing to paste:

```bash
gcloud auth application-default login
gcloud config set project their-project-id
```

**Service accounts.** Fine for a scheduled or CI run on infrastructure the user
controls. Create one with `roles/aiplatform.user`, download the key, and set
`GOOGLE_APPLICATION_CREDENTIALS`. Do not do this inside a shared or ephemeral
sandbox.

## Checking it works before spending money

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/veo_client.py" estimate \
  --shotlist shotlist.json
```

`estimate` needs no credentials at all — it is pure arithmetic over the shot list,
so it is the right first call. Then generate one 4-second Fast shot (~$0.60) as a
smoke test before committing to a batch.

## Quotas and rate limits

- GA models: on the order of 50 requests/minute.
- Preview models: on the order of 10 requests/minute.
- Per-clip generation time is typically 1–3 minutes; the client polls up to 15.
- Keep `--max-parallel` at 3–4. Not because of quota — because catching a bad look
  bible after three shots is cheaper than after twelve.

## Local tooling

Needed:

- **ffmpeg / ffprobe** — the whole edit. Almost certainly already present.
- **Python 3.10+**, and `requests` (or `google-auth` for ADC).

Optional, per feature:

- **piper-tts** — the scratch voiceover. `pip install piper-tts`. Voices download
  on first use to `$PIPER_VOICES` (default `~/.cache/piper-voices`).
- **playwright** — `motion` shots. `pip install playwright`. In this environment
  Chromium is already installed at `/opt/pw-browsers`; do **not** run
  `playwright install`.
- **libreoffice + poppler-utils** — to render `still` shots from a deck:
  `soffice --headless --convert-to pdf deck.pptx` then
  `pdftoppm -png -r 144 deck.pdf slide`. Note that at 144 dpi a 16:9 slide comes
  out 1921×1080, one pixel wide — the assembler pads/scales it, but if you are
  compositing by hand, crop to 1920 first.

## Costs, in one place

Billed per second of **generated** video, not final runtime. Indicative:

| model | ~$/s | 8s clip |
|---|---|---|
| `veo-3.1-fast-generate-001` | 0.15 | ~$1.20 |
| `veo-3.1-generate-001` | 0.40 | ~$3.20 |

**Verify in the user's own console — these move.** Override with `--rate` or
`$VEO_RATE`.

Planning number: a 90-second film needs 10–14 generated shots, and about a third
get re-rolled. Budget 3–4× the film's runtime in generated seconds. That is
roughly $45–70 on Fast, $120–190 on standard. Say the number out loud before
spending it.
