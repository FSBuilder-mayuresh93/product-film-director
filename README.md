# product-film-director

A Claude plugin that turns a deck, a doc and a rough message into a finished
product film — story spine, voiceover, shot list, Google Veo footage, quality
review, a Google Lyria score, and the final cut with music and captions.

Not slides with a voice over them. A film.

## What it actually does

You give Claude your deck and a paragraph of what you want said. Claude directs:

1. **Story** — writes a beat sheet with a shape (hook, stakes, turn, reveal,
   proof, objection, ask) and a voiceover script, and shows it to you as prose
   before anything is generated.
2. **Design** — locks a look bible and writes one shot per beat, deciding for each
   whether it is generated footage, a deterministic motion graphic, or a real
   slide.
3. **Voice** — synthesises a scratch narration offline and re-times every shot to
   fit its line. This happens *before* any video is generated, because a shot
   generated to the wrong length is money burned.
4. **Footage** — submits the generated shots to Google Veo on Vertex AI, polls the
   long-running operations, retries, and resumes a partly-finished batch.
5. **Review** — builds contact sheets and *looks* at the frames, then accepts,
   trims, re-rolls or downgrades each shot.
6. **Music** — reads the film's argument and puts four or five musical directions
   in front of you, each with its instruments, its effect on this film and how it
   would fail, one of them recommended. Generates the one you pick with Google
   Lyria at the film's exact runtime, ending on a resolve rather than a cut. Will
   audition candidates as real 30-second clips if you'd rather choose by ear.
7. **Cut** — conforms everything to one format, chains transitions, lays the
   voiceover, side-chain ducks the music, burns captions, exports a master and a
   9:16 cutdown.

## The one thing to understand before using it

**Veo renders feeling, never truth.**

Generated video cannot draw your architecture, your UI, your product name or your
numbers. It produces something that *looks like* a diagram — melted letters,
invented boxes. In front of a customer that is worse than showing nothing.

So the film is hybrid, and every shot is one of three kinds:

| kind | carries | made by |
|---|---|---|
| `veo` | the 3 a.m. pager, the ops floor going quiet, faces, scale, metaphor | Google Veo |
| `motion` | architecture, flows, UI, metrics, product names — anything a viewer could check | headless Chromium, stepped frame by frame |
| `still` | a real slide, held with a slow push-in | rendered from your actual deck |

The contrast between generated atmosphere and razor-sharp graphics is the look of
every good product film made in the last two years. It is not a workaround.

Two other positions are baked in: the voice is **scripted, never generated**
(`generateAudio` is false everywhere), and **story comes before frames** — no
footage until the beat sheet has a yes.

## Install

In Claude Code or Cowork, add the marketplace once:

```
/plugin marketplace add FSBuilder-mayuresh93/product-film-director
```

then install:

```
/plugin install product-film-director@mayuresh-plugins
```

Update later with `/plugin marketplace update mayuresh-plugins`.

With it installed, just ask:

> Make a 90-second film from this deck for a CIO audience.

The `make-film` skill picks it up and runs the whole pipeline, loading each stage
skill as it reaches it.

## What you need

**Required for the full pipeline:**

- A Google Cloud project with the Vertex AI API enabled, and `roles/aiplatform.user`
- `ffmpeg` / `ffprobe`
- Python 3.10+

**Recommended:**

- `piper-tts` — offline neural narration for the scratch voice
- `playwright` + Chromium — for the motion graphics
- `libreoffice` + `poppler-utils` — to render slides out of a `.pptx`

Auth is a short-lived OAuth token. On your own machine, Application Default
Credentials work directly. In a cloud sandbox, run `gcloud auth print-access-token`
locally and export the result — a long-lived service-account key should not be
written into an ephemeral container.

```bash
export GOOGLE_ACCESS_TOKEN='ya29....'
export GOOGLE_CLOUD_PROJECT='your-project-id'
```

## Cost

Veo bills per second of *generated* video, not final runtime. Indicative rates —
**verify in your own console, they move**:

| model | ~$/s |
|---|---|
| `veo-3.1-fast-generate-001` | ~0.15 |
| `veo-3.1-generate-001` | ~0.40 |

A 90-second film is 10–14 generated shots at 8s each. Budget **3–4×** the first
pass, because roughly one shot in three needs another roll. That lands around
**$45–70 on Fast** and **$120–190 on standard**.

Always explore on Fast and switch to standard only for the two or three shots that
carry the film. Claude will show you the arithmetic before spending anything:

```bash
python3 scripts/veo_client.py estimate --shotlist shotlist.json
```

Music is the cheap part. Lyria bills per generation, not per second:

| model | ~$/generation | |
|---|---|---|
| `lyria-3-clip-preview` | ~0.06 | 30s auditions |
| `lyria-3-pro-preview` | ~0.30 | the full bed, up to ~3 min |
| `lyria-002` | 0.06 | GA fallback, 30s instrumental |

The default path is one generation per film — about **$0.30**, or **~$1.00**
allowing for the two or three rolls a bed usually takes. Auditioning is optional
and adds six cents a clip.

```bash
python3 scripts/lyria_client.py estimate --directions 4 --runtime 92
```

Lyria 3 is in paid preview and may need your project allowlisted on Vertex AI.
Rather than failing, the client walks a ladder — `lyria-3-pro-preview` →
`lyria-3-clip-preview` → `lyria-002` — rebuilding the prompt for each rung and
telling you which one answered. Below the top rung only 30 seconds can be written,
so the bed is crossfade-looped to length and the timestamp cues are dropped.

## How it is put together

Seven skills, each holding the craft for one stage:

```
make-film ─┬─ story-architect   beat functions, spines, voiceover craft
           ├─ shot-designer     the look bible, prompt grammar, shot kinds
           ├─ veo-render        auth, cost, submission, polling, failure triage
           ├─ shot-review       contact sheets, the failure catalogue
           ├─ score-film        choosing a direction, Lyria prompting, cues, level
           └─ final-cut         assembly, sound, captions, deliverables
```

Seven scripts do the work:

| script | does |
|---|---|
| `veo_client.py` | Vertex AI Veo — generate, batch, estimate; resumable |
| `narrate.py` | Piper narration, caption generation, re-times the shot list to the voice |
| `motion_render.py` | HTML/SVG → mp4 via headless Chromium, frame by frame |
| `contact_sheet.py` | frame grids so the reviewing model can actually look at footage |
| `assemble.py` | conform, transitions, VO, ducked music, captions, master + cutdowns |
| `lyria_client.py` | Vertex AI Lyria — audition, score, fit to runtime; resumable |
| `filmlib.py` | the timing contract — how long a clip must be to survive its crossfade |

That last one is one small file for one reason. A crossfade overlaps two shots, so
a clip cut to exactly its `duration` advances the timeline by *less* than that, and
a voiceover timed end-to-end drifts progressively later behind the picture. The
rule that fixes it (`clip = duration + incoming overlap`) has to be identical in
the assembler and in the graphics renderer, so it lives in one place where the two
cannot disagree.

Everything the stages share lives in one file, `shotlist.json`, described by
`scripts/shotlist.schema.json`. Each stage reads it, adds its part, writes it back.
Nothing else is passed between stages — which is why the whole pipeline is
resumable and why re-cutting is seconds rather than a rebuild.

## Resuming and re-cutting

`batch` skips shots that already have a rendered file. Changing the script and
re-running `narrate.py --align-shotlist` re-times the entire film without touching
a frame. Re-rolling one shot is one command.

Keep `shotlist.json` and `shots/render-report.json` — together they are the film's
negative. With them, any shot can be re-rolled to the same look next quarter and
the whole film re-cut with new numbers. Without them there is an mp4 and nothing
else.

## Licence

MIT.
